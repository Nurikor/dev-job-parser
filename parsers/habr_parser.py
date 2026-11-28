"""
Модуль парсера сайта «Хабр Карьера».
Содержит класс HabrParser, наследуемый от BaseParser.
Использует BeautifulSoup (html.parser) для извлечения вакансий.
"""

import os
import re
from typing import List, Optional
from bs4 import BeautifulSoup

from models import Vacancy
from parsers.base_parser import BaseParser


class HabrParser(BaseParser):
    """
    Парсер вакансий для программистов с площадки Хабр Карьера (career.habr.com).

    Принципы ООП:
    - Наследование: наследует методы fetch_html, parse_salary и clean_text от BaseParser.
    - Полиморфизм: реализует конкретный алгоритм парсинга для метода parse().
    """

    BASE_URL = "https://career.habr.com/vacancies"
    SITE_DOMAIN = "https://career.habr.com"

    def __init__(self, sample_html_path: Optional[str] = None, timeout: int = 8):
        super().__init__(timeout=timeout)
        if sample_html_path is None:
            # Путь к локальному HTML-образцу для гарантированной работы офлайн
            current_dir = os.path.dirname(os.path.abspath(__file__))
            self.sample_html_path = os.path.join(current_dir, "..", "data", "sample_page.html")
        else:
            self.sample_html_path = sample_html_path

    def parse_html_content(self, html_content: str, query: str = "") -> List[Vacancy]:
        """
        Разбирает переданный HTML-код с помощью BeautifulSoup ('html.parser').
        Извлекает карточки вакансий и формирует список объектов Vacancy.
        """
        vacancies: List[Vacancy] = []
        soup = BeautifulSoup(html_content, "html.parser")

        # Ищем карточки вакансий по классу или тегу
        cards = soup.select(".vacancy-card, article[class*='vacancy-card']")
        if not cards:
            # Резервный поиск, если разметка слегка изменена
            cards = soup.find_all("article")

        for idx, card in enumerate(cards, start=1):
            try:
                # 1. Идентификатор вакансии
                vac_id = card.get("data-id") or card.get("id") or str(idx)

                # 2. Название и ссылка
                title_elem = card.select_one(".vacancy-card__title a, a[class*='title']")
                if title_elem:
                    title = self.clean_text(title_elem.get_text())
                    raw_link = title_elem.get("href", "")
                    link = raw_link if raw_link.startswith("http") else f"{self.SITE_DOMAIN}{raw_link}"
                else:
                    title = "Разработчик"
                    link = self.SITE_DOMAIN

                # 3. Компания
                company_elem = card.select_one(".vacancy-card__company-title, div[class*='company']")
                company = self.clean_text(company_elem.get_text()) if company_elem else "Не указана"

                # 4. Зарплатный блок
                salary_elem = card.select_one(".vacancy-card__salary, .basic-salary, div[class*='salary']")
                salary_raw = self.clean_text(salary_elem.get_text()) if salary_elem else "Зарплата не указана"
                salary_from, salary_to, currency = self.parse_salary(salary_raw)

                # 5. Ключевые навыки и теги
                skills_elems = card.select(".vacancy-card__skills a, .link-comp, span[class*='skill']")
                skills = [self.clean_text(s.get_text()) for s in skills_elems if self.clean_text(s.get_text())]

                # 6. Локация и дата
                meta_elem = card.select_one(".vacancy-card__meta, .location")
                date_elem = card.select_one("time, .vacancy-card__date")

                location = "Удаленно / Офис"
                if meta_elem:
                    # Убираем дату из мета-строки, если она там вложена
                    loc_text = meta_elem.get_text(separator=" ").strip()
                    if date_elem:
                        loc_text = loc_text.replace(date_elem.get_text(), "")
                    location = self.clean_text(loc_text) or location

                date_str = self.clean_text(date_elem.get_text()) if date_elem else "Свежая"

                # Создаем объект вакансии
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
                    source="Хабр Карьера",
                    date=date_str
                )

                # Если задан поисковый запрос при разборе локального файла, проверяем совпадение
                if not query or vac.matches_keyword(query):
                    vacancies.append(vac)

            except Exception as e:
                # Защита от сбоя парсинга отдельной поврежденной карточки
                print(f"[!] Ошибка обработки карточки #{idx}: {e}")
                continue

        return vacancies

    def load_offline_sample(self, query: str = "") -> List[Vacancy]:
        """
        Загружает вакансии из локального HTML-файла-образца.
        Обеспечивает 100% надёжность демонстрации проекта при отсутствии интернета.
        """
        if not os.path.exists(self.sample_html_path):
            print(f"[!] Файл образца не найден: {self.sample_html_path}")
            return []

        try:
            with open(self.sample_html_path, "r", encoding="utf-8") as f:
                html = f.read()
            vacancies = self.parse_html_content(html, query=query)
            return vacancies
        except Exception as e:
            print(f"[!] Ошибка чтения локального HTML: {e}")
            return []

    def parse(self, query: str = "", pages: int = 1, force_offline: bool = False) -> List[Vacancy]:
        """
        Главный метод парсинга.
        Если force_offline=False, пытается запросить реальные данные с career.habr.com.
        В случае отсутствия сети или ошибок, автоматически переключается на офлайн-образец.
        """
        if force_offline:
            print("[i] Режим работы: Офлайн-образец (демонстрационный каталог).")
            return self.load_offline_sample(query=query)

        all_vacancies: List[Vacancy] = []
        network_failed = False

        for page in range(1, pages + 1):
            print(f"[*] Запрос данных с Хабр Карьера (страница {page}/{pages}, запрос: '{query or 'все'}')...")
            params = {
                "q": query,
                "type": "all",
                "page": page
            }
            html = self.fetch_html(self.BASE_URL, params=params)

            if not html:
                network_failed = True
                break

            parsed_page = self.parse_html_content(html, query=query)
            if not parsed_page:
                print(f"[i] На странице {page} вакансий не обнаружено.")
                break

            all_vacancies.extend(parsed_page)

        # Если сеть недоступна или запрос не удался (например, в учебной аудитории без интернета)
        if network_failed:
            print("\n[!] Не удалось загрузить данные из сети (отсутствует интернет или ограничен доступ).")
            print("[i] Активирован автоматический резервный режим: загрузка локального образца вакансий...")
            return self.load_offline_sample(query=query)

        return all_vacancies
