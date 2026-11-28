"""Локальный HTTP-сервер на стандартной библиотеке для веб-интерфейса и REST API."""

import argparse
import json
import os
import threading
import webbrowser
from datetime import datetime
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Optional
from urllib.parse import urlsplit

from analytics import VacancyService
from parsers import PARSER_CLASSES, SOURCE_OPTIONS, run_parsers
from storage import DataManager


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_WEB_DIR = os.path.join(BASE_DIR, "web")
STORAGE_LOCK = threading.Lock()


class AppRequestHandler(SimpleHTTPRequestHandler):
    """Раздаёт статику из web/ и обрабатывает /api/* эндпоинты."""

    def __init__(
        self,
        *args: Any,
        storage: Optional[DataManager] = None,
        web_dir: str = DEFAULT_WEB_DIR,
        quiet: bool = False,
        **kwargs: Any,
    ):
        self.storage = storage or DataManager()
        self.web_dir = os.path.abspath(web_dir)
        self.quiet = quiet
        super().__init__(*args, directory=self.web_dir, **kwargs)

    def log_message(self, format: str, *args: Any) -> None:
        if not self.quiet:
            super().log_message(format, *args)

    def _send_json(self, payload: Dict[str, Any], status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> Optional[Dict[str, Any]]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None

        if length <= 0:
            return {}
        if length > 1024 * 1024:
            return None

        raw = self.rfile.read(length)
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None

        return parsed if isinstance(parsed, dict) else None

    def _last_updated_str(self) -> str:
        if os.path.exists(self.storage.json_path):
            mtime = os.path.getmtime(self.storage.json_path)
            return datetime.fromtimestamp(mtime).strftime("%d.%m.%Y %H:%M:%S")
        return ""

    def do_GET(self) -> None:
        path = urlsplit(self.path).path

        if path == "/api/vacancies":
            with STORAGE_LOCK:
                vacancies = self.storage.load_json()
            stats = VacancyService.calculate_statistics(vacancies)
            self._send_json({
                "vacancies": [v.to_dict() for v in vacancies],
                "stats": stats,
                "sources": SOURCE_OPTIONS,
                "last_updated": self._last_updated_str(),
            })
            return

        if path == "/api/professions":
            with STORAGE_LOCK:
                professions = self.storage.load_professions()
            self._send_json({"professions": professions})
            return

        if path.startswith("/api/"):
            self._send_json({"error": "Endpoint not found"}, status=HTTPStatus.NOT_FOUND)
            return

        super().do_GET()

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        body = self._read_json_body()
        if body is None:
            self._send_json(
                {"error": "Некорректное JSON-тело запроса"},
                status=HTTPStatus.BAD_REQUEST,
            )
            return

        if path == "/api/professions":
            self._handle_post_professions(body)
            return

        if path == "/api/parse":
            self._handle_post_parse(body)
            return

        self._send_json({"error": "Endpoint not found"}, status=HTTPStatus.NOT_FOUND)

    def _handle_post_professions(self, body: Dict[str, Any]) -> None:
        with STORAGE_LOCK:
            try:
                if "professions" in body:
                    raw_list = body.get("professions")
                    if not isinstance(raw_list, list):
                        self._send_json(
                            {"error": "Поле professions должно быть списком"},
                            status=HTTPStatus.BAD_REQUEST,
                        )
                        return
                    updated = self.storage.save_professions(raw_list)
                else:
                    action = str(body.get("action", "")).strip().lower()
                    if action == "add":
                        updated, _ = self.storage.add_profession(str(body.get("name", "")))
                    elif action == "delete":
                        updated, _ = self.storage.remove_profession(str(body.get("name", "")))
                    elif action == "edit":
                        updated, _ = self.storage.update_profession(
                            str(body.get("old_name", "")),
                            str(body.get("new_name", "")),
                        )
                    else:
                        self._send_json(
                            {"error": "Укажите professions или action (add/delete/edit)"},
                            status=HTTPStatus.BAD_REQUEST,
                        )
                        return

                vacancies = self.storage.load_json()
                self.storage.export_to_web_js(vacancies, professions=updated)
            except ValueError as err:
                self._send_json({"error": str(err)}, status=HTTPStatus.BAD_REQUEST)
                return

        self._send_json({"status": "ok", "professions": updated})

    def _handle_post_parse(self, body: Dict[str, Any]) -> None:
        query = str(body.get("query", "") or "").strip()
        source = str(body.get("source", "all") or "all").strip().lower()

        if source != "all" and source not in PARSER_CLASSES:
            self._send_json(
                {"error": f"Неизвестный источник: {source}"},
                status=HTTPStatus.BAD_REQUEST,
            )
            return

        try:
            pages = max(1, min(int(body.get("pages", 1)), 5))
        except (ValueError, TypeError):
            pages = 1

        fetched, errors = run_parsers(source=source, query=query, pages=pages)

        with STORAGE_LOCK:
            existing = self.storage.load_json()
            merged, added = self.storage.merge_vacancies(existing, fetched)
            self.storage.save_all(merged)
            last_updated = self._last_updated_str()

        stats = VacancyService.calculate_statistics(merged)
        self._send_json({
            "status": "ok" if not errors else "partial",
            "query": query,
            "source": source,
            "fetched": len(fetched),
            "added": added,
            "total": len(merged),
            "errors": errors,
            "vacancies": [v.to_dict() for v in merged],
            "stats": stats,
            "last_updated": last_updated,
        })

    def list_directory(self, path: str) -> None:
        self.send_error(HTTPStatus.NOT_FOUND, "Directory listing disabled")


def create_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    storage: Optional[DataManager] = None,
    web_dir: str = DEFAULT_WEB_DIR,
    quiet: bool = False,
) -> ThreadingHTTPServer:
    handler_cls = partial(
        AppRequestHandler,
        storage=storage or DataManager(),
        web_dir=web_dir,
        quiet=quiet,
    )
    return ThreadingHTTPServer((host, port), handler_cls)


def run_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    open_browser: bool = False,
    storage: Optional[DataManager] = None,
) -> None:
    server = create_server(host=host, port=port, storage=storage)
    actual_port = server.server_address[1]
    url = f"http://{host}:{actual_port}"
    print(f"Сервер запущен: {url}")
    print("Для остановки нажмите Ctrl+C.")

    if open_browser:
        webbrowser.open(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nСервер остановлен.")
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    arg_parser = argparse.ArgumentParser(description="Локальный веб-сервер parser-it-job")
    arg_parser.add_argument("--host", default="127.0.0.1", help="Адрес хоста (по умолчанию 127.0.0.1)")
    arg_parser.add_argument("--port", type=int, default=8000, help="Порт сервера (по умолчанию 8000)")
    arg_parser.add_argument("--open", action="store_true", help="Открыть веб-интерфейс в браузере")
    parsed_args = arg_parser.parse_args()
    run_server(host=parsed_args.host, port=parsed_args.port, open_browser=parsed_args.open)
