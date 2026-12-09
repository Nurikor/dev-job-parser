"""Парсер локальных HTML-снимков для офлайн-демонстрации без интернета."""

from pathlib import Path

from bs4 import BeautifulSoup

from models import Vacancy
from parsers.base_parser import BaseParser


DEFAULT_SAMPLE_HTML = Path(__file__).resolve().parent.parent / "data" / "sample_page.html"


class LocalHTMLParser(BaseParser):
    """
    Читает и разбирает вакансии из локального HTML-файла.

    Позволяет гарантированно продемонстрировать работу парсера на защите,
    даже если в аудитории нет интернета или сайт временно недоступен.
    """

    source_key = "local"
    source_name = "Local HTML"

    def __init__(self, file_path: str | Path | None = None):
        super().__init__()
        self.file_path = Path(file_path) if file_path else DEFAULT_SAMPLE_HTML

    def parse_html(self, html_content: str | None, query: str = "") -> list[Vacancy]:
        """Разбирает локальный HTML-код в список объектов Vacancy."""
        if not html_content or not isinstance(html_content, str):
            return []

        soup = BeautifulSoup(html_content, "html.parser")
        cards = soup.select(".vacancy-card, article[class*='vacancy-card'], .vacancy-item")
        if not cards:
            cards = soup.find_all("article")

        vacancies: list[Vacancy] = []
        for idx, card in enumerate(cards, start=1):
            try:
                title_elem = card.select_one(
                    ".vacancy-card__title a, .vacancy-card__title, .vacancy-title"
                )
                title = self.clean_text(title_elem.get_text()) if title_elem else ""
                if not title:
                    continue

                link_tag = title_elem if (title_elem and title_elem.name == "a") else (
                    title_elem.find("a") if title_elem else None
                )
                link = str(link_tag.get("href", "")).strip() if link_tag else ""
                vac_id = f"local_{card.get('data-id') or card.get('id') or idx}"

                company_elem = card.select_one(
                    ".vacancy-card__company-title, .vacancy-card__company > a, .company-name"
                )
                company = self.clean_text(company_elem.get_text()) if company_elem else "Компания не указана"

                salary_elem = card.select_one(".basic-salary, .vacancy-card__salary, .salary-badge")
                salary_raw = self.clean_text(salary_elem.get_text()) if salary_elem else "Зарплата не указана"
                salary_from, salary_to, currency = self.parse_salary(salary_raw)
                salary_period = self.detect_salary_period(
                    salary_raw,
                    currency=currency,
                    salary_from=salary_from,
                    salary_to=salary_to,
                    default_period="monthly",
                )

                # Читаем навыки только из блока навыков (без захвата компании)
                skill_elems = card.select(".vacancy-card__skills a, .skill-chip, span[class*='skill']")
                skills: list[str] = []
                for elem in skill_elems:
                    text = self.clean_text(elem.get_text())
                    if text:
                        skills.append(text)

                meta_elem = card.select_one(".vacancy-card__meta, .location")
                date_elem = card.select_one("time, .vacancy-card__date")
                date_str = self.clean_text(date_elem.get_text()) if date_elem else ""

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
                    salary_period=salary_period,
                )

                if self.matches_query(vac, query):
                    vacancies.append(vac)
            except Exception as err:
                print(f"[!] {self.source_name}: пропущена карточка #{idx} ({err})")

        return vacancies

    def parse(self, query: str = "", pages: int = 1) -> list[Vacancy]:
        """Читает локальный HTML-файл и возвращает найденные вакансии."""
        self.last_error = None
        if not self.file_path.exists():
            self.last_error = f"{self.source_name}: файл не найден ({self.file_path})"
            print(f"[!] {self.last_error}")
            return []

        try:
            html = self.file_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            try:
                html = self.file_path.read_text(encoding="cp1251")
            except OSError as err:
                self.last_error = f"{self.source_name}: ошибка чтения файла ({err})"
                print(f"[!] {self.last_error}")
                return []
        except OSError as err:
            self.last_error = f"{self.source_name}: ошибка чтения файла ({err})"
            print(f"[!] {self.last_error}")
            return []

        return self.parse_html(html, query=query)
