"""Парсер вакансий HeadHunter (веб-выдача hh.ru и JSON-схема api.hh.ru)."""

import json
from typing import Any, List, Optional

from bs4 import BeautifulSoup

from models import CURRENCY_SYMBOLS, Vacancy
from parsers.base_parser import BaseParser


class HHParser(BaseParser):
    """Загружает вакансии с hh.ru/search/vacancy (SSR state/HTML) и поддерживает API JSON."""

    source_key = "hh"
    source_name = "HeadHunter"
    SEARCH_URL = "https://hh.ru/search/vacancy"
    API_URL = "https://api.hh.ru/vacancies"

    @staticmethod
    def _format_salary_text(
        salary_from: Optional[int],
        salary_to: Optional[int],
        currency: str,
    ) -> str:
        if salary_from is None and salary_to is None:
            return "Зарплата не указана"
        symbol = CURRENCY_SYMBOLS.get(currency, currency)
        if salary_from is not None and salary_to is not None:
            return f"от {salary_from} до {salary_to} {symbol}"
        if salary_from is not None:
            return f"от {salary_from} {symbol}"
        return f"до {salary_to} {symbol}"

    @classmethod
    def _extract_api_skills(cls, item: dict) -> List[str]:
        raw_key_skills = item.get("key_skills")
        if isinstance(raw_key_skills, list) and raw_key_skills:
            skills = [
                cls.clean_text(s.get("name"))
                for s in raw_key_skills
                if isinstance(s, dict) and s.get("name")
            ]
            if skills:
                return skills

        snippet = item.get("snippet") if isinstance(item.get("snippet"), dict) else {}
        return cls.extract_skills_from_text(
            item.get("name"),
            snippet.get("requirement"),
            snippet.get("responsibility"),
        )

    @classmethod
    def _extract_web_skills(cls, item: dict) -> List[str]:
        raw_tags = item.get("tags") if isinstance(item.get("tags"), list) else []
        tag_skills = [
            cls.clean_text(t.get("text") if isinstance(t, dict) else t)
            for t in raw_tags
            if t
        ]
        tag_skills = [t for t in tag_skills if t]

        snippet = item.get("snippet") if isinstance(item.get("snippet"), dict) else {}
        extracted = cls.extract_skills_from_text(
            item.get("name"),
            snippet.get("requirement"),
            snippet.get("responsibility"),
        )
        merged: List[str] = []
        seen = set()
        for skill in tag_skills + extracted:
            key = skill.lower()
            if key not in seen:
                seen.add(key)
                merged.append(skill)
        return merged[:8]

    def parse_api_response(self, data: Any) -> List[Vacancy]:
        if not isinstance(data, dict):
            return []
        items = data.get("items")
        if not isinstance(items, list):
            return []

        vacancies: List[Vacancy] = []
        for idx, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                continue
            try:
                title = self.clean_text(item.get("name"))
                if not title:
                    continue

                raw_id = item.get("id") or str(idx)
                vac_id = f"hh_{raw_id}"

                employer = item.get("employer") if isinstance(item.get("employer"), dict) else {}
                company = self.clean_text(employer.get("name")) or "Компания не указана"

                salary_obj = item.get("salary") if isinstance(item.get("salary"), dict) else None
                salary_from = salary_obj.get("from") if salary_obj else None
                salary_to = salary_obj.get("to") if salary_obj else None
                currency = (salary_obj.get("currency") if salary_obj else None) or "RUB"
                salary_text = self._format_salary_text(salary_from, salary_to, currency.upper())

                area = item.get("area") if isinstance(item.get("area"), dict) else {}
                city = self.clean_text(area.get("name")) or "Не указано"

                schedule = item.get("schedule") if isinstance(item.get("schedule"), dict) else {}
                work_formats = item.get("work_format") if isinstance(item.get("work_format"), list) else []
                is_remote = (
                    schedule.get("id") == "remote"
                    or "удален" in str(schedule.get("name", "")).lower()
                    or any(
                        isinstance(wf, dict) and str(wf.get("id", "")).upper() == "REMOTE"
                        for wf in work_formats
                    )
                )
                location = f"{city} • Удаленно" if is_remote and "удален" not in city.lower() else city

                link = item.get("alternate_url") or item.get("url") or ""
                skills = self._extract_api_skills(item)
                date_str = self.format_iso_date(item.get("published_at"))

                vacancies.append(
                    Vacancy(
                        id_=vac_id,
                        title=title,
                        company=company,
                        salary_from=salary_from,
                        salary_to=salary_to,
                        currency=currency,
                        salary_text=salary_text,
                        skills=skills,
                        location=location,
                        link=link,
                        source=self.source_name,
                        date=date_str,
                    )
                )
            except Exception as err:
                print(f"[!] {self.source_name}: ошибка обработки API-записи #{idx}: {err}")
                continue

        return vacancies

    def parse_web_html(self, html_content: Optional[str]) -> List[Vacancy]:
        if not html_content or not isinstance(html_content, str):
            return []

        try:
            soup = BeautifulSoup(html_content, "html.parser")
        except Exception as err:
            self.last_error = f"{self.source_name}: ошибка разбора HTML ({err})"
            print(f"[!] {self.last_error}")
            return []

        # Извлекаем структурированное SSR-состояние hh.ru (template#HH-Lux-InitialState)
        tpl = soup.find("template", id="HH-Lux-InitialState")
        if tpl:
            try:
                state = json.loads(tpl.get_text())
                raw_vacs = (state.get("vacancySearchResult") or {}).get("vacancies") or []
                parsed = self._parse_initial_state_vacancies(raw_vacs)
                if parsed:
                    return parsed
            except (json.JSONDecodeError, TypeError, AttributeError):
                pass

        # Резервный HTML-парсинг карточек выдачи
        cards = soup.select("[data-qa='vacancy-serp__vacancy']")
        vacancies: List[Vacancy] = []
        for idx, card in enumerate(cards, start=1):
            try:
                title_elem = card.select_one("[data-qa='serp-item__title']")
                title = self.clean_text(title_elem.get_text()) if title_elem else ""
                if not title:
                    continue
                link = (title_elem.get("href") or "").split("?")[0]
                vac_id = f"hh_{link.rstrip('/').split('/')[-1] if link else idx}"

                company_elem = card.select_one("[data-qa='vacancy-serp__vacancy-employer']")
                company = self.clean_text(company_elem.get_text()) if company_elem else "Компания не указана"

                salary_elem = card.select_one("[data-qa='vacancy-serp__vacancy-compensation']")
                salary_raw = self.clean_text(salary_elem.get_text()) if salary_elem else "Зарплата не указана"
                s_from, s_to, curr = self.parse_salary(salary_raw)

                loc_elem = card.select_one("[data-qa='vacancy-serp__vacancy-address']")
                location = self.clean_text(loc_elem.get_text()) if loc_elem else "Не указано"

                vacancies.append(
                    Vacancy(
                        id_=vac_id,
                        title=title,
                        company=company,
                        salary_from=s_from,
                        salary_to=s_to,
                        currency=curr,
                        salary_text=salary_raw,
                        skills=self.extract_skills_from_text(title),
                        location=location,
                        link=link,
                        source=self.source_name,
                        date="",
                    )
                )
            except Exception as err:
                print(f"[!] {self.source_name}: ошибка HTML-карточки #{idx}: {err}")
                continue
        return vacancies

    def _parse_initial_state_vacancies(self, items: list) -> List[Vacancy]:
        vacancies: List[Vacancy] = []
        for idx, item in enumerate(items, start=1):
            if not isinstance(item, dict) or item.get("@isAdv"):
                continue
            try:
                title = self.clean_text(item.get("name"))
                if not title:
                    continue

                raw_id = item.get("vacancyId") or str(idx)
                vac_id = f"hh_{raw_id}"

                company_obj = item.get("company") if isinstance(item.get("company"), dict) else {}
                company = self.clean_text(
                    company_obj.get("visibleName") or company_obj.get("name")
                ) or "Компания не указана"

                comp = item.get("compensation") if isinstance(item.get("compensation"), dict) else {}
                if not comp or "noCompensation" in comp:
                    salary_from, salary_to, currency = None, None, "RUB"
                    salary_text = "Зарплата не указана"
                else:
                    salary_from = comp.get("from")
                    salary_to = comp.get("to")
                    currency = comp.get("currencyCode") or "RUB"
                    salary_text = self._format_salary_text(salary_from, salary_to, str(currency).upper())

                area = item.get("area") if isinstance(item.get("area"), dict) else {}
                city = self.clean_text(area.get("name")) or "Не указано"

                work_formats = item.get("workFormats") if isinstance(item.get("workFormats"), list) else []
                is_remote = item.get("@workSchedule") == "remote" or any(
                    isinstance(wf, dict)
                    and "REMOTE" in [str(x).upper() for x in (wf.get("workFormatsElement") or [])]
                    for wf in work_formats
                )
                location = f"{city} • Удаленно" if is_remote and "удален" not in city.lower() else city

                links = item.get("links") if isinstance(item.get("links"), dict) else {}
                link = links.get("desktop") or (f"https://hh.ru/vacancy/{raw_id}" if item.get("vacancyId") else "")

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
                        skills=self._extract_web_skills(item),
                        location=location,
                        link=link,
                        source=self.source_name,
                        date=date_str,
                    )
                )
            except Exception as err:
                print(f"[!] {self.source_name}: ошибка SSR-записи #{idx}: {err}")
                continue
        return vacancies

    def parse(self, query: str = "", pages: int = 1) -> List[Vacancy]:
        self.last_error = None
        pages = max(1, min(int(pages), 10))
        all_vacancies: List[Vacancy] = []

        for page_idx in range(pages):
            params = {
                "text": self.clean_text(query) or "разработчик",
                "page": page_idx,
                "items_on_page": 20,
                "order_by": "relevance",
            }
            html = self.fetch_html(self.SEARCH_URL, params=params)
            if not html:
                break

            parsed_page = self.parse_web_html(html)
            if not parsed_page:
                break

            all_vacancies.extend(parsed_page)

        return all_vacancies
