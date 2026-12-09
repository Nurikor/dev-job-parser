"""Модель данных IT-вакансии с инкапсуляцией и валидацией полей."""

import re
from typing import Any


# Словарь для приведения разных написаний валют к единому коду ISO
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
    "UZS": "UZS",
    "СУМ": "UZS",
    "GEL": "GEL",
    "ЛАРИ": "GEL",
}

# Символы валют для красивого вывода зарплаты
CURRENCY_SYMBOLS = {
    "RUB": "₽",
    "USD": "$",
    "EUR": "€",
    "KGS": "сом",
    "KZT": "₸",
    "BYN": "Br",
    "UAH": "₴",
    "UZS": "сум",
    "GEL": "₾",
}

# Нормализация периода выплаты зарплаты (месячная, годовая или почасовая)
SALARY_PERIOD_ALIASES = {
    "monthly": "monthly",
    "month": "monthly",
    "mo": "monthly",
    "мес": "monthly",
    "мес.": "monthly",
    "месяц": "monthly",
    "в месяц": "monthly",
    "yearly": "yearly",
    "year": "yearly",
    "yr": "yearly",
    "annual": "yearly",
    "год": "yearly",
    "в год": "yearly",
    "годовая": "yearly",
    "hourly": "hourly",
    "hour": "hourly",
    "hr": "hourly",
    "h": "hourly",
    "час": "hourly",
    "в час": "hourly",
    "почасовая": "hourly",
}


def clean_text(value: Any) -> str:
    """Убирает лишние и неразрывные пробелы из строки."""
    if value is None:
        return ""
    text = str(value).replace("\u00a0", " ").replace("\u202f", " ")
    return re.sub(r"\s+", " ", text).strip()


class Vacancy:
    """
    Класс описывает одну IT-вакансию.

    Принцип ООП — ИНКАПСУЛЯЦИЯ:
    критичные поля (_salary_from, _salary_to, _currency, _skills, _source)
    скрыты внутри класса и изменяются только через свойства @property / @setter
    с обязательной проверкой корректности значений.
    """

    def __init__(
        self,
        id_: str,
        title: str,
        company: str,
        salary_from: int | str | None = None,
        salary_to: int | str | None = None,
        currency: str | None = "RUB",
        salary_text: str = "Зарплата не указана",
        skills: list[str] | str | None = None,
        location: str = "Не указано",
        link: str = "",
        source: str = "Не указан",
        date: str = "",
        salary_period: str = "monthly",
    ):
        # Внутренние (инкапсулированные) атрибуты зарплаты
        self._salary_from: int | None = None
        self._salary_to: int | None = None

        # Простые текстовые поля с нормализацией пробелов
        self.id = clean_text(id_)  # id_ в параметре, чтобы не перекрывать встроенную id()
        self.title = clean_text(title) or "Без названия"
        self.company = clean_text(company) or "Компания не указана"
        self.salary_text = clean_text(salary_text) or "Зарплата не указана"
        self.location = clean_text(location) or "Не указано"
        self.link = str(link).strip() if link else ""
        self.date = clean_text(date)

        # Поля с валидацией через @setter (инкапсуляция)
        self.salary_from = salary_from
        self.salary_to = salary_to
        self.currency = currency
        self.salary_period = salary_period
        self.skills = skills if skills is not None else []
        self.source = source

    @staticmethod
    def _parse_salary_bound(value: Any, field_name: str) -> int | None:
        """Проверяет и преобразует границу зарплаты в неотрицательное целое число."""
        if value is None or value == "":
            return None
        if isinstance(value, bool):
            raise ValueError(f"Поле '{field_name}' должно быть числом, а не логическим значением.")

        if isinstance(value, str):
            compact = re.sub(r"[\s\u00a0\u202f]+", "", value)
            if not compact:
                return None
            try:
                number = int(float(compact))
            except ValueError as err:
                raise ValueError(f"Некорректное числовое значение для '{field_name}': {value!r}") from err
        elif isinstance(value, (int, float)):
            number = int(value)
        else:
            raise ValueError(f"Некорректный тип данных для '{field_name}': {type(value).__name__}")

        if number < 0:
            raise ValueError(f"Зарплата ({field_name}) не может быть отрицательной: {number}")
        return number

    def _fix_salary_order(self) -> None:
        """Если минимальная зарплата больше максимальной, меняет их местами."""
        if self._salary_from is not None and self._salary_to is not None:
            if self._salary_from > self._salary_to:
                self._salary_from, self._salary_to = self._salary_to, self._salary_from

    @property
    def salary_from(self) -> int | None:
        return self._salary_from

    @salary_from.setter
    def salary_from(self, value: Any) -> None:
        self._salary_from = self._parse_salary_bound(value, "salary_from")
        self._fix_salary_order()

    @property
    def salary_to(self) -> int | None:
        return self._salary_to

    @salary_to.setter
    def salary_to(self, value: Any) -> None:
        self._salary_to = self._parse_salary_bound(value, "salary_to")
        self._fix_salary_order()

    @property
    def currency(self) -> str:
        return self._currency

    @currency.setter
    def currency(self, value: str | None) -> None:
        code = clean_text(value).upper()
        if not code:
            self._currency = "RUB"
        else:
            self._currency = CURRENCY_ALIASES.get(code, code)

    @property
    def salary_period(self) -> str:
        """Возвращает период выплаты зарплаты ('monthly', 'yearly' или 'hourly')."""
        return self._salary_period

    @salary_period.setter
    def salary_period(self, value: str | None) -> None:
        raw = clean_text(value).lower()
        if not raw:
            self._salary_period = "monthly"
            return
        normalized = SALARY_PERIOD_ALIASES.get(raw)
        if normalized is None:
            raise ValueError(
                f"Некорректный период зарплаты: {value!r}. Допустимы 'monthly', 'yearly' или 'hourly'."
            )
        self._salary_period = normalized

    @property
    def skills(self) -> list[str]:
        # Возвращаем копию списка, чтобы защитить внутреннее состояние объекта
        return list(self._skills)

    @skills.setter
    def skills(self, value: list[str] | str | None) -> None:
        if value is None:
            self._skills = []
            return

        if isinstance(value, str):
            raw_items = value.split(",")
        else:
            raw_items = list(value)

        cleaned_skills: list[str] = []
        seen: set[str] = set()
        for item in raw_items:
            skill = clean_text(item)
            if not skill:
                continue
            key = skill.lower()
            if key not in seen:
                seen.add(key)
                cleaned_skills.append(skill)

        self._skills = cleaned_skills

    @property
    def source(self) -> str:
        return self._source

    @source.setter
    def source(self, value: str | None) -> None:
        cleaned = clean_text(value)
        if not cleaned:
            raise ValueError("Поле 'source' (площадка) обязательно и не может быть пустым.")
        self._source = cleaned

    @property
    def has_salary(self) -> bool:
        """Возвращает True, если указана хотя бы одна граница зарплаты."""
        return self._salary_from is not None or self._salary_to is not None

    @property
    def average_salary(self) -> float | None:
        """Вычисляет среднее значение зарплаты для сортировки и аналитики."""
        if self._salary_from is not None and self._salary_to is not None:
            return (self._salary_from + self._salary_to) / 2.0
        if self._salary_from is not None:
            return float(self._salary_from)
        if self._salary_to is not None:
            return float(self._salary_to)
        return None

    @property
    def formatted_salary(self) -> str:
        """Форматирует зарплату для удобного отображения пользователю."""
        if not self.has_salary:
            return "Зарплата не указана"

        symbol = CURRENCY_SYMBOLS.get(self._currency, self._currency)
        if self._salary_period == "yearly":
            period_suffix = " / год"
        elif self._salary_period == "hourly":
            period_suffix = " / час"
        else:
            period_suffix = ""

        if self._salary_from is not None and self._salary_to is not None:
            if self._salary_from == self._salary_to:
                return f"{self._salary_from:,} {symbol}{period_suffix}".replace(",", " ")
            return f"{self._salary_from:,} – {self._salary_to:,} {symbol}{period_suffix}".replace(",", " ")

        if self._salary_from is not None:
            return f"от {self._salary_from:,} {symbol}{period_suffix}".replace(",", " ")

        return f"до {self._salary_to:,} {symbol}{period_suffix}".replace(",", " ")

    def matches_keyword(self, query: str) -> bool:
        """Проверяет, встречается ли ключевое слово в полях вакансии или её навыках."""
        q = clean_text(query).lower()
        if not q:
            return True

        if (
            q in self.title.lower()
            or q in self.company.lower()
            or q in self.location.lower()
            or q in self._source.lower()
        ):
            return True

        for skill in self._skills:
            if q in skill.lower():
                return True
        return False

    def matches_salary(self, min_salary: int, include_no_salary: bool = True) -> bool:
        """Проверяет соответствие вакансии минимальному порогу зарплаты."""
        if min_salary < 0:
            raise ValueError("Минимальная зарплата для фильтра не может быть отрицательной.")

        if not self.has_salary:
            return include_no_salary

        # Если указана верхняя граница вилки, сравниваем с ней, иначе с нижней
        candidate = self._salary_to if self._salary_to is not None else self._salary_from
        return candidate is not None and candidate >= min_salary

    def to_dict(self) -> dict[str, Any]:
        """Преобразует объект Vacancy в словарь для сохранения в JSON и передачи по API."""
        return {
            "id": self.id,
            "title": self.title,
            "company": self.company,
            "salary_from": self._salary_from,
            "salary_to": self._salary_to,
            "currency": self._currency,
            "salary_period": self._salary_period,
            "salary_text": self.salary_text,
            "salary_formatted": self.formatted_salary,
            "average_salary": self.average_salary,
            "skills": list(self._skills),
            "location": self.location,
            "link": self.link,
            "source": self._source,
            "date": self.date,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Vacancy":
        """Восстанавливает объект Vacancy из словаря (например, из JSON)."""
        raw_source = clean_text(data.get("source"))
        source = raw_source if raw_source else "Не указан"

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
            salary_period=data.get("salary_period", "monthly"),
        )

    def __repr__(self) -> str:
        return f"<Vacancy {self.id} [{self._source}]: {self.title} @ {self.company} ({self.formatted_salary})>"
