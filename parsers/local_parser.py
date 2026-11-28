"""Парсер локальных HTML-снимков для офлайн-демонстрации."""

import os
from typing import List, Optional

from bs4 import BeautifulSoup

from models import Vacancy
from parsers.base_parser import BaseParser


class LocalHTMLParser(BaseParser):
    """Читает вакансии из локального HTML-файла без доступа к сети."""

    source_key = "local"
    source_name = "Local HTML"

    def __init__(self, file_path: Optional[str] = None, timeout: int = 5):
        super().__init__(timeout=timeout)
        if file_path is None:
            current_dir = os.path.dirname(os.path.abspath(__file__))
            self.file_path = os.path.normpath(os.path.join(current_dir, "..", "data", "sample_page.html"))
        else:
            self.file_path = file_path

    def parse_html_content(self, html_content: Optional[str], query: str = "") -> List[Vacancy]:
        if not html_content or not isinstance(html_content, str):
            return []

        try:
            soup = BeautifulSoup(html_content, "html.parser")
        except Exception as err:
            self.last_error = f"{self.source_name}: ошибка разбора HTML ({err})"
            print(f"[!] {self.last_error}")
            return []

        cards = soup.select(".vacancy-card, article[class*='vacancy-card'], .vacancy-item")
        if not cards:
            cards = soup.find_all("article")

        vacancies: List[Vacancy] = []
        for idx, card in enumerate(cards, start=1):
            try:
                title_elem = card.select_one(
                    ".vacancy-card__title a, .vacancy-card__title, .vacancy-title, a[class*='title']"
                )
                title = self.clean_text(title_elem.get_text()) if title_elem else ""
                if not title:
                    continue

                raw_link = title_elem.get("href", "") if title_elem and title_elem.name == "a" else ""
                if not raw_link and title_elem:
                    nested_a = title_elem.find("a")
                    raw_link = nested_a.get("href", "") if nested_a else ""
                link = raw_link.strip() if raw_link else ""

                vac_id = f"local_{card.get('data-id') or card.get('id') or idx}"

                company_elem = card.select_one(
                    ".vacancy-card__company-title, .company-name, div[class*='company']"
                )
                company = self.clean_text(company_elem.get_text()) if company_elem else "Компания не указана"

                salary_elem = card.select_one(
                    ".vacancy-card__salary, .basic-salary, .salary-badge, div[class*='salary']"
                )
                salary_raw = self.clean_text(salary_elem.get_text()) if salary_elem else "Зарплата не указана"
                salary_from, salary_to, currency = self.parse_salary(salary_raw)

                skills_elems = card.select(".vacancy-card__skills a, .link-comp, .skill-chip, span[class*='skill']")
                skills = [self.clean_text(s.get_text()) for s in skills_elems if self.clean_text(s.get_text())]

                meta_elem = card.select_one(".vacancy-card__meta, .location")
                date_elem = card.select_one("time, .vacancy-card__date")

                location = "Удаленно / Офис"
                if meta_elem:
                    loc_text = meta_elem.get_text(separator=" ").strip()
                    if date_elem:
                        loc_text = loc_text.replace(date_elem.get_text(), "")
                    location = self.clean_text(loc_text) or location

                date_str = self.clean_text(date_elem.get_text()) if date_elem else ""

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

                if not query or vac.matches_keyword(query):
                    vacancies.append(vac)
            except Exception as err:
                print(f"[!] {self.source_name}: ошибка обработки карточки #{idx}: {err}")
                continue

        return vacancies

    def parse(self, query: str = "", pages: int = 1, file_path: Optional[str] = None) -> List[Vacancy]:
        self.last_error = None
        target_path = file_path or self.file_path
        if not target_path or not os.path.exists(target_path):
            self.last_error = f"{self.source_name}: файл не найден ({target_path})"
            print(f"[!] {self.last_error}")
            return []

        try:
            with open(target_path, "r", encoding="utf-8") as f:
                html = f.read()
        except UnicodeDecodeError:
            try:
                with open(target_path, "r", encoding="cp1251") as f:
                    html = f.read()
            except OSError as err:
                self.last_error = f"{self.source_name}: ошибка чтения файла ({err})"
                print(f"[!] {self.last_error}")
                return []
        except OSError as err:
            self.last_error = f"{self.source_name}: ошибка чтения файла ({err})"
            print(f"[!] {self.last_error}")
            return []

        return self.parse_html_content(html, query=query)
