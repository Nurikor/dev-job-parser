"""
Модуль моделей данных.
Содержит класс Vacancy, инкапсулирующий информацию о вакансии,
правила фильтрации и преобразования данных.
"""

from typing import List, Optional, Dict, Any


class Vacancy:
    """
    Класс, представляющий отдельную IT-вакансию.

    Принцип ООП: Инкапсуляция — данные вакансии и логика работы с ними
    (расчёт средней зарплаты, форматирование, фильтрация) объединены внутри класса.
    """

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
        source: str = "Хабр Карьера",
        date: str = ""
    ):
        self.id = str(id_).strip()
        self.title = title.strip() if title else "Без названия"
        self.company = company.strip() if company else "Компания не указана"
        self.salary_from = int(salary_from) if salary_from is not None else None
        self.salary_to = int(salary_to) if salary_to is not None else None
        self.currency = currency.strip().upper() if currency else "RUB"
        self.salary_text = salary_text.strip() if salary_text else "Зарплата не указана"
        self.skills = [s.strip() for s in skills if s.strip()] if skills else []
        self.location = location.strip() if location else "Не указано"
        self.link = link.strip()
        self.source = source.strip()
        self.date = date.strip()

    @property
    def has_salary(self) -> bool:
        """Возвращает True, если хотя бы одна граница зарплаты указана."""
        return self.salary_from is not None or self.salary_to is not None

    @property
    def average_salary(self) -> Optional[float]:
        """
        Вычисляет среднюю зарплату для сортировки и аналитики.
        Если указана только одна граница, возвращает её.
        """
        if self.salary_from is not None and self.salary_to is not None:
            return (self.salary_from + self.salary_to) / 2.0
        if self.salary_from is not None:
            return float(self.salary_from)
        if self.salary_to is not None:
            return float(self.salary_to)
        return None

    @property
    def formatted_salary(self) -> str:
        """Красивое строковое представление зарплатной вилки с валютой."""
        if not self.has_salary:
            return "Зарплата не указана"

        curr_symbol = {
            "RUB": "₽",
            "USD": "$",
            "EUR": "€",
            "KGS": "сом",
            "KZT": "₸"
        }.get(self.currency, self.currency)

        if self.salary_from is not None and self.salary_to is not None:
            return f"{self.salary_from:,} – {self.salary_to:,} {curr_symbol}".replace(",", " ")
        if self.salary_from is not None:
            return f"от {self.salary_from:,} {curr_symbol}".replace(",", " ")
        if self.salary_to is not None:
            return f"до {self.salary_to:,} {curr_symbol}".replace(",", " ")
        return self.salary_text

    def matches_keyword(self, query: str) -> bool:
        """
        Проверяет, содержит ли вакансия (название, компания, стек навыков, город)
        указанное ключевое слово (без учёта регистра).
        """
        if not query:
            return True
        q = query.lower().strip()
        in_title = q in self.title.lower()
        in_company = q in self.company.lower()
        in_location = q in self.location.lower()
        in_skills = any(q in skill.lower() for skill in self.skills)
        return in_title or in_company or in_location or in_skills

    def matches_salary(self, min_salary: int, include_no_salary: bool = True, include_without_salary: Optional[bool] = None) -> bool:
        """
        Проверяет соответствие вакансии минимальной зарплатной планке.
        Если зарплата не указана, решение зависит от include_no_salary.
        """
        allow_no_salary = include_no_salary if include_without_salary is None else include_without_salary
        if not self.has_salary:
            return allow_no_salary

        # Оцениваем максимальную потенциальную зарплату (salary_to или salary_from)
        candidate_salary = self.salary_to if self.salary_to is not None else self.salary_from
        return candidate_salary >= min_salary

    def to_dict(self) -> Dict[str, Any]:
        """Сериализует объект вакансии в словарь для сохранения в JSON."""
        return {
            "id": self.id,
            "title": self.title,
            "company": self.company,
            "salary_from": self.salary_from,
            "salary_to": self.salary_to,
            "currency": self.currency,
            "salary_text": self.salary_text,
            "salary_formatted": self.formatted_salary,
            "average_salary": self.average_salary,
            "skills": self.skills,
            "location": self.location,
            "link": self.link,
            "source": self.source,
            "date": self.date,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Vacancy":
        """Создаёт экземпляр Vacancy из словаря (десериализация из JSON)."""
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
            source=data.get("source", "Хабр Карьера"),
            date=data.get("date", "")
        )

    def __repr__(self) -> str:
        return f"<Vacancy {self.id}: {self.title} @ {self.company} ({self.formatted_salary})>"
