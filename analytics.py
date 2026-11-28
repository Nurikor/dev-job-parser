"""Фильтрация, сортировка и аналитика по списку вакансий."""

from collections import Counter
from typing import Any, Dict, List, Optional

from models import Vacancy


class VacancyService:
    """Сервис обработки и статистики по вакансиям."""

    @staticmethod
    def filter_vacancies(
        vacancies: List[Vacancy],
        keyword: str = "",
        min_salary: Optional[int] = None,
        include_no_salary: bool = True,
        currency: Optional[str] = None,
        source: Optional[str] = None,
    ) -> List[Vacancy]:
        result: List[Vacancy] = []
        source_norm = source.strip().lower() if source else ""

        for vac in vacancies:
            if keyword and not vac.matches_keyword(keyword):
                continue
            if source_norm and source_norm not in ("all", "все"):
                if vac.source.lower() != source_norm:
                    continue
            if currency and vac.currency.upper() != currency.upper():
                continue
            if min_salary is not None:
                if not vac.matches_salary(min_salary, include_no_salary=include_no_salary):
                    continue
            result.append(vac)

        return result

    @staticmethod
    def sort_vacancies(
        vacancies: List[Vacancy],
        sort_by: str = "salary",
        descending: bool = True,
    ) -> List[Vacancy]:
        if sort_by == "salary":
            def salary_sort_key(vac: Vacancy) -> float:
                avg = vac.average_salary
                if avg is None:
                    return float("-inf") if descending else float("inf")
                return avg

            return sorted(vacancies, key=salary_sort_key, reverse=descending)

        if sort_by == "title":
            return sorted(vacancies, key=lambda v: v.title.lower(), reverse=descending)

        if sort_by == "company":
            return sorted(vacancies, key=lambda v: v.company.lower(), reverse=descending)

        if sort_by == "source":
            return sorted(vacancies, key=lambda v: v.source.lower(), reverse=descending)

        return list(vacancies)

    @staticmethod
    def calculate_statistics(vacancies: List[Vacancy]) -> Dict[str, Any]:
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
                "remote_count": 0,
                "remote_percent": 0,
                "sources": [],
            }

        salaries_rub = [
            v.average_salary
            for v in vacancies
            if v.average_salary is not None and v.currency == "RUB"
        ]

        all_skills: List[str] = []
        for v in vacancies:
            all_skills.extend(v.skills)
        skill_counts = Counter(all_skills).most_common(10)

        source_counts = Counter(v.source for v in vacancies).most_common()

        remote_count = sum(
            1
            for v in vacancies
            if any(marker in v.location.lower() for marker in ("удален", "удалён", "remote"))
        )
        with_salary_count = sum(1 for v in vacancies if v.has_salary)

        return {
            "total": total,
            "with_salary": with_salary_count,
            "without_salary": total - with_salary_count,
            "min_salary": int(min(salaries_rub)) if salaries_rub else 0,
            "max_salary": int(max(salaries_rub)) if salaries_rub else 0,
            "avg_salary": int(sum(salaries_rub) / len(salaries_rub)) if salaries_rub else 0,
            "top_skills": skill_counts,
            "remote_count": remote_count,
            "remote_percent": round((remote_count / total) * 100),
            "sources": source_counts,
        }

    @staticmethod
    def format_console_card(vac: Vacancy, index: int) -> str:
        skills_str = ", ".join(vac.skills[:5]) if vac.skills else "Не указаны"
        if len(vac.skills) > 5:
            skills_str += f" (+{len(vac.skills) - 5})"

        lines = [
            f"[{index}] {vac.title} ({vac.source})",
            f"    Компания : {vac.company}",
            f"    Зарплата : {vac.formatted_salary}",
            f"    Локация  : {vac.location}",
            f"    Стек     : {skills_str}",
            f"    Ссылка   : {vac.link or '-'}",
        ]
        return "\n".join(lines)
