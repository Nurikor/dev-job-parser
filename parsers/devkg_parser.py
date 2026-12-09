"""Парсер IT-вакансий Кыргызстана с площадки DevKG (dev.kg / devkg.com)."""

from typing import Any

from models import Vacancy
from parsers.base_parser import BaseParser, DEFAULT_TIMEOUT


class DevKGParser(BaseParser):
    """Загружает активные вакансии через публичный API https://devkg.com/api/jobs."""

    source_key = "devkg"
    source_name = "DevKG"
    BASE_URL = "https://devkg.com/api/jobs"
    SITE_DOMAIN = "https://devkg.com"

    def __init__(self, timeout: int = DEFAULT_TIMEOUT):
        super().__init__(timeout=timeout)
        self.session.headers.update({"Accept": "application/json"})

    def parse_api_response(self, data: Any, query: str = "") -> list[Vacancy]:
        """Преобразует JSON-ответ DevKG в список объектов Vacancy."""
        if not isinstance(data, dict):
            return []

        result = data.get("result")
        if not isinstance(result, dict):
            return []

        items = result.get("items")
        if not isinstance(items, list):
            return []

        vacancies: list[Vacancy] = []
        for idx, item in enumerate(items, start=1):
            if not isinstance(item, dict) or item.get("archived"):
                continue

            try:
                title = self.clean_text(item.get("position"))
                if not title:
                    continue

                raw_id = item.get("id") or item.get("slug") or idx
                vac_id = f"devkg_{raw_id}"

                company_obj = item.get("company") if isinstance(item.get("company"), dict) else {}
                company = self.clean_text(company_obj.get("name")) or "Компания не указана"

                s_from = self.to_positive_int(item.get("priceFrom"))
                s_to = self.to_positive_int(item.get("priceTo"))
                currency = (self.clean_text(item.get("currency")) or "KGS").upper()

                if s_from is None and s_to is None and item.get("salary"):
                    raw_salary = str(item.get("salary"))
                    s_from, s_to, currency = self.parse_salary(raw_salary, default_currency="KGS")
                    salary_text = self.clean_text(raw_salary) or "Зарплата не указана"
                else:
                    salary_text = self.format_salary_text(s_from, s_to, currency)

                salary_period = self.detect_salary_period(
                    salary_text,
                    currency=currency,
                    salary_from=s_from,
                    salary_to=s_to,
                    default_period="monthly",
                )

                city = self.clean_text(item.get("city")) or "Бишкек"
                work_type = str(item.get("type") or "").upper()
                if work_type == "REMOTE":
                    location = self.format_location(city, is_remote=True, remote_label="Удаленно")
                elif work_type == "HYBRID":
                    location = f"{city} • Гибрид"
                else:
                    location = city

                raw_tags = item.get("tags") if isinstance(item.get("tags"), list) else []
                reqs = item.get("requirements") if isinstance(item.get("requirements"), list) else []
                req_text = " ".join(str(r) for r in reqs if r)
                extracted = self.extract_skills_from_text(
                    title,
                    item.get("specialization"),
                    item.get("description"),
                    req_text,
                )
                skills = self.merge_skills(raw_tags, extracted, limit=8)

                path = str(item.get("path") or "").strip()
                if path.startswith("http"):
                    link = path
                elif path:
                    link = f"{self.SITE_DOMAIN}{path}"
                else:
                    link = ""

                date_str = self.format_iso_date(item.get("publishedAt") or item.get("firstPublishedAt"))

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

                extra_text = " ".join([
                    str(item.get("specialization") or ""),
                    str(item.get("description") or ""),
                    req_text,
                ])
                if not self.matches_query(vac, query, extra_text=extra_text):
                    continue

                vacancies.append(vac)
            except Exception as err:
                print(f"[!] {self.source_name}: пропущена запись #{idx} ({err})")

        return vacancies

    def parse(self, query: str = "", pages: int = 1) -> list[Vacancy]:
        """Загружает вакансии со страниц API DevKG и фильтрует по запросу."""
        self.last_error = None
        pages_count = max(1, min(int(pages), 10))
        # У DevKG нет поиска на стороне API, поэтому при запросе проверяем до 3 страниц
        scan_limit = max(pages_count, 3) if self.clean_text(query) else pages_count

        all_vacancies: list[Vacancy] = []
        for page in range(1, scan_limit + 1):
            data = self.fetch_json(self.BASE_URL, params={"page": page})
            if not data:
                break

            all_vacancies.extend(self.parse_api_response(data, query=query))
            meta = (data.get("result") or {}).get("meta") or {}
            total_pages = meta.get("pages")
            if isinstance(total_pages, int) and page >= total_pages:
                break

        return all_vacancies
