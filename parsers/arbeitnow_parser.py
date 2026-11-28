"""Парсер международных IT-вакансий с Arbeitnow (arbeitnow.com)."""

from typing import Any, List

from models import Vacancy
from parsers.base_parser import BaseParser


class ArbeitnowParser(BaseParser):
    """Загружает международные вакансии через API https://www.arbeitnow.com/api/job-board-api."""

    source_key = "arbeitnow"
    source_name = "Arbeitnow"
    BASE_URL = "https://www.arbeitnow.com/api/job-board-api"

    def __init__(self, timeout: int = 12):
        super().__init__(timeout=timeout)
        self.session.headers.update({"Accept": "application/json"})

    def parse_api_response(self, data: Any, query: str = "", limit: int = 20) -> List[Vacancy]:
        if not isinstance(data, dict):
            return []
        items = data.get("data")
        if not isinstance(items, list):
            return []

        q = self.clean_text(query).lower()
        vacancies: List[Vacancy] = []

        for idx, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                continue
            try:
                title = self.clean_text(item.get("title"))
                if not title:
                    continue

                raw_slug = item.get("slug") or str(idx)
                vac_id = f"arb_{raw_slug}"
                company = self.clean_text(item.get("company_name")) or "Компания не указана"

                raw_tags = item.get("tags") if isinstance(item.get("tags"), list) else []
                tag_skills = [self.clean_text(t) for t in raw_tags if self.clean_text(t)]
                extracted = self.extract_skills_from_text(title, item.get("description"))
                skills = list(dict.fromkeys(tag_skills + extracted))[:8]

                raw_loc = self.clean_text(item.get("location")) or "Europe"
                if item.get("remote") and "remote" not in raw_loc.lower():
                    location = f"{raw_loc} • Remote"
                else:
                    location = raw_loc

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

                description = self.strip_html(item.get("description")).lower()
                if q and not (vac.matches_keyword(q) or q in description):
                    continue

                vacancies.append(vac)
                if len(vacancies) >= limit:
                    break
            except Exception as err:
                print(f"[!] {self.source_name}: ошибка обработки записи #{idx}: {err}")
                continue

        return vacancies

    def parse(self, query: str = "", pages: int = 1) -> List[Vacancy]:
        self.last_error = None
        pages = max(1, min(int(pages), 10))
        limit = pages * 20
        cleaned_query = self.clean_text(query)

        all_vacancies: List[Vacancy] = []
        scan_pages = max(pages, 2) if cleaned_query else pages

        for page in range(1, scan_pages + 1):
            data = self.fetch_json(self.BASE_URL, params={"page": page})
            if not data:
                break

            remaining = limit - len(all_vacancies)
            if remaining <= 0:
                break

            parsed_page = self.parse_api_response(data, query=cleaned_query, limit=remaining)
            all_vacancies.extend(parsed_page)
            if not (data.get("links") or {}).get("next"):
                break

        return all_vacancies[:limit]
