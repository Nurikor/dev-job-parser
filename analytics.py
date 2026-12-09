"""Фильтрация, сортировка и статистический анализ списка вакансий."""

from dataclasses import asdict, dataclass
from typing import Any

from models import Vacancy, clean_text
from rates import ExchangeRateService


@dataclass
class CurrencySalaryStats:
    """Сводка зарплат по одной валюте и периоду оплаты (месяц или год)."""

    currency: str
    count: int
    min_salary: int
    max_salary: int
    avg_salary: int
    period: str = "monthly"


class VacancyAnalyzer:
    """
    Класс для обработки и анализа собранных вакансий.

    Инкапсулирует алгоритмы фильтрации, сортировки и расчёта статистики,
    отделяя бизнес-логику от консольного и веб-интерфейса.
    """

    REMOTE_MARKERS = ("удален", "удалён", "remote")
    HOURS_PER_MONTH = 160  # Стандартный рабочий месяц (40 ч/нед * 4 нед) для сравнения почасовых ставок

    @staticmethod
    def _monthly_salary_value(vacancy: Vacancy, prefer_upper: bool = False) -> float | None:
        """Возвращает зарплату в пересчёте на месяц (для сравнения годовых, месячных и почасовых вилок)."""
        if not vacancy.has_salary:
            return None
        if prefer_upper:
            base = float(vacancy.salary_to if vacancy.salary_to is not None else vacancy.salary_from)  # type: ignore[arg-type]
        else:
            base = vacancy.average_salary
        if base is None:
            return None
        if vacancy.salary_period == "yearly":
            return base / 12.0
        if vacancy.salary_period == "hourly":
            return base * VacancyAnalyzer.HOURS_PER_MONTH
        return base

    @staticmethod
    def filter_vacancies(
        vacancies: list[Vacancy],
        keyword: str = "",
        min_salary: int | None = None,
        include_no_salary: bool = True,
        currency: str | None = None,
        source: str | None = None,
        rates_to_kgs: dict[str, float] | None = None,
        min_salary_currency: str = "RUB",
        require_rates_for_all_currencies: bool = False,
    ) -> list[Vacancy]:
        """Фильтрует вакансии по ключевому слову, площадке, валюте и минимальной зарплате."""
        if min_salary is not None and min_salary < 0:
            raise ValueError("Минимальная зарплата не может быть отрицательной.")

        source_norm = clean_text(source).lower() if source else ""
        currency_norm = clean_text(currency).upper() if currency else ""
        is_all_currencies = not currency_norm or currency_norm == "ALL"

        # Если запрошен мультивалютный фильтр по зарплате, но курсы валют недоступны —
        # безопасно отключаем фильтр по минимальной зарплате, чтобы не сравнивать разные валюты напрямую.
        apply_salary_filter = min_salary is not None
        if apply_salary_filter and is_all_currencies and require_rates_for_all_currencies and not rates_to_kgs:
            apply_salary_filter = False

        result: list[Vacancy] = []
        for vac in vacancies:
            if keyword and not vac.matches_keyword(keyword):
                continue

            if source_norm and source_norm not in ("all", "все"):
                if vac.source.lower() != source_norm:
                    continue

            if not is_all_currencies:
                if vac.currency.upper() != currency_norm:
                    continue

            if apply_salary_filter and min_salary is not None:
                if not vac.has_salary:
                    if not include_no_salary:
                        continue
                elif is_all_currencies and rates_to_kgs:
                    monthly_val = VacancyAnalyzer._monthly_salary_value(vac, prefer_upper=True)
                    converted = ExchangeRateService.convert_amount(
                        monthly_val,
                        from_currency=vac.currency,
                        to_currency=min_salary_currency,
                        rates_to_kgs=rates_to_kgs,
                    )
                    if converted is not None:
                        if converted < min_salary:
                            continue
                else:
                    if not vac.matches_salary(min_salary, include_no_salary=include_no_salary):
                        continue

            result.append(vac)

        return result

    @staticmethod
    def sort_vacancies(
        vacancies: list[Vacancy],
        sort_by: str = "salary",
        descending: bool = True,
        rates_to_kgs: dict[str, float] | None = None,
    ) -> list[Vacancy]:
        """Сортирует копию списка вакансий по зарплате (с учётом курсов НБКР), должности, компании или площадке."""
        if sort_by == "salary":
            def get_salary_key(vac: Vacancy) -> float:
                avg = vac.average_salary
                if avg is None:
                    # Вакансии без зарплаты всегда отправляем в конец списка
                    return float("-inf") if descending else float("inf")
                if rates_to_kgs:
                    monthly_val = VacancyAnalyzer._monthly_salary_value(vac, prefer_upper=False)
                    kgs_val = ExchangeRateService.convert_to_kgs(monthly_val, vac.currency, rates_to_kgs)
                    if kgs_val is not None:
                        return kgs_val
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
        """
        Рассчитывает общую статистику: зарплаты (раздельно по валютам и периодам
        'monthly'/'yearly' без конвертации), удалёнку, топ навыков и распределение по сайтам.
        """
        total = len(vacancies)
        if total == 0:
            return {
                "total": 0,
                "with_salary": 0,
                "without_salary": 0,
                "primary_currency": "RUB",
                "primary_period": "monthly",
                "min_salary": 0,
                "max_salary": 0,
                "avg_salary": 0,
                "salary_by_currency": {},
                "salary_by_currency_yearly": {},
                "salary_by_currency_hourly": {},
                "salary_groups": [],
                "top_skills": [],
                "remote_count": 0,
                "remote_percent": 0,
                "sources": [],
            }

        with_salary = 0
        remote_count = 0
        monthly_salaries: dict[str, list[float]] = {}
        yearly_salaries: dict[str, list[float]] = {}
        hourly_salaries: dict[str, list[float]] = {}
        skill_counts: dict[str, int] = {}
        source_counts: dict[str, int] = {}

        # Проходим по всем вакансиям за один понятный цикл
        for vac in vacancies:
            if vac.has_salary and vac.average_salary is not None:
                with_salary += 1
                curr = vac.currency
                if vac.salary_period == "yearly":
                    target_bucket = yearly_salaries
                elif vac.salary_period == "hourly":
                    target_bucket = hourly_salaries
                else:
                    target_bucket = monthly_salaries
                if curr not in target_bucket:
                    target_bucket[curr] = []
                target_bucket[curr].append(vac.average_salary)

            if cls._is_remote(vac):
                remote_count += 1

            source_counts[vac.source] = source_counts.get(vac.source, 0) + 1

            for skill in vac.skills:
                skill_counts[skill] = skill_counts.get(skill, 0) + 1

        # Считаем минимум, максимум и среднее отдельно по валюте и периоду (мес./год/час)
        salary_summary_monthly: dict[str, dict[str, Any]] = {}
        salary_summary_yearly: dict[str, dict[str, Any]] = {}
        salary_summary_hourly: dict[str, dict[str, Any]] = {}
        salary_groups: list[dict[str, Any]] = []

        for period_name, raw_bucket, target_summary in (
            ("monthly", monthly_salaries, salary_summary_monthly),
            ("yearly", yearly_salaries, salary_summary_yearly),
            ("hourly", hourly_salaries, salary_summary_hourly),
        ):
            for curr, values in raw_bucket.items():
                summary = CurrencySalaryStats(
                    currency=curr,
                    count=len(values),
                    min_salary=int(min(values)),
                    max_salary=int(max(values)),
                    avg_salary=int(sum(values) / len(values)),
                    period=period_name,
                )
                entry = asdict(summary)
                target_summary[curr] = entry
                salary_groups.append(entry)

        # Основная валюта для сводных карточек: месячный RUB, иначе самая частая месячная/годовая/почасовая
        primary_currency = "RUB"
        primary_period = "monthly"
        primary = salary_summary_monthly.get("RUB")

        if primary is None and salary_summary_monthly:
            best_curr = max(salary_summary_monthly, key=lambda c: salary_summary_monthly[c]["count"])
            primary_currency = best_curr
            primary = salary_summary_monthly[best_curr]
        elif primary is None and salary_summary_yearly:
            best_curr = max(salary_summary_yearly, key=lambda c: salary_summary_yearly[c]["count"])
            primary_currency = best_curr
            primary_period = "yearly"
            primary = salary_summary_yearly[best_curr]
        elif primary is None and salary_summary_hourly:
            best_curr = max(salary_summary_hourly, key=lambda c: salary_summary_hourly[c]["count"])
            primary_currency = best_curr
            primary_period = "hourly"
            primary = salary_summary_hourly[best_curr]

        return {
            "total": total,
            "with_salary": with_salary,
            "without_salary": total - with_salary,
            "primary_currency": primary_currency,
            "primary_period": primary_period,
            "min_salary": primary["min_salary"] if primary else 0,
            "max_salary": primary["max_salary"] if primary else 0,
            "avg_salary": primary["avg_salary"] if primary else 0,
            "salary_by_currency": salary_summary_monthly,
            "salary_by_currency_yearly": salary_summary_yearly,
            "salary_by_currency_hourly": salary_summary_hourly,
            "salary_groups": salary_groups,
            "top_skills": cls._sort_count_pairs(skill_counts)[:10],
            "remote_count": remote_count,
            "remote_percent": round((remote_count / total) * 100),
            "sources": cls._sort_count_pairs(source_counts),
        }
