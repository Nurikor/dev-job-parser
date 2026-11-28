"""Парсер удалённых IT-вакансий через публичный API RemoteOK."""

from typing import Any, List, Optional

from models import Vacancy
from parsers.base_parser import BaseParser


class RemoteOKParser(BaseParser):
    """Загружает удалённые вакансии с https://remoteok.com/api."""

    source_key = "remoteok"
    source_name = "RemoteOK"
    BASE_URL = "https://remoteok.com/api"

    def __init__(self, timeout: int = 12):
        super().__init__(timeout=timeout)
        self.session.headers.update({
            "User-Agent": "ParserITJobs/1.0 (https://github.com/parser-it-job)",
            "Accept": "application/json",
        })

    @staticmethod
    def _positive_int(value: Any) -> Optional[int]:
        if value is None or isinstance(value, bool):
            return None
        try:
            num = int(float(value))
            return num if num > 0 else None
        except (ValueError, TypeError):
            return None

    def parse_api_response(
        self,
        data: Any,
        query: str = "",
        limit: int = 20,
    ) -> List[Vacancy]:
        if not isinstance(data, list):
            return []

        q = self.clean_text(query).lower()
        vacancies: List[Vacancy] = []

        for idx, item in enumerate(data, start=1):
            if not isinstance(item, dict):
                continue
            # Первый элемент ответа RemoteOK содержит служебное уведомление без вакансии
            if "legal" in item and not item.get("position"):
                continue

            try:
                title = self.clean_text(item.get("position"))
                if not title:
                    continue

                raw_id = item.get("id") or item.get("slug") or str(idx)
                vac_id = f"rok_{raw_id}"
                company = self.clean_text(item.get("company")) or "Компания не указана"

                salary_min = self._positive_int(item.get("salary_min"))
                salary_max = self._positive_int(item.get("salary_max"))
                salary_text = (
                    f"${salary_min} - ${salary_max}"
                    if salary_min and salary_max
                    else (f"от ${salary_min}" if salary_min else "Зарплата не указана")
                )

                raw_tags = item.get("tags") if isinstance(item.get("tags"), list) else []
                skills = [self.clean_text(t) for t in raw_tags if self.clean_text(t)][:8]

                raw_location = self.clean_text(item.get("location"))
                if raw_location:
                    location = (
                        raw_location
                        if "remote" in raw_location.lower()
                        else f"{raw_location} • Remote"
                    )
                else:
                    location = "Worldwide • Remote"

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
        data = self.fetch_json(self.BASE_URL)
        if not data:
            return []
        return self.parse_api_response(data, query=query, limit=limit)
