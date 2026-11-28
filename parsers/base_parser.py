"""
Базовый модуль для веб-парсеров.
Определяет абстрактный базовый класс BaseParser, инкапсулирующий работу с HTTP,
очистку текста и разбор зарплат с помощью регулярных выражений (re).
"""

import re
from abc import ABC, abstractmethod
from typing import List, Optional, Tuple
import requests

from models import Vacancy


class BaseParser(ABC):
    """
    Абстрактный базовый класс для парсеров вакансий.

    Принципы ООП:
    - Абстракция: задаёт обязательный интерфейс parse() для всех источников.
    - Наследование: потомки получают готовый функционал разбора зарплат и сетевых запросов.
    """

    def __init__(self, timeout: int = 10):
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
        })

    @staticmethod
    def clean_text(raw_text: Optional[str]) -> str:
        """
        Очищает текст от лишних пробельных символов,
        неразрывных пробелов (\u00a0, \u202f) и переводов строк.
        """
        if not raw_text:
            return ""
        # Заменяем типографские пробелы на обычные
        cleaned = raw_text.replace("\u00a0", " ").replace("\u202f", " ")
        # Удаляем повторяющиеся пробельные символы
        cleaned = re.sub(r"\s+", " ", cleaned)
        return cleaned.strip()

    @staticmethod
    def parse_salary(salary_str: Optional[str]) -> Tuple[Optional[int], Optional[int], Optional[str]]:
        """
        Анализирует строку с зарплатой с помощью регулярных выражений (re).
        Возвращает кортеж: (salary_from, salary_to, currency).

        Примеры поддерживаемых форматов:
        - "от 150 000 до 250 000 руб." -> (150000, 250000, "RUB")
        - "до 300 000 ₽"               -> (None, 300000, "RUB")
        - "от 100 000 ₽"               -> (100000, None, "RUB")
        - "120 000 - 180 000 руб."     -> (120000, 180000, "RUB")
        - "$2000 - $3500"              -> (2000, 3500, "USD")
        - "от 70 000 сом"              -> (70000, None, "KGS")
        - "Зарплата не указана"        -> (None, None, "RUB")
        """
        if not salary_str:
            return None, None, "RUB"

        text = BaseParser.clean_text(salary_str).lower()

        # 1. Определение валюты
        currency = "RUB"
        if re.search(r"(\$|usd|долл)", text):
            currency = "USD"
        elif re.search(r"(€|eur|евро)", text):
            currency = "EUR"
        elif re.search(r"(сом|kgs)", text):
            currency = "KGS"
        elif re.search(r"(₸|kzt|тенг)", text):
            currency = "KZT"
        elif re.search(r"(руб|₽|rur|rub)", text):
            currency = "RUB"

        # Удаляем пробелы между цифрами для упрощения поиска чисел: "150 000" -> "150000"
        normalized = re.sub(r"(\d)\s+(\d)", r"\1\2", text)
        # Очищаем спецсимволы валют для точного извлечения чисел
        cleaned_numbers = re.sub(r"[\$€₽₸]", "", normalized)

        salary_from: Optional[int] = None
        salary_to: Optional[int] = None

        # Шаблон 1: диапазон "от X до Y" или "from X to Y"
        range_match = re.search(r"(?:от|from)\s*(\d+)\s*(?:до|to|-|—)\s*(\d+)", cleaned_numbers)
        if range_match:
            salary_from = int(range_match.group(1))
            salary_to = int(range_match.group(2))
            return salary_from, salary_to, currency

        # Шаблон 2: диапазон через дефис "X - Y"
        dash_match = re.search(r"(\d+)\s*[-—–]\s*(\d+)", cleaned_numbers)
        if dash_match:
            salary_from = int(dash_match.group(1))
            salary_to = int(dash_match.group(2))
            return salary_from, salary_to, currency

        # Шаблон 3: только нижняя граница "от X"
        from_match = re.search(r"(?:от|from)\s*(\d+)", cleaned_numbers)
        if from_match:
            salary_from = int(from_match.group(1))
            return salary_from, None, currency

        # Шаблон 4: только верхняя граница "до Y"
        to_match = re.search(r"(?:до|to)\s*(\d+)", cleaned_numbers)
        if to_match:
            salary_to = int(to_match.group(1))
            return None, salary_to, currency

        # Шаблон 5: одиночное число, если предыдущие не сработали
        digits_match = re.search(r"(\d{4,})", cleaned_numbers)
        if digits_match:
            salary_from = int(digits_match.group(1))
            return salary_from, None, currency

        return None, None, currency

    def fetch_html(self, url: str, params: Optional[dict] = None) -> Optional[str]:
        """
        Выполняет безопасный HTTP GET-запрос с обработкой сетевых исключений.
        Возвращает HTML-код страницы или None в случае ошибки.
        """
        try:
            response = self.session.get(url, params=params, timeout=self.timeout)
            if response.status_code == 200:
                return response.text
            print(f"[!] Ошибка сервера: HTTP {response.status_code} при запросе {url}")
            return None
        except requests.exceptions.Timeout:
            print(f"[!] Превышено время ожидания ответа сервера ({self.timeout} сек): {url}")
            return None
        except requests.exceptions.ConnectionError:
            print(f"[!] Ошибка сетевого подключения: невозможно соединиться с {url}")
            return None
        except requests.exceptions.RequestException as err:
            print(f"[!] Сетевая ошибка при запросе: {err}")
            return None

    @abstractmethod
    def parse(self, query: str = "", pages: int = 1) -> List[Vacancy]:
        """
        Абстрактный метод парсинга вакансий.
        Должен быть переопределен в классах-наследниках.
        """
        pass
