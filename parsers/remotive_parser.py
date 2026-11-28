"""Парсер международных удалённых IT-вакансий с Remotive (remotive.com)."""

from typing import Any, Dict, List

from models import Vacancy
from parsers.base_parser import BaseParser


class RemotiveParser(BaseParser):
    """Загружает удалённые вакансии через публичный API https://remotive.com/api/remote-jobs."""

    source_key = "remotive"
    source_name = "Remotive"
    BASE_URL = "https://remotive.com/api/remote-jobs"

    def __init__(self, timeout: int = 12):
        super().__init__(timeout=timeout)
        self.session.headers.update({"Accept": "application/json"})

    def parse_api_response(self, data: Any, query: str = "", limit: int = 20) -> List[Vacancy]:
        if not isinstance(data, dict):
            return []
        jobs = data.get("jobs")
        if not isinstance(jobs, list):
            return []

        q = self.clean_text(query).lower()
        vacancies: List[Vacancy] = []

        for idx, item in enumerate(jobs, start=1):
            if not isinstance(item, dict):
                continue
            try:
                title = self.clean_text(item.get("title"))
                if not title:
                    continue

                vac_id = f"rem_{item.get('id') or idx}"
                company = self.clean_text(item.get("company_name")) or "Компания не указана"

                salary_raw = self.clean_text(item.get("salary"))
                if salary_raw:
                    s_from, s_to, currency = self.parse_salary(salary_raw)
                    if s_from is None and s_to is None:
                        salary_text = "Зарплата не указана"
                    else:
                        salary_text = salary_raw
                        if currency == "RUB" and "$" not in salary_raw:
                            currency = "USD"
                else:
                    s_from, s_to, currency = None, None, "USD"
                    salary_text = "Зарплата не указана"

                raw_tags = item.get("tags") if isinstance(item.get("tags"), list) else []
                skills = [self.clean_text(t) for t in raw_tags if self.clean_text(t)][:8]
                if not skills and item.get("category"):
                    skills = [self.clean_text(item.get("category"))]

                raw_loc = self.clean_text(item.get("candidate_required_location"))
                if raw_loc:
                    location = raw_loc if "remote" in raw_loc.lower() else f"{raw_loc} • Remote"
                else:
                    location = "Worldwide • Remote"

                link = str(item.get("url") or "").strip()
                date_str = self.format_iso_date(item.get("publication_date"))

                vac = Vacancy(
                    id_=vac_id,
                    title=title,
                    company=company,
                    salary_from=s_from,
                    salary_to=s_to,
                    currency=currency,
                    salary_text=salary_text,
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
        limit = max(1, min(int(pages), 10)) * 20
        params: Dict[str, Any] = {"limit": limit}
        cleaned_query = self.clean_text(query)
        if cleaned_query:
            params["search"] = cleaned_query

        data = self.fetch_json(self.BASE_URL, params=params)
        if not data:
            return []
        return self.parse_api_response(data, query=cleaned_query, limit=limit)
