"""Парсер международных IT-вакансий с площадки Arbeitnow (arbeitnow.com)."""

from typing import Any

from models import Vacancy
from parsers.base_parser import BaseParser, DEFAULT_TIMEOUT


class ArbeitnowParser(BaseParser):
    """Загружает европейские и удалённые вакансии через API Arbeitnow."""

    source_key = "arbeitnow"
    source_name = "Arbeitnow"
    BASE_URL = "https://www.arbeitnow.com/api/job-board-api"

    def __init__(self, timeout: int = DEFAULT_TIMEOUT):
        super().__init__(timeout=timeout)
        self.session.headers.update({"Accept": "application/json"})

    def parse_api_response(
        self,
        data: Any,
        query: str = "",
        limit: int = 20,
    ) -> list[Vacancy]:
        """Преобразует JSON-ответ Arbeitnow в список объектов Vacancy."""
        if not isinstance(data, dict):
            return []

        items = data.get("data")
        if not isinstance(items, list):
            return []

        vacancies: list[Vacancy] = []
        for idx, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                continue

            try:
                title = self.clean_text(item.get("title"))
                if not title:
                    continue

                raw_slug = item.get("slug") or idx
                vac_id = f"arb_{raw_slug}"
                company = self.clean_text(item.get("company_name")) or "Компания не указана"

                raw_tags = item.get("tags") if isinstance(item.get("tags"), list) else []
                extracted = self.extract_skills_from_text(title, item.get("description"))
                skills = self.merge_skills(raw_tags, extracted, limit=8)

                location = self.format_location(
                    item.get("location") or "Europe",
                    is_remote=bool(item.get("remote")),
                    remote_label="Remote",
                    default="Europe",
                )

                link = str(item.get("url") or "").strip()
                date_str = self.format_iso_date(item.get("created_at"))

                vac = Vacancy(
                    id_=vac_id,
                    title=title,
                    company=company,
                    salary_from=None,
                    salary_to=None,
                    currency="EUR",
                    salary_text="Зарплата не указана",
                    skills=skills,
                    location=location,
                    link=link,
                    source=self.source_name,
                    date=date_str,
                )

                if not self.matches_query(vac, query, extra_text=str(item.get("description") or "")):
                    continue

                vacancies.append(vac)
                if len(vacancies) >= limit:
                    break
            except Exception as err:
                print(f"[!] {self.source_name}: пропущена запись #{idx} ({err})")

        return vacancies

    def parse(self, query: str = "", pages: int = 1) -> list[Vacancy]:
        """Загружает страницы каталога Arbeitnow и фильтрует по запросу."""
        self.last_error = None
        pages_count = max(1, min(int(pages), 10))
        limit = pages_count * 20
        cleaned_query = self.clean_text(query)
        scan_pages = max(pages_count, 2) if cleaned_query else pages_count

        all_vacancies: list[Vacancy] = []
        for page in range(1, scan_pages + 1):
            data = self.fetch_json(self.BASE_URL, params={"page": page})
            if not data:
                break

            remaining = limit - len(all_vacancies)
            if remaining <= 0:
                break

            page_items = self.parse_api_response(data, query=cleaned_query, limit=remaining)
            all_vacancies.extend(page_items)

            links = data.get("links") if isinstance(data.get("links"), dict) else {}
            if not links.get("next"):
                break

        return all_vacancies[:limit]
