"""Реестр парсеров и единая функция их запуска (демонстрация полиморфизма)."""

from pathlib import Path

from models import Vacancy
from parsers.arbeitnow_parser import ArbeitnowParser
from parsers.base_parser import BaseParser
from parsers.devkg_parser import DevKGParser
from parsers.habr_parser import HabrParser
from parsers.hh_parser import HHParser
from parsers.local_parser import LocalHTMLParser
from parsers.remoteok_parser import RemoteOKParser
from parsers.remotive_parser import RemotiveParser


# Словарь всех доступных классов-парсеров (наследников BaseParser)
PARSER_CLASSES: dict[str, type[BaseParser]] = {
    "habr": HabrParser,
    "hh": HHParser,
    "devkg": DevKGParser,
    "remoteok": RemoteOKParser,
    "remotive": RemotiveParser,
    "arbeitnow": ArbeitnowParser,
    "local": LocalHTMLParser,
}

# Онлайн-площадки, которые обходятся при выборе режима "all"
ONLINE_SOURCES: tuple[str, ...] = (
    "habr",
    "hh",
    "devkg",
    "remoteok",
    "remotive",
    "arbeitnow",
)

# Список площадок для меню CLI и веб-интерфейса
SOURCE_OPTIONS: list[dict[str, str]] = [
    {"key": "all", "label": "Все площадки"},
    {"key": "habr", "label": HabrParser.source_name},
    {"key": "hh", "label": HHParser.source_name},
    {"key": "devkg", "label": DevKGParser.source_name},
    {"key": "remoteok", "label": RemoteOKParser.source_name},
    {"key": "remotive", "label": RemotiveParser.source_name},
    {"key": "arbeitnow", "label": ArbeitnowParser.source_name},
    {"key": "local", "label": LocalHTMLParser.source_name},
]


def get_parser(source_key: str, html_file: str | Path | None = None) -> BaseParser:
    """Создаёт экземпляр нужного парсера по ключу площадки."""
    key = (source_key or "").strip().lower()
    parser_cls = PARSER_CLASSES.get(key)
    if parser_cls is None:
        supported = ", ".join(PARSER_CLASSES.keys())
        raise ValueError(f"Неизвестный источник: {source_key!r}. Доступны: {supported}")

    if key == "local" and html_file:
        return LocalHTMLParser(file_path=html_file)
    return parser_cls()


def run_parsers(
    source: str = "all",
    query: str = "",
    pages: int = 1,
    html_file: str | Path | None = None,
) -> tuple[list[Vacancy], list[str]]:
    """
    Последовательно запускает выбранный парсер или все онлайн-площадки.

    Принцип ООП — ПОЛИМОРФИЗМ:
    в цикле for мы работаем с объектами разных классов-наследников BaseParser
    единообразно, вызывая у каждого один и тот же метод parser.parse().
    """
    key = (source or "all").strip().lower()
    target_keys = list(ONLINE_SOURCES) if key in ("all", "все") else [key]

    collected: list[Vacancy] = []
    errors: list[str] = []
    total_sources = len(target_keys)

    for index, src_key in enumerate(target_keys, start=1):
        try:
            parser = get_parser(src_key, html_file=html_file)
        except ValueError as err:
            errors.append(str(err))
            print(f"[!] {err}")
            continue

        print(f"[*] [{index}/{total_sources}] Парсинг площадки: {parser.source_name}...")
        try:
            items = parser.parse(query=query, pages=pages)
            collected.extend(items)
            if parser.last_error:
                errors.append(parser.last_error)
            else:
                print(f"[+] {parser.source_name}: найдено {len(items)} вакансий.")
        except Exception as err:
            msg = f"{parser.source_name}: ошибка выполнения ({err})"
            errors.append(msg)
            print(f"[!] {msg}")

    return collected, errors


__all__ = [
    "BaseParser",
    "HabrParser",
    "HHParser",
    "DevKGParser",
    "RemoteOKParser",
    "RemotiveParser",
    "ArbeitnowParser",
    "LocalHTMLParser",
    "PARSER_CLASSES",
    "ONLINE_SOURCES",
    "SOURCE_OPTIONS",
    "get_parser",
    "run_parsers",
]
