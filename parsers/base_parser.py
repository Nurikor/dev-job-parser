"""Абстрактный базовый класс для всех парсеров вакансий."""

import re
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any

import requests

from models import CURRENCY_SYMBOLS, Vacancy, clean_text


# Таймаут на один HTTP-запрос (в секундах), чтобы последовательный обход не зависал
DEFAULT_TIMEOUT = 7

# Словарь популярных технологий для автоматического извлечения навыков из текста
KNOWN_TECH_KEYWORDS = [
    ("Python", r"\bpython\b"),
    ("Django", r"\bdjango\b"),
    ("FastAPI", r"\bfastapi\b"),
    ("Flask", r"\bflask\b"),
    ("Asyncio", r"\basyncio\b"),
    ("SQL", r"\bsql\b"),
    ("PostgreSQL", r"\bpostgre(?:sql)?\b"),
    ("MySQL", r"\bmysql\b"),
    ("Redis", r"\bredis\b"),
    ("Docker", r"\bdocker\b"),
    ("Kubernetes", r"\b(?:kubernetes|k8s)\b"),
    ("Linux", r"\blinux\b"),
    ("Git", r"\bgit\b"),
    ("CI/CD", r"\bci/cd\b"),
    ("Ansible", r"\bansible\b"),
    ("Terraform", r"\bterraform\b"),
    ("Kafka", r"\bkafka\b"),
    ("RabbitMQ", r"\brabbitmq\b"),
    ("JavaScript", r"\b(?:javascript|js)\b"),
    ("TypeScript", r"\b(?:typescript|ts)\b"),
    ("React", r"\breact\b"),
    ("Vue.js", r"\bvue(?:\.js)?\b"),
    ("Node.js", r"\bnode(?:\.js)?\b"),
    ("Golang", r"\b(?:golang|go)\b"),
    ("Java", r"\bjava\b"),
    ("Spring", r"\bspring\b"),
    ("C#", r"(?:c#|csharp)"),
    (".NET", r"\.net\b"),
    ("C++", r"c\+\+"),
    ("PHP", r"\bphp\b"),
    ("Pytest", r"\bpytest\b"),
    ("Selenium", r"\bselenium\b"),
    ("PyTorch", r"\bpytorch\b"),
    ("Pandas", r"\bpandas\b"),
    ("Machine Learning", r"\b(?:machine learning|ml)\b"),
    ("REST API", r"\brest(?:\s+api)?\b"),
    ("GraphQL", r"\bgraphql\b"),
    ("gRPC", r"\bgrpc\b"),
]


class BaseParser(ABC):
    """
    Базовый класс для всех парсеров вакансий.

    Принципы ООП:
    - АБСТРАКЦИЯ: наследуется от ABC и задаёт обязательный метод parse(),
      поэтому создать экземпляр BaseParser напрямую нельзя.
    - НАСЛЕДОВАНИЕ: все 7 парсеров наследуют от него HTTP-запросы,
      разбор зарплат, очистку текста, извлечение навыков и форматирование дат.
    """

    source_key: str = "base"
    source_name: str = "Base"

    def __init__(self, timeout: int = DEFAULT_TIMEOUT):
        self.timeout = timeout
        self.last_error: str | None = None
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        })

    @staticmethod
    def clean_text(raw_text: Any) -> str:
        """Очищает текст от лишних и неразрывных пробелов."""
        return clean_text(raw_text)

    @classmethod
    def strip_html(cls, raw_html: Any) -> str:
        """Удаляет HTML-теги из строки и выравнивает пробелы."""
        if not raw_html:
            return ""
        text_without_tags = re.sub(r"<[^>]+>", " ", str(raw_html))
        return cls.clean_text(text_without_tags)

    @staticmethod
    def to_positive_int(value: Any) -> int | None:
        """Преобразует значение в положительное целое число (или возвращает None)."""
        if value is None or isinstance(value, bool):
            return None
        try:
            number = int(float(value))
            return number if number > 0 else None
        except (ValueError, TypeError):
            return None

    @staticmethod
    def format_salary_text(
        salary_from: int | None,
        salary_to: int | None,
        currency: str = "RUB",
    ) -> str:
        """Собирает текстовую строку зарплаты из числовых границ и валюты."""
        if salary_from is None and salary_to is None:
            return "Зарплата не указана"

        symbol = CURRENCY_SYMBOLS.get(currency.upper(), currency.upper())
        if salary_from is not None and salary_to is not None:
            return f"от {salary_from} до {salary_to} {symbol}"
        if salary_from is not None:
            return f"от {salary_from} {symbol}"
        return f"до {salary_to} {symbol}"

    @classmethod
    def format_location(
        cls,
        city: Any,
        is_remote: bool = False,
        remote_label: str = "Удаленно",
        default: str = "Не указано",
    ) -> str:
        """Формирует единую строку локации с пометкой об удалённой работе."""
        cleaned_city = cls.clean_text(city)
        if not cleaned_city:
            return f"Worldwide • {remote_label}" if is_remote else default

        lower_city = cleaned_city.lower()
        already_remote = "удален" in lower_city or "удалён" in lower_city or "remote" in lower_city
        if is_remote and not already_remote:
            return f"{cleaned_city} • {remote_label}"
        return cleaned_city

    @classmethod
    def merge_skills(
        cls,
        primary: list[str],
        secondary: list[str] | None = None,
        limit: int = 8,
    ) -> list[str]:
        """Объединяет два списка навыков без дубликатов (без учёта регистра)."""
        combined = list(primary)
        if secondary:
            combined.extend(secondary)

        result: list[str] = []
        seen: set[str] = set()
        for item in combined:
            skill = cls.clean_text(item)
            if not skill:
                continue
            key = skill.lower()
            if key not in seen:
                seen.add(key)
                result.append(skill)
                if len(result) >= limit:
                    break
        return result

    @classmethod
    def extract_skills_from_text(cls, *parts: Any, limit: int = 8) -> list[str]:
        """Находит упоминания известных IT-навыков в заголовке и описании вакансии."""
        cleaned_parts: list[str] = []
        for part in parts:
            if part:
                cleaned_parts.append(cls.strip_html(part))

        combined = " ".join(cleaned_parts).lower()
        if not combined:
            return []

        found: list[str] = []
        for label, pattern in KNOWN_TECH_KEYWORDS:
            if re.search(pattern, combined, re.IGNORECASE):
                found.append(label)
                if len(found) >= limit:
                    break
        return found

    @staticmethod
    def format_iso_date(raw_date: Any) -> str:
        """Преобразует дату из формата ISO (YYYY-MM-DD) или Unix timestamp в ДД.ММ.ГГГГ."""
        if raw_date is None or raw_date == "":
            return ""

        if isinstance(raw_date, (int, float)) and not isinstance(raw_date, bool):
            try:
                dt = datetime.fromtimestamp(int(raw_date), tz=timezone.utc)
                return dt.strftime("%d.%m.%Y")
            except (OSError, ValueError, OverflowError):
                return ""

        text = str(raw_date).strip()
        match = re.match(r"^(\d{4})-(\d{2})-(\d{2})", text)
        if match:
            return f"{match.group(3)}.{match.group(2)}.{match.group(1)}"
        return text

    @staticmethod
    def _expand_thousands(text: str) -> str:
        """Заменяет сокращения вроде '120k', '3.5k' или '35,3k' на полные числа."""
        def multiply_by_thousand(match: re.Match[str]) -> str:
            num_str = match.group(1).replace(",", ".")
            return str(int(round(float(num_str) * 1000)))

        return re.sub(r"(\d+(?:[.,]\d+)?)\s*[kк](?![a-zа-я0-9])", multiply_by_thousand, text)

    @staticmethod
    def _detect_currency(text: str, default_currency: str = "RUB") -> str:
        """Определяет валюту по символам и ключевым словам в строке зарплаты."""
        if re.search(r"(\$|usd|долл)", text):
            return "USD"
        if re.search(r"(€|eur|евро)", text):
            return "EUR"
        if re.search(r"(сом|kgs)", text):
            return "KGS"
        if re.search(r"(₸|kzt|тенг)", text):
            return "KZT"
        if re.search(r"(руб|₽|rur|rub)", text):
            return "RUB"
        return default_currency

    @classmethod
    def detect_salary_period(
        cls,
        salary_str: str | None = None,
        currency: str = "RUB",
        salary_from: int | None = None,
        salary_to: int | None = None,
        default_period: str = "monthly",
    ) -> str:
        """
        Определяет период оплаты ('monthly', 'yearly' или 'hourly'),
        чтобы не смешивать месячные, годовые и почасовые зарплаты в статистике.
        """
        text = cls.clean_text(salary_str).lower() if salary_str else ""
        if text:
            if re.search(r"(per\s*hour|/\s*(?:hour|hr|h)\b|\bhourly\b|в\s*час|/\s*час)", text):
                return "hourly"
            if re.search(r"(per\s*year|/\s*y(?:ear|r)?\b|\bannual(?:ly)?\b|\byearly\b|в\s*год|/\s*год)", text):
                return "yearly"
            if re.search(r"(per\s*month|/\s*m(?:onth|o)?\b|\bmonthly\b|в\s*мес|/\s*мес)", text):
                return "monthly"

        curr = (currency or "RUB").upper()
        bounds = [val for val in (salary_from, salary_to) if val is not None and val > 0]
        if curr in ("USD", "EUR") and bounds:
            top = max(bounds)
            if top >= 25000:
                return "yearly"
            if top <= 250 and default_period == "yearly":
                return "hourly"
            if top < 15000:
                return "monthly"

        return default_period

    @classmethod
    def parse_salary(
        cls,
        salary_str: str | None,
        default_currency: str = "RUB",
    ) -> tuple[int | None, int | None, str]:
        """Извлекает (salary_from, salary_to, currency) из текстовой строки зарплаты."""
        if not salary_str:
            return None, None, default_currency

        text = cls.clean_text(salary_str).lower()
        currency = cls._detect_currency(text, default_currency=default_currency)

        # Склеиваем разряды чисел ('150 000' -> '150000') и раскрываем 'k'/'к'
        normalized = re.sub(r"(\d)\s+(\d)", r"\1\2", text)
        normalized = cls._expand_thousands(normalized)
        cleaned = re.sub(r"[\$€₽₸]", "", normalized)

        # 1. Диапазон вида "от 150000 до 250000"
        match = re.search(r"(?:от|from)\s*(\d+)\s*(?:до|to|-|—|–)\s*(\d+)", cleaned)
        if match:
            low, high = int(match.group(1)), int(match.group(2))
            return (high, low, currency) if low > high else (low, high, currency)

        # 2. Диапазон через тире "120000 - 180000"
        match = re.search(r"(\d+)\s*[-—–]\s*(\d+)", cleaned)
        if match:
            low, high = int(match.group(1)), int(match.group(2))
            return (high, low, currency) if low > high else (low, high, currency)

        # 3. Только нижняя граница "от 100000"
        match = re.search(r"(?:от|from)\s*(\d+)", cleaned)
        if match:
            return int(match.group(1)), None, currency

        # 4. Только верхняя граница "до 300000"
        match = re.search(r"(?:до|to)\s*(\d+)", cleaned)
        if match:
            return None, int(match.group(1)), currency

        # 5. Одиночное число от 3 цифр и больше
        match = re.search(r"(\d{3,})", cleaned)
        if match:
            return int(match.group(1)), None, currency

        return None, None, currency

    @classmethod
    def matches_query(cls, vacancy: Vacancy, query: str, extra_text: str = "") -> bool:
        """Проверяет, подходит ли вакансия под поисковый запрос (для API без серверного фильтра)."""
        q = cls.clean_text(query).lower()
        if not q:
            return True
        if vacancy.matches_keyword(q):
            return True
        return q in cls.strip_html(extra_text).lower()

    def _request(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> requests.Response | None:
        """Выполняет безопасный GET-запрос с обработкой сетевых ошибок."""
        self.last_error = None
        try:
            response = self.session.get(
                url,
                params=params,
                headers=headers,
                timeout=self.timeout,
            )
            if response.status_code == 200:
                return response
            self.last_error = f"{self.source_name}: сервер вернул HTTP {response.status_code}"
        except requests.exceptions.Timeout:
            self.last_error = f"{self.source_name}: превышено время ожидания ({self.timeout} с)"
        except requests.exceptions.ConnectionError:
            self.last_error = f"{self.source_name}: не удалось подключиться к сайту"
        except requests.exceptions.RequestException as err:
            self.last_error = f"{self.source_name}: сетевая ошибка ({err})"

        print(f"[!] {self.last_error}")
        return None

    def fetch_html(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> str | None:
        """Загружает HTML-страницу по URL."""
        response = self._request(url, params=params, headers=headers)
        if response is None:
            return None
        return response.text

    def fetch_json(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Any:
        """Загружает и декодирует JSON-ответ API."""
        response = self._request(url, params=params, headers=headers)
        if response is None:
            return None
        try:
            return response.json()
        except ValueError as err:
            self.last_error = f"{self.source_name}: некорректный JSON в ответе ({err})"
            print(f"[!] {self.last_error}")
            return None

    @abstractmethod
    def parse(self, query: str = "", pages: int = 1) -> list[Vacancy]:
        """Абстрактный метод сбора вакансий. Реализуется в каждом дочернем парсере."""
        pass
