"""Пакет парсеров и реестр поддерживаемых площадок."""

from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Optional, Tuple, Type

from models import Vacancy
from parsers.arbeitnow_parser import ArbeitnowParser
from parsers.base_parser import BaseParser
from parsers.devkg_parser import DevKGParser
from parsers.habr_parser import HabrParser
from parsers.hh_parser import HHParser
from parsers.local_parser import LocalHTMLParser
from parsers.remoteok_parser import RemoteOKParser
from parsers.remotive_parser import RemotiveParser


PARSER_CLASSES: Dict[str, Type[BaseParser]] = {
    "habr": HabrParser,
    "hh": HHParser,
    "devkg": DevKGParser,
    "remoteok": RemoteOKParser,
    "remotive": RemotiveParser,
    "arbeitnow": ArbeitnowParser,
    "local": LocalHTMLParser,
}

ONLINE_SOURCES: Tuple[str, ...] = (
    "habr",
    "hh",
    "devkg",
    "remoteok",
    "remotive",
    "arbeitnow",
)

SOURCE_OPTIONS: List[Dict[str, str]] = [
    {"key": "all", "label": "Все площадки"},
    {"key": "habr", "label": HabrParser.source_name},
    {"key": "hh", "label": HHParser.source_name},
    {"key": "devkg", "label": DevKGParser.source_name},
    {"key": "remoteok", "label": RemoteOKParser.source_name},
    {"key": "remotive", "label": RemotiveParser.source_name},
    {"key": "arbeitnow", "label": ArbeitnowParser.source_name},
    {"key": "local", "label": LocalHTMLParser.source_name},
]


def get_parser(source_key: str, html_file: Optional[str] = None) -> BaseParser:
    key = (source_key or "").strip().lower()
    parser_cls = PARSER_CLASSES.get(key)
    if parser_cls is None:
        supported = ", ".join(PARSER_CLASSES.keys())
        raise ValueError(f"Неизвестный источник: {source_key!r}. Доступны: {supported}")
    if key == "local" and html_file:
        return LocalHTMLParser(file_path=html_file)
    return parser_cls()


def _run_single_parser(
    src_key: str,
    query: str,
    pages: int,
    html_file: Optional[str],
) -> Tuple[List[Vacancy], Optional[str]]:
    try:
        parser = get_parser(src_key, html_file=html_file)
    except ValueError as err:
        return [], str(err)

    try:
        items = parser.parse(query=query, pages=pages)
        return items, parser.last_error
    except Exception as err:
        msg = f"{parser.source_name}: ошибка выполнения ({err})"
        print(f"[!] {msg}")
        return [], msg


def run_parsers(
    source: str = "all",
    query: str = "",
    pages: int = 1,
    html_file: Optional[str] = None,
) -> Tuple[List[Vacancy], List[str]]:
    """Запускает выбранный парсер или все онлайн-источники параллельно."""
    key = (source or "all").strip().lower()
    target_keys = list(ONLINE_SOURCES) if key in ("all", "все") else [key]

    collected: List[Vacancy] = []
    errors: List[str] = []

    if len(target_keys) == 1:
        items, err = _run_single_parser(target_keys[0], query, pages, html_file)
        collected.extend(items)
        if err:
            errors.append(err)
        return collected, errors

    with ThreadPoolExecutor(max_workers=len(target_keys)) as pool:
        futures = [
            pool.submit(_run_single_parser, src_key, query, pages, html_file)
            for src_key in target_keys
        ]
        for fut in futures:
            items, err = fut.result()
            collected.extend(items)
            if err:
                errors.append(err)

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
