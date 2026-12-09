"""Парсер удалённых IT-вакансий через публичный API RemoteOK."""

from typing import Any

from models import Vacancy
from parsers.base_parser import BaseParser, DEFAULT_TIMEOUT


class RemoteOKParser(BaseParser):
    """Загружает удалённые вакансии с https://remoteok.com/api."""

    source_key = "remoteok"
    source_name = "RemoteOK"
    BASE_URL = "https://remoteok.com/api"

    def __init__(self, timeout: int = DEFAULT_TIMEOUT):
        super().__init__(timeout=timeout)
        self.session.headers.update({
            "User-Agent": "DevJobParser/1.0 (https://github.com/dev-job-parser)",
            "Accept": "application/json",
        })

    def parse_api_response(
        self,
        data: Any,
        query: str = "",
        limit: int = 20,
    ) -> list[Vacancy]:
        """Преобразует JSON-список RemoteOK в список объектов Vacancy."""
        if not isinstance(data, list):
            return []

        vacancies: list[Vacancy] = []
        for idx, item in enumerate(data, start=1):
            if not isinstance(item, dict):
                continue
            # Первый элемент ответа RemoteOK — служебное предупреждение без вакансии
            if "legal" in item and not item.get("position"):
                continue

            try:
                title = self.clean_text(item.get("position"))
                if not title:
                    continue

                raw_id = item.get("id") or item.get("slug") or idx
                vac_id = f"rok_{raw_id}"
                company = self.clean_text(item.get("company")) or "Компания не указана"

                salary_min = self.to_positive_int(item.get("salary_min"))
                salary_max = self.to_positive_int(item.get("salary_max"))
                # Отсекаем явные аномалии API (например, $1 или $4 000 000 в год)
                if salary_min is not None and (salary_min < 500 or salary_min > 1_000_000):
                    salary_min = None
                if salary_max is not None and (salary_max < 500 or salary_max > 1_000_000):
                    salary_max = None

                salary_period = self.detect_salary_period(
                    currency="USD",
                    salary_from=salary_min,
                    salary_to=salary_max,
                    default_period="yearly",
                )
                salary_text = self.format_salary_text(salary_min, salary_max, "USD")

                raw_tags = item.get("tags") if isinstance(item.get("tags"), list) else []
                skills = self.merge_skills(raw_tags, limit=8)

                location = self.format_location(
                    item.get("location"),
                    is_remote=True,
                    remote_label="Remote",
                )

                raw_url = str(item.get("url") or "").strip()
                if not raw_url and item.get("slug"):
                    raw_url = f"https://remoteok.com/remote-jobs/{item['slug']}"

                date_str = self.format_iso_date(item.get("date"))

                vac = Vacancy(
                    id_=vac_id,
                    title=title,
                    company=company,
                    salary_from=salary_min,
                    salary_to=salary_max,
                    currency="USD",
                    salary_text=salary_text,
                    skills=skills,
                    location=location,
                    link=raw_url,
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
        """Загружает вакансии из API RemoteOK и отбирает подходящие по запросу."""
        self.last_error = None
        limit = max(1, min(int(pages), 10)) * 20
        data = self.fetch_json(self.BASE_URL)
        if not data:
            return []
        return self.parse_api_response(data, query=query, limit=limit)
