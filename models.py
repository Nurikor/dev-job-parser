"""Модель данных IT-вакансии с валидацией и нормализацией полей."""

import re
from typing import Any, Dict, Iterable, List, Optional


CURRENCY_ALIASES = {
    "RUR": "RUB",
    "RUB": "RUB",
    "₽": "RUB",
    "РУБ": "RUB",
    "РУБ.": "RUB",
    "РУБЛЕЙ": "RUB",
    "USD": "USD",
    "$": "USD",
    "ДОЛЛ": "USD",
    "EUR": "EUR",
    "€": "EUR",
    "ЕВРО": "EUR",
    "KGS": "KGS",
    "СОМ": "KGS",
    "KZT": "KZT",
    "₸": "KZT",
    "ТЕНГЕ": "KZT",
    "BYN": "BYN",
    "BYR": "BYN",
    "UAH": "UAH",
    "₴": "UAH",
}

CURRENCY_SYMBOLS = {
    "RUB": "₽",
    "USD": "$",
    "EUR": "€",
    "KGS": "сом",
    "KZT": "₸",
    "BYN": "Br",
    "UAH": "₴",
}


def _clean_spaces(value: Optional[Any]) -> str:
    if value is None:
        return ""
    text = str(value).replace("\u00a0", " ").replace("\u202f", " ")
    return re.sub(r"\s+", " ", text).strip()


class Vacancy:
    """Модель вакансии с инкапсуляцией и нормализацией зарплаты, валюты и текстовых полей."""

    def __init__(
        self,
        id_: str,
        title: str,
        company: str,
        salary_from: Optional[int] = None,
        salary_to: Optional[int] = None,
        currency: Optional[str] = "RUB",
        salary_text: str = "Зарплата не указана",
        skills: Optional[List[str]] = None,
        location: str = "Не указано",
        link: str = "",
        source: str = "Habr Career",
        date: str = "",
    ):
        self._salary_from: Optional[int] = None
        self._salary_to: Optional[int] = None

        self.id = id_
        self.title = title
        self.company = company
        self.salary_from = salary_from
        self.salary_to = salary_to
        self.currency = currency
        self.salary_text = salary_text
        self.skills = skills if skills is not None else []
        self.location = location
        self.link = link
        self.source = source
        self.date = date

    @property
    def id(self) -> str:
        return self._id

    @id.setter
    def id(self, value: Optional[Any]) -> None:
        self._id = _clean_spaces(value)

    @property
    def title(self) -> str:
        return self._title

    @title.setter
    def title(self, value: Optional[str]) -> None:
        cleaned = _clean_spaces(value)
        self._title = cleaned if cleaned else "Без названия"

    @property
    def company(self) -> str:
        return self._company

    @company.setter
    def company(self, value: Optional[str]) -> None:
        cleaned = _clean_spaces(value)
        self._company = cleaned if cleaned else "Компания не указана"

    @staticmethod
    def _parse_bound(value: Optional[Any], field_name: str) -> Optional[int]:
        if value is None or value == "":
            return None
        if isinstance(value, bool):
            raise ValueError(f"Поле {field_name} должно быть числом")
        if isinstance(value, str):
            compact = re.sub(r"[\s\u00a0\u202f]+", "", value)
            if not compact:
                return None
            try:
                num = int(float(compact))
            except ValueError as exc:
                raise ValueError(f"Некорректное значение {field_name}: {value!r}") from exc
        elif isinstance(value, (int, float)):
            num = int(value)
        else:
            raise ValueError(f"Некорректный тип {field_name}: {type(value).__name__}")

        if num < 0:
            raise ValueError(f"Поле {field_name} не может быть отрицательным: {num}")
        return num

    def _normalize_salary_bounds(self) -> None:
        # Гарантируем salary_from <= salary_to при обеих указанных границах
        if self._salary_from is not None and self._salary_to is not None:
            if self._salary_from > self._salary_to:
                self._salary_from, self._salary_to = self._salary_to, self._salary_from

    @property
    def salary_from(self) -> Optional[int]:
        return self._salary_from

    @salary_from.setter
    def salary_from(self, value: Optional[Any]) -> None:
        self._salary_from = self._parse_bound(value, "salary_from")
        self._normalize_salary_bounds()

    @property
    def salary_to(self) -> Optional[int]:
        return self._salary_to

    @salary_to.setter
    def salary_to(self, value: Optional[Any]) -> None:
        self._salary_to = self._parse_bound(value, "salary_to")
        self._normalize_salary_bounds()

    @property
    def currency(self) -> str:
        return self._currency

    @currency.setter
    def currency(self, value: Optional[str]) -> None:
        cleaned = _clean_spaces(value).upper()
        if not cleaned:
            self._currency = "RUB"
        else:
            self._currency = CURRENCY_ALIASES.get(cleaned, cleaned)

    @property
    def salary_text(self) -> str:
        return self._salary_text

    @salary_text.setter
    def salary_text(self, value: Optional[str]) -> None:
        cleaned = _clean_spaces(value)
        self._salary_text = cleaned if cleaned else "Зарплата не указана"

    @property
    def skills(self) -> List[str]:
        return list(self._skills)

    @skills.setter
    def skills(self, value: Optional[Iterable[str]]) -> None:
        if value is None:
            self._skills = []
            return
        if isinstance(value, str):
            raw_items = value.split(",")
        else:
            raw_items = list(value)

        normalized: List[str] = []
        seen = set()
        for item in raw_items:
            cleaned = _clean_spaces(item)
            if not cleaned:
                continue
            key = cleaned.lower()
            if key not in seen:
                seen.add(key)
                normalized.append(cleaned)
        self._skills = normalized

    @property
    def location(self) -> str:
        return self._location

    @location.setter
    def location(self, value: Optional[str]) -> None:
        cleaned = _clean_spaces(value)
        self._location = cleaned if cleaned else "Не указано"

    @property
    def link(self) -> str:
        return self._link

    @link.setter
    def link(self, value: Optional[str]) -> None:
        self._link = str(value).strip() if value else ""

    @property
    def source(self) -> str:
        return self._source

    @source.setter
    def source(self, value: Optional[str]) -> None:
        cleaned = _clean_spaces(value)
        if not cleaned:
            raise ValueError("Поле source обязательно и не может быть пустым")
        self._source = cleaned

    @property
    def date(self) -> str:
        return self._date

    @date.setter
    def date(self, value: Optional[str]) -> None:
        self._date = _clean_spaces(value)

    @property
    def has_salary(self) -> bool:
        return self._salary_from is not None or self._salary_to is not None

    @property
    def average_salary(self) -> Optional[float]:
        if self._salary_from is not None and self._salary_to is not None:
            return (self._salary_from + self._salary_to) / 2.0
        if self._salary_from is not None:
            return float(self._salary_from)
        if self._salary_to is not None:
            return float(self._salary_to)
        return None

    @property
    def formatted_salary(self) -> str:
        if not self.has_salary:
            return "Зарплата не указана"

        curr_symbol = CURRENCY_SYMBOLS.get(self._currency, self._currency)

        if self._salary_from is not None and self._salary_to is not None:
            if self._salary_from == self._salary_to:
                return f"{self._salary_from:,} {curr_symbol}".replace(",", " ")
            return f"{self._salary_from:,} – {self._salary_to:,} {curr_symbol}".replace(",", " ")
        if self._salary_from is not None:
            return f"от {self._salary_from:,} {curr_symbol}".replace(",", " ")
        if self._salary_to is not None:
            return f"до {self._salary_to:,} {curr_symbol}".replace(",", " ")
        return self._salary_text

    def matches_keyword(self, query: str) -> bool:
        if not query:
            return True
        q = _clean_spaces(query).lower()
        if not q:
            return True
        return (
            q in self._title.lower()
            or q in self._company.lower()
            or q in self._location.lower()
            or q in self._source.lower()
            or any(q in skill.lower() for skill in self._skills)
        )

    def matches_salary(
        self,
        min_salary: int,
        include_no_salary: bool = True,
        include_without_salary: Optional[bool] = None,
    ) -> bool:
        allow_no_salary = include_no_salary if include_without_salary is None else include_without_salary
        if not self.has_salary:
            return allow_no_salary

        candidate_salary = self._salary_to if self._salary_to is not None else self._salary_from
        return candidate_salary >= min_salary

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self._id,
            "title": self._title,
            "company": self._company,
            "salary_from": self._salary_from,
            "salary_to": self._salary_to,
            "currency": self._currency,
            "salary_text": self._salary_text,
            "salary_formatted": self.formatted_salary,
            "average_salary": self.average_salary,
            "skills": list(self._skills),
            "location": self._location,
            "link": self._link,
            "source": self._source,
            "date": self._date,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Vacancy":
        raw_source = data.get("source")
        source = _clean_spaces(raw_source) if raw_source else "Habr Career"
        return cls(
            id_=data.get("id", ""),
            title=data.get("title", ""),
            company=data.get("company", ""),
            salary_from=data.get("salary_from"),
            salary_to=data.get("salary_to"),
            currency=data.get("currency", "RUB"),
            salary_text=data.get("salary_text", "Зарплата не указана"),
            skills=data.get("skills", []),
            location=data.get("location", "Не указано"),
            link=data.get("link", ""),
            source=source,
            date=data.get("date", ""),
        )

    def __repr__(self) -> str:
        return f"<Vacancy {self._id} [{self._source}]: {self._title} @ {self._company} ({self.formatted_salary})>"
