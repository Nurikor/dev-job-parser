"""Базовый абстрактный класс для парсеров вакансий."""

import re
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import requests

from models import Vacancy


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
    """Абстрактный парсер с общей HTTP-сессией, очисткой текста и разбором зарплат."""

    source_key: str = "base"
    source_name: str = "Base"

    def __init__(self, timeout: int = 12):
        self.timeout = timeout
        self.last_error: Optional[str] = None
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
    def clean_text(raw_text: Optional[str]) -> str:
        if not raw_text:
            return ""
        cleaned = str(raw_text).replace("\u00a0", " ").replace("\u202f", " ")
        return re.sub(r"\s+", " ", cleaned).strip()

    @classmethod
    def strip_html(cls, raw_html: Optional[str]) -> str:
        if not raw_html:
            return ""
        without_tags = re.sub(r"<[^>]+>", " ", str(raw_html))
        return cls.clean_text(without_tags)

    @classmethod
    def extract_skills_from_text(cls, *parts: Optional[str], limit: int = 8) -> List[str]:
        combined = " ".join(cls.strip_html(p) for p in parts if p).lower()
        if not combined:
            return []
        found: List[str] = []
        for label, pattern in KNOWN_TECH_KEYWORDS:
            if re.search(pattern, combined, re.IGNORECASE):
                found.append(label)
                if len(found) >= limit:
                    break
        return found

    @staticmethod
    def format_iso_date(raw_date: Optional[Any]) -> str:
        if raw_date is None or raw_date == "":
            return ""
        if isinstance(raw_date, (int, float)) and not isinstance(raw_date, bool):
            try:
                return datetime.fromtimestamp(int(raw_date), tz=timezone.utc).strftime("%d.%m.%Y")
            except (OSError, ValueError, OverflowError):
                return ""
        text = str(raw_date).strip()
        match = re.match(r"^(\d{4})-(\d{2})-(\d{2})", text)
        if match:
            return f"{match.group(3)}.{match.group(2)}.{match.group(1)}"
        return text

    @staticmethod
    def _expand_k_suffix(text: str) -> str:
        return re.sub(
            r"(\d+)\s*[kк](?![a-zа-я0-9])",
            lambda m: str(int(m.group(1)) * 1000),
            text,
        )

    @classmethod
    def parse_salary(cls, salary_str: Optional[str]) -> Tuple[Optional[int], Optional[int], str]:
        """Извлекает (salary_from, salary_to, currency) из строки с зарплатой."""
        if not salary_str:
            return None, None, "RUB"

        text = cls.clean_text(salary_str).lower()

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

        normalized = re.sub(r"(\d)\s+(\d)", r"\1\2", text)
        normalized = cls._expand_k_suffix(normalized)
        cleaned_numbers = re.sub(r"[\$€₽₸]", "", normalized)

        def ordered_bounds(left: int, right: int) -> Tuple[int, int]:
            return (right, left) if left > right else (left, right)

        range_match = re.search(r"(?:от|from)\s*(\d+)\s*(?:до|to|-|—|–)\s*(\d+)", cleaned_numbers)
        if range_match:
            s_from, s_to = ordered_bounds(int(range_match.group(1)), int(range_match.group(2)))
            return s_from, s_to, currency

        dash_match = re.search(r"(\d+)\s*[-—–]\s*(\d+)", cleaned_numbers)
        if dash_match:
            s_from, s_to = ordered_bounds(int(dash_match.group(1)), int(dash_match.group(2)))
            return s_from, s_to, currency

        from_match = re.search(r"(?:от|from)\s*(\d+)", cleaned_numbers)
        if from_match:
            return int(from_match.group(1)), None, currency

        to_match = re.search(r"(?:до|to)\s*(\d+)", cleaned_numbers)
        if to_match:
            return None, int(to_match.group(1)), currency

        digits_match = re.search(r"(\d{3,})", cleaned_numbers)
        if digits_match:
            return int(digits_match.group(1)), None, currency

        return None, None, currency

    def fetch_html(
        self,
        url: str,
        params: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> Optional[str]:
        self.last_error = None
        try:
            response = self.session.get(url, params=params, headers=headers, timeout=self.timeout)
            if response.status_code == 200:
                return response.text
            self.last_error = f"{self.source_name}: HTTP {response.status_code} ({url})"
        except requests.exceptions.Timeout:
            self.last_error = f"{self.source_name}: таймаут запроса ({self.timeout} с)"
        except requests.exceptions.ConnectionError:
            self.last_error = f"{self.source_name}: ошибка соединения с сервером"
        except requests.exceptions.RequestException as err:
            self.last_error = f"{self.source_name}: сетевая ошибка ({err})"

        print(f"[!] {self.last_error}")
        return None

    def fetch_json(
        self,
        url: str,
        params: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> Optional[Any]:
        self.last_error = None
        try:
            response = self.session.get(url, params=params, headers=headers, timeout=self.timeout)
            if response.status_code != 200:
                self.last_error = f"{self.source_name}: HTTP {response.status_code} ({url})"
                print(f"[!] {self.last_error}")
                return None
            return response.json()
        except ValueError as err:
            self.last_error = f"{self.source_name}: некорректный JSON в ответе ({err})"
        except requests.exceptions.Timeout:
            self.last_error = f"{self.source_name}: таймаут запроса ({self.timeout} с)"
        except requests.exceptions.ConnectionError:
            self.last_error = f"{self.source_name}: ошибка соединения с сервером"
        except requests.exceptions.RequestException as err:
            self.last_error = f"{self.source_name}: сетевая ошибка ({err})"

        print(f"[!] {self.last_error}")
        return None

    @abstractmethod
    def parse(self, query: str = "", pages: int = 1) -> List[Vacancy]:
        pass
