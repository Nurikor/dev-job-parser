"""Парсер международных удалённых IT-вакансий с Remotive (remotive.com)."""

from typing import Any

from models import Vacancy
from parsers.base_parser import BaseParser, DEFAULT_TIMEOUT


class RemotiveParser(BaseParser):
    """Загружает удалённые вакансии через API https://remotive.com/api/remote-jobs."""

    source_key = "remotive"
    source_name = "Remotive"
    BASE_URL = "https://remotive.com/api/remote-jobs"

    def __init__(self, timeout: int = DEFAULT_TIMEOUT):
        super().__init__(timeout=timeout)
        self.session.headers.update({"Accept": "application/json"})

    def parse_api_response(
        self,
        data: Any,
        query: str = "",
        limit: int = 20,
    ) -> list[Vacancy]:
        """Преобразует JSON-ответ Remotive в список объектов Vacancy."""
        if not isinstance(data, dict):
            return []

        jobs = data.get("jobs")
        if not isinstance(jobs, list):
            return []

        vacancies: list[Vacancy] = []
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
                    s_from, s_to, currency = self.parse_salary(salary_raw, default_currency="USD")
                    salary_text = salary_raw if (s_from is not None or s_to is not None) else "Зарплата не указана"
                    salary_period = self.detect_salary_period(
                        salary_raw,
                        currency=currency,
                        salary_from=s_from,
                        salary_to=s_to,
                        default_period="yearly",
                    )
                else:
                    s_from, s_to, currency = None, None, "USD"
                    salary_text = "Зарплата не указана"
                    salary_period = "yearly"

                raw_tags = item.get("tags") if isinstance(item.get("tags"), list) else []
                skills = self.merge_skills(raw_tags, limit=8)
                if not skills and item.get("category"):
                    skills = [self.clean_text(item.get("category"))]

                location = self.format_location(
                    item.get("candidate_required_location"),
                    is_remote=True,
                    remote_label="Remote",
                )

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
                    salary_period=salary_period,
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
        """Загружает удалённые вакансии с Remotive по заданному запросу."""
        self.last_error = None
        limit = max(1, min(int(pages), 10)) * 20
        cleaned_query = self.clean_text(query)

        params: dict[str, Any] = {"limit": limit}
        if cleaned_query:
            params["search"] = cleaned_query

        data = self.fetch_json(self.BASE_URL, params=params)
        if not data:
            return []
        return self.parse_api_response(data, query=cleaned_query, limit=limit)
