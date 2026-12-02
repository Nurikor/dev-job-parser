"""Точка входа dev-job-parser: запуск CLI, пакетного парсинга или веб-сервера."""

import argparse
import sys

from cli import ConsoleApp
from parsers import PARSER_CLASSES, run_parsers
from server import run_server
from storage import VacancyStorage


def build_arg_parser() -> argparse.ArgumentParser:
    """Настраивает аргументы командной строки."""
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="dev-job-parser — парсер IT-вакансий (CLI и веб-интерфейс)",
    )
    parser.add_argument(
        "--parse",
        action="store_true",
        help="Выполнить парсинг и сохранить данные в JSON/CSV без открытия меню",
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
        help="Поисковый запрос или специальность (например: Python)",
    )
    parser.add_argument(
        "--pages",
        type=int,
        default=1,
        help="Количество страниц для онлайн-источников (от 1 до 10)",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Парсить локальный HTML-файл (эквивалент --source local)",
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
        help="Хост веб-сервера (по умолчанию 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Порт веб-сервера (от 1 до 65535, по умолчанию 8000)",
    )
    parser.add_argument(
        "--open",
        action="store_true",
        help="Автоматически открыть веб-интерфейс в браузере",
    )
    return parser


def run_cli_parse(
    storage: VacancyStorage,
    source: str,
    query: str,
    pages: int,
    html_file: str | None = None,
) -> int:
    """Выполняет пакетный парсинг, удаляет дубликаты и сохраняет JSON/CSV."""
    if pages < 1 or pages > 10:
        print("[!] Ошибка: параметр --pages должен быть от 1 до 10.")
        return 1

    fetched, errors = run_parsers(source=source, query=query, pages=pages, html_file=html_file)
    if errors:
        print(f"[!] Предупреждений/ошибок при сборе: {len(errors)}")

    existing = storage.load_json()
    merged, added = storage.merge_vacancies(existing, fetched)
    storage.save_all(merged)

    print(
        f"[+] Итог | Площадка: {source} | Запрос: '{query or 'все'}' | "
        f"Собрано: {len(fetched)} | Новых: {added} | Всего в базе: {len(merged)}"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    """Определяет режим запуска и запускает нужный модуль."""
    args = build_arg_parser().parse_args(argv)
    storage = VacancyStorage()

    if args.serve:
        if args.port < 1 or args.port > 65535:
            print("[!] Ошибка: порт должен быть в диапазоне от 1 до 65535.")
            return 1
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
        print("\nРабота программы прервана пользователем.")
        sys.exit(0)
    except Exception as fatal_error:
        print(f"[!] Критическая ошибка запуска: {fatal_error}")
        sys.exit(1)
