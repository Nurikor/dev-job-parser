"""
Модуль бизнес-логики и аналитики вакансий.
Содержит класс VacancyService, инкапсулирующий алгоритмы фильтрации,
сортировки и сбора статистических метрик.
"""

from collections import Counter
from typing import List, Optional, Dict, Any

from models import Vacancy


class VacancyService:
    """
    Сервисный класс для обработки и анализа списков вакансий.

    Принцип ООП: Инкапсуляция алгоритмов фильтрации, ранжирования
    и статистических вычислений в едином объекте сервиса.
    """

    @staticmethod
    def filter_vacancies(
        vacancies: List[Vacancy],
        keyword: str = "",
        min_salary: Optional[int] = None,
        include_no_salary: bool = True,
        currency: Optional[str] = None
    ) -> List[Vacancy]:
        """
        Фильтрует список вакансий по ключевому слову, порогу зарплаты и валюте.
        """
        result = []
        for vac in vacancies:
            # 1. Фильтрация по ключевому слову (название, компания, стек, локация)
            if keyword and not vac.matches_keyword(keyword):
                continue

            # 2. Фильтрация по валюте, если указана
            if currency and vac.currency.upper() != currency.upper():
                continue

            # 3. Фильтрация по минимальной зарплате
            if min_salary is not None:
                if not vac.matches_salary(min_salary, include_no_salary=include_no_salary):
                    continue

            result.append(vac)

        return result

    @staticmethod
    def sort_vacancies(
        vacancies: List[Vacancy],
        sort_by: str = "salary",
        descending: bool = True
    ) -> List[Vacancy]:
        """
        Сортирует список вакансий.
        Поддерживаемые режимы sort_by:
        - "salary": по средней зарплате (вакансии без указанной зарплаты помещаются в конец).
        - "title": по алфавиту названия должности.
        - "company": по алфавиту названия компании.
        """
        if sort_by == "salary":
            # Вакансии без указанной зарплаты отправляем в конец списка
            def salary_sort_key(vac: Vacancy):
                avg = vac.average_salary
                if avg is None:
                    # При сортировке по убыванию - бесконечно малое число, при возрастании - бесконечно большое
                    return float("-inf") if descending else float("inf")
                return avg

            return sorted(vacancies, key=salary_sort_key, reverse=descending)

        elif sort_by == "title":
            return sorted(vacancies, key=lambda v: v.title.lower(), reverse=descending)

        elif sort_by == "company":
            return sorted(vacancies, key=lambda v: v.company.lower(), reverse=descending)

        return list(vacancies)

    @staticmethod
    def calculate_statistics(vacancies: List[Vacancy]) -> Dict[str, Any]:
        """
        Вычисляет статистические показатели по переданному списку вакансий.
        """
        total = len(vacancies)
        if total == 0:
            return {
                "total": 0,
                "with_salary": 0,
                "without_salary": 0,
                "min_salary": 0,
                "max_salary": 0,
                "avg_salary": 0,
                "top_skills": [],
                "remote_count": 0
            }

        salaries_rub = [
            v.average_salary for v in vacancies
            if v.average_salary is not None and v.currency == "RUB"
        ]

        # Подсчёт популярных навыков
        all_skills = []
        for v in vacancies:
            all_skills.extend(v.skills)
        skill_counts = Counter(all_skills).most_common(10)

        # Подсчёт удалёнки
        remote_count = sum(1 for v in vacancies if "удален" in v.location.lower())

        with_salary_count = sum(1 for v in vacancies if v.has_salary)

        return {
            "total": total,
            "with_salary": with_salary_count,
            "without_salary": total - with_salary_count,
            "min_salary": int(min(salaries_rub)) if salaries_rub else 0,
            "max_salary": int(max(salaries_rub)) if salaries_rub else 0,
            "avg_salary": int(sum(salaries_rub) / len(salaries_rub)) if salaries_rub else 0,
            "top_skills": skill_counts,
            "remote_count": remote_count
        }

    @staticmethod
    def format_console_card(vac: Vacancy, index: int) -> str:
        """Форматирует вакансию для читаемого компактного вывода в терминале."""
        skills_str = ", ".join(vac.skills[:5]) if vac.skills else "Не указаны"
        if len(vac.skills) > 5:
            skills_str += f" (+ещё {len(vac.skills) - 5})"

        lines = [
            f"[{index}] {vac.title}",
            f"    Компания : {vac.company}",
            f"    Зарплата : {vac.formatted_salary}",
            f"    Локация  : {vac.location}",
            f"    Стек     : {skills_str}",
            f"    Ссылка   : {vac.link}"
        ]
        return "\n".join(lines)
