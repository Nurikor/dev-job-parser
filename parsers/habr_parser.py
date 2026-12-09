"""Парсер вакансий с площадки Хабр Карьера (career.habr.com)."""

import re

from bs4 import BeautifulSoup

from models import Vacancy
from parsers.base_parser import BaseParser, DEFAULT_TIMEOUT


class HabrParser(BaseParser):
    """
    Парсер HTML-выдачи career.habr.com.

    Принцип ООП — НАСЛЕДОВАНИЕ и ПОЛИМОРФИЗМ:
    наследует общие сетевые и текстовые методы из BaseParser
    и переопределяет единый метод parse().
    """

    source_key = "habr"
    source_name = "Habr Career"
    BASE_URL = "https://career.habr.com/vacancies"
    SITE_DOMAIN = "https://career.habr.com"

    def __init__(self, timeout: int = DEFAULT_TIMEOUT):
        super().__init__(timeout=timeout)

    def _extract_company(self, card: BeautifulSoup) -> str:
        """Находит название компании в карточке вакансии."""
        selectors = (
            ".vacancy-card__company > a",
            ".vacancy-card__company-title a",
            ".vacancy-card__company-title",
            ".vacancy-card__company",
        )
        for selector in selectors:
            elem = card.select_one(selector)
            if elem:
                name = self.clean_text(elem.get_text())
                if name:
                    return name
        return "Компания не указана"

    def _extract_location(self, card: BeautifulSoup, date_elem: BeautifulSoup | None) -> str:
        """Извлекает город, уровень и формат работы из мета-блока карточки."""
        chips = card.select(".vacancy-card__meta .chip-with-icon__text")
        chip_texts: list[str] = []
        for elem in chips:
            text = self.clean_text(elem.get_text())
            if text:
                chip_texts.append(text)

        if chip_texts:
            return " • ".join(chip_texts)

        meta_elem = card.select_one(".vacancy-card__meta, .location")
        if not meta_elem:
            return "Удаленно / Офис"

        loc_text = meta_elem.get_text(separator=" ").strip()
        if date_elem:
            loc_text = loc_text.replace(date_elem.get_text(), "")
        return self.clean_text(loc_text) or "Удаленно / Офис"

    def parse_html(self, html_content: str | None) -> list[Vacancy]:
        """Разбирает HTML-страницу выдачи Habr Career в список объектов Vacancy."""
        if not html_content or not isinstance(html_content, str):
            return []

        soup = BeautifulSoup(html_content, "html.parser")
        cards = soup.select(".vacancy-card, article[class*='vacancy-card']")
        if not cards:
            cards = soup.find_all("article")
        if not cards:
            self.last_error = (
                f"{self.source_name}: карточки вакансий не найдены "
                "(возможно, изменилась HTML-структура страницы)"
            )
            return []

        vacancies: list[Vacancy] = []
        for idx, card in enumerate(cards, start=1):
            try:
                title_elem = card.select_one(".vacancy-card__title a, .vacancy-card__title")
                title = self.clean_text(title_elem.get_text()) if title_elem else ""
                if not title:
                    continue

                link_tag = title_elem if (title_elem and title_elem.name == "a") else (
                    title_elem.find("a") if title_elem else None
                )
                raw_link = str(link_tag.get("href", "")) if link_tag else ""
                if raw_link.startswith("http"):
                    link = raw_link
                elif raw_link:
                    link = f"{self.SITE_DOMAIN}{raw_link}"
                else:
                    link = ""

                id_match = re.search(r"/vacancies/(\d+)", link)
                vac_id = str(card.get("data-id") or card.get("id") or (id_match.group(1) if id_match else idx))
                company = self._extract_company(card)

                # Берём только реальную зарплату (.basic-salary), игнорируя прогноз (.predicted-salary)
                salary_elem = card.select_one(".basic-salary")
                if salary_elem:
                    salary_raw = self.clean_text(salary_elem.get_text())
                    salary_from, salary_to, currency = self.parse_salary(salary_raw)
                    salary_period = self.detect_salary_period(
                        salary_raw,
                        currency=currency,
                        salary_from=salary_from,
                        salary_to=salary_to,
                        default_period="monthly",
                    )
                else:
                    salary_raw = "Зарплата не указана"
                    salary_from, salary_to, currency = None, None, "RUB"
                    salary_period = "monthly"

                # Ищем навыки строго внутри блока .vacancy-card__skills (не захватывая компанию и рейтинг)
                skill_elems = card.select(".vacancy-card__skills a, .vacancy-card__skills span, span[class*='skill']")
                skills: list[str] = []
                for elem in skill_elems:
                    skill_text = self.clean_text(elem.get_text())
                    if skill_text:
                        skills.append(skill_text)

                date_elem = card.select_one("time, .vacancy-card__date")
                date_str = self.clean_text(date_elem.get_text()) if date_elem else ""
                location = self._extract_location(card, date_elem)

                vacancies.append(
                    Vacancy(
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
                )
            except Exception as err:
                print(f"[!] {self.source_name}: пропущена карточка #{idx} ({err})")

        return vacancies

    def parse(self, query: str = "", pages: int = 1) -> list[Vacancy]:
        """Загружает и парсит заданное число страниц выдачи Habr Career."""
        self.last_error = None
        pages_count = max(1, min(int(pages), 10))
        all_vacancies: list[Vacancy] = []

        for page in range(1, pages_count + 1):
            params = {
                "q": self.clean_text(query),
                "type": "all",
                "page": page,
            }
            html = self.fetch_html(self.BASE_URL, params=params)
            if not html:
                break

            page_items = self.parse_html(html)
            if not page_items:
                break
            all_vacancies.extend(page_items)

        return all_vacancies
