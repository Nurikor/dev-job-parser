"""Фильтрация, сортировка и статистический анализ списка вакансий."""

from dataclasses import asdict, dataclass
from typing import Any

from models import Vacancy, clean_text


@dataclass
class CurrencySalaryStats:
    """Сводка зарплат по одной валюте (используется @dataclass для компактного хранения)."""

    currency: str
    count: int
    min_salary: int
    max_salary: int
    avg_salary: int


class VacancyAnalyzer:
    """
    Класс для обработки и анализа собранных вакансий.

    Инкапсулирует алгоритмы фильтрации, сортировки и расчёта статистики,
    отделяя бизнес-логику от консольного и веб-интерфейса.
    """

    REMOTE_MARKERS = ("удален", "удалён", "remote")

    @staticmethod
    def filter_vacancies(
        vacancies: list[Vacancy],
        keyword: str = "",
        min_salary: int | None = None,
        include_no_salary: bool = True,
        currency: str | None = None,
        source: str | None = None,
    ) -> list[Vacancy]:
        """Фильтрует вакансии по ключевому слову, площадке, валюте и минимальной зарплате."""
        if min_salary is not None and min_salary < 0:
            raise ValueError("Минимальная зарплата не может быть отрицательной.")

        source_norm = clean_text(source).lower() if source else ""
        currency_norm = clean_text(currency).upper() if currency else ""

        result: list[Vacancy] = []
        for vac in vacancies:
            if keyword and not vac.matches_keyword(keyword):
                continue

            if source_norm and source_norm not in ("all", "все"):
                if vac.source.lower() != source_norm:
                    continue

            if currency_norm and currency_norm != "ALL":
                if vac.currency.upper() != currency_norm:
                    continue

            if min_salary is not None:
                if not vac.matches_salary(min_salary, include_no_salary=include_no_salary):
                    continue

            result.append(vac)

        return result

    @staticmethod
    def sort_vacancies(
        vacancies: list[Vacancy],
        sort_by: str = "salary",
        descending: bool = True,
    ) -> list[Vacancy]:
        """Сортирует копию списка вакансий по зарплате, должности, компании или площадке."""
        if sort_by == "salary":
            def get_salary_key(vac: Vacancy) -> float:
                avg = vac.average_salary
                if avg is None:
                    # Вакансии без зарплаты всегда отправляем в конец списка
                    return float("-inf") if descending else float("inf")
                return avg

            return sorted(vacancies, key=get_salary_key, reverse=descending)

        if sort_by == "title":
            def get_title_key(vac: Vacancy) -> str:
                return vac.title.lower()

            return sorted(vacancies, key=get_title_key, reverse=descending)

        if sort_by == "company":
            def get_company_key(vac: Vacancy) -> str:
                return vac.company.lower()

            return sorted(vacancies, key=get_company_key, reverse=descending)

        if sort_by == "source":
            def get_source_key(vac: Vacancy) -> str:
                return vac.source.lower()

            return sorted(vacancies, key=get_source_key, reverse=descending)

        return list(vacancies)

    @classmethod
    def _is_remote(cls, vacancy: Vacancy) -> bool:
        """Проверяет, указан ли в локации удалённый формат работы."""
        loc = vacancy.location.lower()
        for marker in cls.REMOTE_MARKERS:
            if marker in loc:
                return True
        return False

    @staticmethod
    def _sort_count_pairs(counts: dict[str, int]) -> list[tuple[str, int]]:
        """Сортирует словарь частот по убыванию количества, затем по алфавиту."""
        pairs = list(counts.items())

        def pair_key(item: tuple[str, int]) -> tuple[int, str]:
            return (-item[1], item[0].lower())

        return sorted(pairs, key=pair_key)

    @classmethod
    def calculate_statistics(cls, vacancies: list[Vacancy]) -> dict[str, Any]:
        """Рассчитывает общую статистику: зарплаты, удалёнку, топ навыков и распределение по сайтам."""
        total = len(vacancies)
        if total == 0:
            return {
                "total": 0,
                "with_salary": 0,
                "without_salary": 0,
                "primary_currency": "RUB",
                "min_salary": 0,
                "max_salary": 0,
                "avg_salary": 0,
                "salary_by_currency": {},
                "top_skills": [],
                "remote_count": 0,
                "remote_percent": 0,
                "sources": [],
            }

        with_salary = 0
        remote_count = 0
        salaries_by_currency: dict[str, list[float]] = {}
        skill_counts: dict[str, int] = {}
        source_counts: dict[str, int] = {}

        # Проходим по всем вакансиям за один понятный цикл
        for vac in vacancies:
            if vac.has_salary and vac.average_salary is not None:
                with_salary += 1
                curr = vac.currency
                if curr not in salaries_by_currency:
                    salaries_by_currency[curr] = []
                salaries_by_currency[curr].append(vac.average_salary)

            if cls._is_remote(vac):
                remote_count += 1

            source_counts[vac.source] = source_counts.get(vac.source, 0) + 1

            for skill in vac.skills:
                skill_counts[skill] = skill_counts.get(skill, 0) + 1

        # Считаем минимум, максимум и среднее отдельно по каждой валюте
        salary_summary: dict[str, dict[str, Any]] = {}
        for curr, values in salaries_by_currency.items():
            summary = CurrencySalaryStats(
                currency=curr,
                count=len(values),
                min_salary=int(min(values)),
                max_salary=int(max(values)),
                avg_salary=int(sum(values) / len(values)),
            )
            salary_summary[curr] = asdict(summary)

        # Основная валюта для сводных карточек: RUB (если есть), иначе самая частая
        primary_currency = "RUB"
        if "RUB" not in salary_summary and salary_summary:
            best_curr = ""
            best_count = -1
            for curr, info in salary_summary.items():
                if info["count"] > best_count:
                    best_count = info["count"]
                    best_curr = curr
            primary_currency = best_curr

        primary = salary_summary.get(primary_currency)

        return {
            "total": total,
            "with_salary": with_salary,
            "without_salary": total - with_salary,
            "primary_currency": primary_currency,
            "min_salary": primary["min_salary"] if primary else 0,
            "max_salary": primary["max_salary"] if primary else 0,
            "avg_salary": primary["avg_salary"] if primary else 0,
            "salary_by_currency": salary_summary,
            "top_skills": cls._sort_count_pairs(skill_counts)[:10],
            "remote_count": remote_count,
            "remote_percent": round((remote_count / total) * 100),
            "sources": cls._sort_count_pairs(source_counts),
        }
