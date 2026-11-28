"""Точка входа: разбор аргументов запуска и инициализация приложения."""

import argparse
import sys
from typing import List, Optional

from cli import ConsoleApp
from parsers import PARSER_CLASSES, run_parsers
from server import run_server
from storage import DataManager


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Парсер IT-вакансий (CLI, пакетный запуск и локальный веб-сервер)",
    )
    parser.add_argument(
        "--parse",
        action="store_true",
        help="Выполнить парсинг и сохранить результаты без запуска интерактивного меню",
    )
    parser.add_argument(
        "--source",
        default="all",
        choices=["all", *PARSER_CLASSES.keys()],
        help="Площадка для парсинга (по умолчанию all)",
    )
    parser.add_argument(
        "--query",
        default="",
        help="Поисковый запрос или профессия (например: Python)",
    )
    parser.add_argument(
        "--pages",
        type=int,
        default=1,
        help="Количество страниц для онлайн-источников (1-10)",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Использовать локальный HTML-снимок (эквивалентно --source local)",
    )
    parser.add_argument(
        "--html-file",
        default=None,
        help="Путь к локальному HTML-файлу для источника local",
    )
    parser.add_argument(
        "--serve",
        action="store_true",
        help="Запустить локальный HTTP-сервер веб-интерфейса",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Адрес хоста для --serve (по умолчанию 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Порт для --serve (по умолчанию 8000)",
    )
    parser.add_argument(
        "--open",
        action="store_true",
        help="Открыть браузер при запуске --serve",
    )
    return parser


def run_cli_parse(
    storage: DataManager,
    source: str,
    query: str,
    pages: int,
    html_file: Optional[str] = None,
) -> int:
    fetched, errors = run_parsers(source=source, query=query, pages=pages, html_file=html_file)
    for err in errors:
        print(f"[!] {err}")

    existing = storage.load_json()
    merged, added = storage.merge_vacancies(existing, fetched)
    storage.save_all(merged)

    print(
        f"[+] Источник: {source} | Запрос: '{query or 'все'}' | "
        f"Получено: {len(fetched)} | Добавлено новых: {added} | Всего: {len(merged)}"
    )
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    args = build_arg_parser().parse_args(argv)
    storage = DataManager()

    if args.serve:
        run_server(
            host=args.host,
            port=args.port,
            open_browser=args.open,
            storage=storage,
        )
        return 0

    if args.parse:
        source = "local" if args.offline else args.source
        return run_cli_parse(
            storage=storage,
            source=source,
            query=args.query,
            pages=args.pages,
            html_file=args.html_file,
        )

    app = ConsoleApp(storage=storage)
    app.run()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nОстановлено пользователем.")
        sys.exit(0)
    except Exception as fatal_error:
        print(f"[!] Ошибка запуска: {fatal_error}")
        sys.exit(1)
