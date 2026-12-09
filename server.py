"""Локальный HTTP-сервер на стандартной библиотеке для веб-интерфейса dev-job-parser."""

import json
import sys
import webbrowser
from datetime import datetime
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from analytics import VacancyAnalyzer
from parsers import PARSER_CLASSES, SOURCE_OPTIONS, run_parsers
from rates import ExchangeRateService
from storage import VacancyStorage


DEFAULT_WEB_DIR = Path(__file__).resolve().parent / "web"


def get_last_updated(storage: VacancyStorage) -> str:
    """Возвращает время последнего обновления файла вакансий."""
    if storage.json_path.exists():
        mtime = storage.json_path.stat().st_mtime
        return datetime.fromtimestamp(mtime).strftime("%d.%m.%Y %H:%M:%S")
    return ""


def process_professions_request(
    storage: VacancyStorage,
    body: dict[str, Any],
) -> tuple[int, dict[str, Any]]:
    """Обрабатывает POST /api/professions и возвращает пару (HTTP-код, словарь ответа)."""
    try:
        if "professions" in body:
            raw_list = body.get("professions")
            if not isinstance(raw_list, list):
                return 400, {"error": "Поле 'professions' должно быть списком строк."}
            updated = storage.save_professions(raw_list)
            return 200, {"status": "ok", "professions": updated}

        action = str(body.get("action", "")).strip().lower()
        if action == "add":
            updated, _ = storage.add_profession(str(body.get("name", "")))
        elif action == "delete":
            updated, _ = storage.remove_profession(str(body.get("name", "")))
        elif action == "edit":
            updated, _ = storage.update_profession(
                str(body.get("old_name", "")),
                str(body.get("new_name", "")),
            )
        else:
            return 400, {"error": "Укажите поле 'professions' или 'action' (add / edit / delete)."}

        return 200, {"status": "ok", "professions": updated}
    except ValueError as err:
        return 400, {"error": str(err)}


def process_parse_request(
    storage: VacancyStorage,
    body: dict[str, Any],
) -> tuple[int, dict[str, Any]]:
    """Обрабатывает POST /api/parse: проверяет параметры, запускает парсеры и сохраняет результат."""
    query = str(body.get("query", "") or "").strip()
    source = str(body.get("source", "all") or "all").strip().lower()

    if source != "all" and source not in PARSER_CLASSES:
        return 400, {"error": f"Неизвестная площадка: {source}"}

    raw_pages = body.get("pages", 1)
    if isinstance(raw_pages, bool):
        return 400, {"error": "Количество страниц должно быть целым числом от 1 до 5."}
    try:
        pages = int(raw_pages)
    except (ValueError, TypeError):
        return 400, {"error": "Количество страниц должно быть целым числом от 1 до 5."}

    if pages < 1 or pages > 5:
        return 400, {"error": "Количество страниц должно быть в диапазоне от 1 до 5."}

    fetched, errors = run_parsers(source=source, query=query, pages=pages)
    existing = storage.load_json()
    merged, added = storage.merge_vacancies(existing, fetched)
    storage.save_all(merged)

    stats = VacancyAnalyzer.calculate_statistics(merged)
    return 200, {
        "status": "ok" if not errors else "partial",
        "query": query,
        "source": source,
        "fetched": len(fetched),
        "added": added,
        "total": len(merged),
        "errors": errors,
        "vacancies": [v.to_dict() for v in merged],
        "stats": stats,
        "last_updated": get_last_updated(storage),
    }


class DevJobHTTPServer(HTTPServer):
    """HTTP-сервер, хранящий ссылки на хранилище данных и папку со статикой web/."""

    def __init__(
        self,
        server_address: tuple[str, int],
        storage: VacancyStorage | None = None,
        web_dir: str | Path = DEFAULT_WEB_DIR,
        quiet: bool = False,
        rate_service: ExchangeRateService | None = None,
    ):
        self.storage = storage or VacancyStorage()
        self.web_dir = Path(web_dir).resolve()
        self.quiet = quiet
        self.rate_service = rate_service or ExchangeRateService(
            cache_path=self.storage.json_path.parent / "exchange_rates.json"
        )
        super().__init__(server_address, AppRequestHandler)


class AppRequestHandler(SimpleHTTPRequestHandler):
    """Обработчик HTTP-запросов: отдаёт файлы из web/ и отвечает на REST API (/api/*)."""

    def __init__(self, request: Any, client_address: Any, server: DevJobHTTPServer):
        super().__init__(request, client_address, server, directory=str(server.web_dir))

    @property
    def storage(self) -> VacancyStorage:
        return self.server.storage  # type: ignore[attr-defined]

    @property
    def rate_service(self) -> ExchangeRateService:
        return self.server.rate_service  # type: ignore[attr-defined]

    def log_message(self, format: str, *args: Any) -> None:
        if not getattr(self.server, "quiet", False):
            super().log_message(format, *args)

    def end_headers(self) -> None:
        # Отключаем кеширование статики браузером, чтобы всегда загружались свежие web/index.html и app.js
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _send_json(self, payload: dict[str, Any], status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict[str, Any] | None:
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

    def do_GET(self) -> None:
        parsed_url = urlsplit(self.path)
        path = parsed_url.path

        if path == "/api/vacancies":
            vacancies = self.storage.load_json()
            stats = VacancyAnalyzer.calculate_statistics(vacancies)
            self._send_json({
                "vacancies": [v.to_dict() for v in vacancies],
                "stats": stats,
                "sources": SOURCE_OPTIONS,
                "last_updated": get_last_updated(self.storage),
                "exchange_rates": self.rate_service.get_rates(allow_network=True),
            })
            return

        if path == "/api/rates":
            qs = parse_qs(parsed_url.query)
            force = qs.get("refresh", ["0"])[0] in ("1", "true", "yes")
            self._send_json(self.rate_service.get_rates(allow_network=True, force_refresh=force))
            return

        if path == "/api/professions":
            professions = self.storage.load_professions()
            self._send_json({"professions": professions})
            return

        if path.startswith("/api/"):
            self._send_json({"error": "Эндпоинт не найден."}, status=404)
            return

        super().do_GET()

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        body = self._read_json_body()
        if body is None:
            self._send_json({"error": "Некорректное JSON-тело запроса."}, status=400)
            return

        if path == "/api/professions":
            status, payload = process_professions_request(self.storage, body)
            self._send_json(payload, status=status)
            return

        if path == "/api/parse":
            status, payload = process_parse_request(self.storage, body)
            if status == 200:
                payload["exchange_rates"] = self.rate_service.get_rates(allow_network=True)
            self._send_json(payload, status=status)
            return

        if path == "/api/reload":
            fmt = str(body.get("format", "json")).strip().lower()
            vacancies = self.storage.load_csv() if fmt == "csv" else self.storage.load_json()
            stats = VacancyAnalyzer.calculate_statistics(vacancies)
            self._send_json({
                "status": "ok",
                "vacancies": [v.to_dict() for v in vacancies],
                "stats": stats,
                "last_updated": get_last_updated(self.storage),
                "exchange_rates": self.rate_service.get_rates(allow_network=True),
            })
            return

        self._send_json({"error": "Эндпоинт не найден."}, status=404)

    def list_directory(self, path: str) -> None:
        self.send_error(404, "Просмотр списка файлов отключён")


def run_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    open_browser: bool = False,
    storage: VacancyStorage | None = None,
) -> None:
    """Запускает локальный веб-сервер dev-job-parser."""
    try:
        server = DevJobHTTPServer((host, port), storage=storage)
    except OSError as err:
        print(f"[!] Не удалось запустить сервер на {host}:{port} ({err}).")
        print("[i] Попробуйте указать другой порт, например: python main.py --serve --port 8080")
        return

    actual_port = server.server_address[1]
    url = f"http://{host}:{actual_port}"
    print(f"[+] Веб-интерфейс dev-job-parser запущен: {url}")
    print("[i] Для остановки сервера нажмите Ctrl+C.")

    if open_browser:
        try:
            webbrowser.open(url)
        except Exception as err:
            print(f"[!] Откройте адрес в браузере вручную: {url} ({err})")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[i] Сервер остановлен.")
    finally:
        server.server_close()


if __name__ == "__main__":
    should_open = "--no-open" not in sys.argv[1:]
    run_server(open_browser=should_open)
