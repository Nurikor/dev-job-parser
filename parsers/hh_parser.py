"""Парсер вакансий с площадки HeadHunter (bishkek.headhunter.kg)."""

import json
from typing import Any

from bs4 import BeautifulSoup

from models import Vacancy
from parsers.base_parser import BaseParser, DEFAULT_TIMEOUT


class HHParser(BaseParser):
    """
    Парсер веб-выдачи bishkek.headhunter.kg/search/vacancy.

    Извлекает структурированные данные из SSR-блока страницы
    (template#HH-Lux-InitialState), а при его отсутствии — из HTML-карточек.
    """

    source_key = "hh"
    source_name = "HeadHunter"
    BASE_URL = "https://bishkek.headhunter.kg/search/vacancy"
    SITE_DOMAIN = "https://bishkek.headhunter.kg"

    def __init__(self, timeout: int = DEFAULT_TIMEOUT):
        super().__init__(timeout=timeout)

    @staticmethod
    def _is_remote_ssr(item: dict[str, Any]) -> bool:
        """Проверяет признак удалённой работы в SSR-объекте hh.ru."""
        if item.get("@workSchedule") == "remote":
            return True

        work_formats = item.get("workFormats")
        if not isinstance(work_formats, list):
            return False

        for wf in work_formats:
            if not isinstance(wf, dict):
                continue
            elements = wf.get("workFormatsElement")
            if isinstance(elements, list):
                for elem in elements:
                    if str(elem).upper() == "REMOTE":
                        return True
        return False

    def _extract_ssr_skills(self, item: dict[str, Any]) -> list[str]:
        """Собирает навыки из тегов вакансии и её краткого описания."""
        tag_skills: list[str] = []
        raw_tags = item.get("tags")
        if isinstance(raw_tags, list):
            for tag in raw_tags:
                if isinstance(tag, dict):
                    tag_skills.append(self.clean_text(tag.get("text")))
                elif tag:
                    tag_skills.append(self.clean_text(tag))

        snippet = item.get("snippet") if isinstance(item.get("snippet"), dict) else {}
        extracted = self.extract_skills_from_text(
            item.get("name"),
            snippet.get("requirement"),
            snippet.get("responsibility"),
        )
        return self.merge_skills(tag_skills, extracted, limit=8)

    def _parse_ssr_items(self, items: list[Any]) -> list[Vacancy]:
        """Преобразует список SSR-словарей hh.ru в объекты Vacancy."""
        vacancies: list[Vacancy] = []

        for idx, item in enumerate(items, start=1):
            if not isinstance(item, dict) or item.get("@isAdv"):
                continue

            try:
                title = self.clean_text(item.get("name"))
                if not title:
                    continue

                raw_id = item.get("vacancyId") or idx
                vac_id = f"hh_{raw_id}"

                company_obj = item.get("company") if isinstance(item.get("company"), dict) else {}
                company = self.clean_text(
                    company_obj.get("visibleName") or company_obj.get("name")
                ) or "Компания не указана"

                comp = item.get("compensation") if isinstance(item.get("compensation"), dict) else {}
                if not comp or "noCompensation" in comp:
                    salary_from, salary_to, currency = None, None, "RUB"
                    salary_text = "Зарплата не указана"
                    salary_period = "monthly"
                else:
                    salary_from = self.to_positive_int(comp.get("from"))
                    salary_to = self.to_positive_int(comp.get("to"))
                    currency = str(comp.get("currencyCode") or "RUB").upper()
                    salary_text = self.format_salary_text(salary_from, salary_to, currency)
                    salary_period = self.detect_salary_period(
                        salary_text,
                        currency=currency,
                        salary_from=salary_from,
                        salary_to=salary_to,
                        default_period="monthly",
                    )

                area = item.get("area") if isinstance(item.get("area"), dict) else {}
                location = self.format_location(
                    area.get("name"),
                    is_remote=self._is_remote_ssr(item),
                    remote_label="Удаленно",
                )

                links = item.get("links") if isinstance(item.get("links"), dict) else {}
                link = links.get("desktop") or (
                    f"{self.SITE_DOMAIN}/vacancy/{raw_id}" if item.get("vacancyId") else ""
                )

                pub = item.get("publicationTime") if isinstance(item.get("publicationTime"), dict) else {}
                date_str = self.format_iso_date(pub.get("$") or item.get("creationTime"))

                vacancies.append(
                    Vacancy(
                        id_=vac_id,
                        title=title,
                        company=company,
                        salary_from=salary_from,
                        salary_to=salary_to,
                        currency=currency,
                        salary_text=salary_text,
                        skills=self._extract_ssr_skills(item),
                        location=location,
                        link=link,
                        source=self.source_name,
                        date=date_str,
                        salary_period=salary_period,
                    )
                )
            except Exception as err:
                print(f"[!] {self.source_name}: пропущена SSR-запись #{idx} ({err})")

        return vacancies

    def _parse_html_cards(self, soup: BeautifulSoup) -> list[Vacancy]:
        """Резервный разбор HTML-карточек выдачи, если SSR-блок недоступен."""
        cards = soup.select("[data-qa='vacancy-serp__vacancy']")
        vacancies: list[Vacancy] = []

        for idx, card in enumerate(cards, start=1):
            try:
                title_elem = card.select_one("[data-qa='serp-item__title']")
                title = self.clean_text(title_elem.get_text()) if title_elem else ""
                if not title:
                    continue

                raw_href = str(title_elem.get("href", "")) if title_elem else ""
                link = raw_href.split("?")[0]
                tail = link.rstrip("/").split("/")[-1] if link else str(idx)
                vac_id = f"hh_{tail}"

                company_elem = card.select_one("[data-qa='vacancy-serp__vacancy-employer']")
                company = self.clean_text(company_elem.get_text()) if company_elem else "Компания не указана"

                salary_elem = card.select_one("[data-qa='vacancy-serp__vacancy-compensation']")
                salary_raw = self.clean_text(salary_elem.get_text()) if salary_elem else "Зарплата не указана"
                s_from, s_to, currency = self.parse_salary(salary_raw)
                salary_period = self.detect_salary_period(
                    salary_raw,
                    currency=currency,
                    salary_from=s_from,
                    salary_to=s_to,
                    default_period="monthly",
                )

                loc_elem = card.select_one("[data-qa='vacancy-serp__vacancy-address']")
                location = self.clean_text(loc_elem.get_text()) if loc_elem else "Не указано"

                vacancies.append(
                    Vacancy(
                        id_=vac_id,
                        title=title,
                        company=company,
                        salary_from=s_from,
                        salary_to=s_to,
                        currency=currency,
                        salary_text=salary_raw,
                        skills=self.extract_skills_from_text(title),
                        location=location,
                        link=link,
                        source=self.source_name,
                        date="",
                        salary_period=salary_period,
                    )
                )
            except Exception as err:
                print(f"[!] {self.source_name}: пропущена HTML-карточка #{idx} ({err})")

        return vacancies

    def parse_html(self, html_content: str | None) -> list[Vacancy]:
        """Разбирает HTML-страницу поиска hh.ru."""
        if not html_content or not isinstance(html_content, str):
            return []

        soup = BeautifulSoup(html_content, "html.parser")
        tpl = soup.find("template", id="HH-Lux-InitialState")
        if tpl:
            try:
                state = json.loads(tpl.get_text())
                search_result = state.get("vacancySearchResult") or {}
                raw_items = search_result.get("vacancies") or []
                parsed = self._parse_ssr_items(raw_items)
                if parsed:
                    return parsed
            except (json.JSONDecodeError, TypeError, AttributeError):
                pass

        fallback_items = self._parse_html_cards(soup)
        if not fallback_items:
            h1_texts = " ".join(h.get_text(" ", strip=True).lower() for h in soup.find_all("h1"))
            if "vpn" in h1_texts:
                self.last_error = (
                    f"{self.source_name}: сайт ограничил выдачу из-за активного VPN "
                    "(проверьте сетевое подключение или региональный домен headhunter.kg)"
                )
            else:
                self.last_error = (
                    f"{self.source_name}: карточки вакансий не найдены "
                    "(возможно, изменилась HTML-структура страницы)"
                )
        return fallback_items

    def parse(self, query: str = "", pages: int = 1) -> list[Vacancy]:
        """Загружает и парсит заданное число страниц выдачи hh.ru."""
        self.last_error = None
        pages_count = max(1, min(int(pages), 10))
        all_vacancies: list[Vacancy] = []

        for page_idx in range(pages_count):
            params = {
                "text": self.clean_text(query) or "разработчик",
                "page": page_idx,
                "items_on_page": 20,
                "order_by": "relevance",
            }
            html = self.fetch_html(self.BASE_URL, params=params)
            if not html:
                break

            page_items = self.parse_html(html)
            if not page_items:
                break
            all_vacancies.extend(page_items)

        return all_vacancies
