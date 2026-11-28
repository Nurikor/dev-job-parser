"""Парсер IT-вакансий Кыргызстана с площадки DevKG (dev.kg / devkg.com)."""

from typing import Any, List, Optional

from models import CURRENCY_SYMBOLS, Vacancy
from parsers.base_parser import BaseParser


class DevKGParser(BaseParser):
    """Загружает активные вакансии через API https://devkg.com/api/jobs."""

    source_key = "devkg"
    source_name = "DevKG"
    BASE_URL = "https://devkg.com/api/jobs"
    SITE_DOMAIN = "https://devkg.com"

    def __init__(self, timeout: int = 12):
        super().__init__(timeout=timeout)
        self.session.headers.update({"Accept": "application/json"})

    @staticmethod
    def _positive_int(value: Any) -> Optional[int]:
        if value is None or isinstance(value, bool):
            return None
        try:
            num = int(float(value))
            return num if num > 0 else None
        except (ValueError, TypeError):
            return None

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

    def parse_api_response(self, data: Any, query: str = "") -> List[Vacancy]:
        if not isinstance(data, dict):
            return []
        result = data.get("result")
        if not isinstance(result, dict):
            return []
        items = result.get("items")
        if not isinstance(items, list):
            return []

        q = self.clean_text(query).lower()
        vacancies: List[Vacancy] = []

        for idx, item in enumerate(items, start=1):
            if not isinstance(item, dict) or item.get("archived"):
                continue
            try:
                title = self.clean_text(item.get("position"))
                if not title:
                    continue

                raw_id = item.get("id") or item.get("slug") or str(idx)
                vac_id = f"devkg_{raw_id}"

                company_obj = item.get("company") if isinstance(item.get("company"), dict) else {}
                company = self.clean_text(company_obj.get("name")) or "Компания не указана"

                s_from = self._positive_int(item.get("priceFrom"))
                s_to = self._positive_int(item.get("priceTo"))
                currency = (self.clean_text(item.get("currency")) or "KGS").upper()

                if s_from is None and s_to is None and item.get("salary"):
                    s_from, s_to, currency = self.parse_salary(str(item.get("salary")))
                    salary_text = self.clean_text(str(item.get("salary"))) or "Зарплата не указана"
                else:
                    salary_text = self._format_salary_text(s_from, s_to, currency)

                city = self.clean_text(item.get("city")) or "Бишкек"
                work_type = str(item.get("type") or "").upper()
                if work_type == "REMOTE":
                    location = f"{city} • Удаленно" if "удален" not in city.lower() else city
                elif work_type == "HYBRID":
                    location = f"{city} • Гибрид"
                else:
                    location = city

                raw_tags = item.get("tags") if isinstance(item.get("tags"), list) else []
                short_tags = [self.clean_text(t) for t in raw_tags if self.clean_text(t)]
                reqs = item.get("requirements") if isinstance(item.get("requirements"), list) else []
                req_text = " ".join(str(r) for r in reqs if r)
                extracted = self.extract_skills_from_text(
                    title,
                    item.get("specialization"),
                    item.get("description"),
                    req_text,
                )
                skills = list(dict.fromkeys(short_tags + extracted))[:8]

                path = str(item.get("path") or "").strip()
                link = (
                    path
                    if path.startswith("http")
                    else (f"{self.SITE_DOMAIN}{path}" if path else "")
                )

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
                )

                searchable = " ".join([
                    title,
                    company,
                    self.clean_text(item.get("specialization")),
                    self.clean_text(item.get("description")),
                    req_text,
                ]).lower()
                if q and not (vac.matches_keyword(q) or q in searchable):
                    continue

                vacancies.append(vac)
            except Exception as err:
                print(f"[!] {self.source_name}: ошибка обработки записи #{idx}: {err}")
                continue

        return vacancies

    def parse(self, query: str = "", pages: int = 1) -> List[Vacancy]:
        self.last_error = None
        pages = max(1, min(int(pages), 10))
        # DevKG API не фильтрует на сервере: при поиске просматриваем до 5 страниц каталога
        scan_limit = max(pages, 5) if self.clean_text(query) else pages

        all_vacancies: List[Vacancy] = []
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
