"""Парсер вакансий с Хабр Карьера (career.habr.com)."""

import os
import re
from typing import List, Optional

from bs4 import BeautifulSoup

from models import Vacancy
from parsers.base_parser import BaseParser


class HabrParser(BaseParser):
    """Извлекает вакансии с career.habr.com или локальной HTML-страницы."""

    source_key = "habr"
    source_name = "Habr Career"
    BASE_URL = "https://career.habr.com/vacancies"
    SITE_DOMAIN = "https://career.habr.com"

    def __init__(self, sample_html_path: Optional[str] = None, timeout: int = 12):
        super().__init__(timeout=timeout)
        if sample_html_path is None:
            current_dir = os.path.dirname(os.path.abspath(__file__))
            self.sample_html_path = os.path.join(current_dir, "..", "data", "sample_page.html")
        else:
            self.sample_html_path = sample_html_path

    def parse_html_content(
        self,
        html_content: Optional[str],
        query: str = "",
        filter_by_query: bool = False,
    ) -> List[Vacancy]:
        if not html_content or not isinstance(html_content, str):
            return []

        try:
            soup = BeautifulSoup(html_content, "html.parser")
        except Exception as err:
            self.last_error = f"{self.source_name}: ошибка разбора HTML ({err})"
            print(f"[!] {self.last_error}")
            return []

        cards = soup.select(".vacancy-card, article[class*='vacancy-card']")
        if not cards:
            cards = soup.find_all("article")

        vacancies: List[Vacancy] = []
        for idx, card in enumerate(cards, start=1):
            try:
                title_elem = card.select_one(".vacancy-card__title a, a[class*='title'], .vacancy-card__title")
                title = self.clean_text(title_elem.get_text()) if title_elem else ""
                if not title:
                    continue

                raw_link = title_elem.get("href", "") if title_elem and title_elem.name == "a" else ""
                if not raw_link and title_elem:
                    nested_a = title_elem.find("a")
                    raw_link = nested_a.get("href", "") if nested_a else ""
                link = raw_link if raw_link.startswith("http") else (f"{self.SITE_DOMAIN}{raw_link}" if raw_link else "")

                id_match = re.search(r"/vacancies/(\d+)", link)
                vac_id = card.get("data-id") or card.get("id") or (id_match.group(1) if id_match else str(idx))

                company_elem = None
                for company_sel in (
                    ".vacancy-card__company > a",
                    ".vacancy-card__company-title a",
                    ".vacancy-card__company-title",
                    ".vacancy-card__company",
                    "div[class*='company']",
                ):
                    company_elem = card.select_one(company_sel)
                    if company_elem:
                        break
                company = self.clean_text(company_elem.get_text()) if company_elem else "Компания не указана"

                # Читаем только явно указанную работодателем зарплату (.basic-salary),
                # игнорируя блок расчётной медианы .predicted-salary ("Похожие специалисты получают...")
                basic_salary_elem = card.select_one(".basic-salary")
                if basic_salary_elem:
                    salary_raw = self.clean_text(basic_salary_elem.get_text())
                    salary_from, salary_to, currency = self.parse_salary(salary_raw)
                else:
                    salary_raw = "Зарплата не указана"
                    salary_from, salary_to, currency = None, None, "RUB"

                skills_elems = card.select(".vacancy-card__skills a, .link-comp, span[class*='skill']")
                skills = [self.clean_text(s.get_text()) for s in skills_elems if self.clean_text(s.get_text())]

                date_elem = card.select_one("time, .vacancy-card__date")
                date_str = self.clean_text(date_elem.get_text()) if date_elem else ""

                chip_texts = [
                    self.clean_text(el.get_text())
                    for el in card.select(".vacancy-card__meta .chip-with-icon__text")
                    if self.clean_text(el.get_text())
                ]
                if chip_texts:
                    location = " • ".join(chip_texts)
                else:
                    meta_elem = card.select_one(".vacancy-card__meta, .location")
                    location = "Удаленно / Офис"
                    if meta_elem:
                        loc_text = meta_elem.get_text(separator=" ").strip()
                        if date_elem:
                            loc_text = loc_text.replace(date_elem.get_text(), "")
                        location = self.clean_text(loc_text) or location

                vac = Vacancy(
                    id_=vac_id,
                    title=title,
                    company=company,
                    salary_from=salary_from,
                    salary_to=salary_to,
                    currency=currency,
                    salary_text=salary_raw,
                    skills=skills,
                    location=location,
                    link=link,
                    source=self.source_name,
                    date=date_str,
                )

                if not filter_by_query or not query or vac.matches_keyword(query):
                    vacancies.append(vac)
            except Exception as err:
                print(f"[!] {self.source_name}: ошибка обработки карточки #{idx}: {err}")
                continue

        return vacancies

    def load_offline_sample(self, query: str = "") -> List[Vacancy]:
        if not os.path.exists(self.sample_html_path):
            self.last_error = f"{self.source_name}: файл образца не найден ({self.sample_html_path})"
            print(f"[!] {self.last_error}")
            return []

        try:
            with open(self.sample_html_path, "r", encoding="utf-8") as f:
                html = f.read()
            return self.parse_html_content(html, query=query, filter_by_query=True)
        except OSError as err:
            self.last_error = f"{self.source_name}: ошибка чтения файла ({err})"
            print(f"[!] {self.last_error}")
            return []

    def parse(self, query: str = "", pages: int = 1, force_offline: bool = False) -> List[Vacancy]:
        self.last_error = None
        if force_offline:
            return self.load_offline_sample(query=query)

        pages = max(1, min(int(pages), 10))
        all_vacancies: List[Vacancy] = []

        for page in range(1, pages + 1):
            params = {
                "q": query,
                "type": "all",
                "page": page,
            }
            html = self.fetch_html(self.BASE_URL, params=params)
            if not html:
                break

            parsed_page = self.parse_html_content(html, query=query, filter_by_query=False)
            if not parsed_page:
                break

            all_vacancies.extend(parsed_page)

        return all_vacancies
