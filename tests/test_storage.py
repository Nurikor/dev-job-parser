"""Автотесты фильтрации, сортировки, аналитики, JSON/CSV хранилища, CLI и API (Сценарии 2–6)."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from analytics import VacancyAnalyzer
from main import build_arg_parser, run_cli_parse
from models import Vacancy
from rates import ExchangeRateService
from server import process_parse_request, process_professions_request
from storage import DEFAULT_PROFESSIONS, VacancyStorage


class TestSearchFilterSortAndStats(unittest.TestCase):
    """Сценарий 2 (поиск/фильтрация) и Сценарий 4 (обновление/сортировка/статистика)."""

    def setUp(self):
        self.vacancies = [
            Vacancy(
                id_="1",
                title="Junior Python Developer",
                company="Alpha",
                salary_from=80000,
                salary_to=120000,
                currency="RUB",
                skills=["Python", "SQL"],
                location="Москва",
                link="https://hh.ru/vacancy/1",
                source="Habr Career",
            ),
            Vacancy(
                id_="2",
                title="Senior Go Engineer",
                company="Beta",
                salary_from=300000,
                salary_to=400000,
                currency="RUB",
                skills=["Golang", "Docker"],
                location="Удаленно",
                link="https://hh.ru/vacancy/2",
                source="HeadHunter",
            ),
            Vacancy(
                id_="3",
                title="Python Intern",
                company="Gamma",
                salary_from=None,
                salary_to=None,
                currency="RUB",
                skills=["Python"],
                location="Офис",
                link="https://hh.ru/vacancy/3",
                source="HeadHunter",
            ),
            Vacancy(
                id_="4",
                title="Remote Python Dev",
                company="CloudCo",
                salary_from=4000,
                salary_to=6000,
                currency="USD",
                skills=["Python", "Docker"],
                location="Worldwide • Remote",
                link="https://remoteok.com/remote-jobs/4",
                source="RemoteOK",
            ),
        ]

    def test_scenario_2_filter_by_specialty_source_and_salary(self):
        """Сценарий 2: поиск по специальности, площадке, валюте и минимальной зарплате."""
        by_keyword = VacancyAnalyzer.filter_vacancies(self.vacancies, keyword="Python")
        self.assertEqual(len(by_keyword), 3)

        by_source = VacancyAnalyzer.filter_vacancies(self.vacancies, source="HeadHunter")
        self.assertEqual(len(by_source), 2)

        by_salary_with_empty = VacancyAnalyzer.filter_vacancies(
            self.vacancies,
            min_salary=100000,
            include_no_salary=True,
        )
        self.assertEqual([v.id for v in by_salary_with_empty], ["1", "2", "3"])

        by_salary_strict = VacancyAnalyzer.filter_vacancies(
            self.vacancies,
            min_salary=150000,
            include_no_salary=False,
        )
        self.assertEqual([v.id for v in by_salary_strict], ["2"])

        by_currency = VacancyAnalyzer.filter_vacancies(self.vacancies, currency="USD")
        self.assertEqual([v.id for v in by_currency], ["4"])

    def test_scenario_3_filter_rejects_negative_salary(self):
        """Сценарий 3: отрицательная минимальная зарплата в фильтре вызывает ValueError."""
        with self.assertRaises(ValueError):
            VacancyAnalyzer.filter_vacancies(self.vacancies, min_salary=-1000)

    def test_scenario_4_sort_and_multicurrency_analytics(self):
        """Сценарий 4: сортировка по разным полям и расчёт статистики по валютам."""
        desc = VacancyAnalyzer.sort_vacancies(self.vacancies, sort_by="salary", descending=True)
        self.assertEqual(desc[0].id, "2")
        self.assertEqual(desc[-1].id, "3")  # Без зарплаты всегда в конце

        asc = VacancyAnalyzer.sort_vacancies(self.vacancies, sort_by="salary", descending=False)
        self.assertEqual(asc[0].id, "4")
        self.assertEqual(asc[-1].id, "3")

        by_title = VacancyAnalyzer.sort_vacancies(self.vacancies, sort_by="title", descending=False)
        self.assertEqual(by_title[0].title, "Junior Python Developer")

        stats = VacancyAnalyzer.calculate_statistics(self.vacancies)
        self.assertEqual(stats["total"], 4)
        self.assertEqual(stats["with_salary"], 3)
        self.assertEqual(stats["without_salary"], 1)
        self.assertEqual(stats["remote_count"], 2)
        self.assertEqual(stats["remote_percent"], 50)
        self.assertIn("RUB", stats["salary_by_currency"])
        self.assertIn("USD", stats["salary_by_currency"])
        self.assertEqual(stats["top_skills"][0], ("Python", 3))

    def test_scenario_4_monthly_and_yearly_salaries_are_not_mixed(self):
        """Сценарий 4: месячные и годовые USD-зарплаты считаются строго раздельно."""
        mixed = [
            Vacancy(
                id_="m1",
                title="Python Backend",
                company="DevCo",
                salary_from=2000,
                salary_to=4000,
                currency="USD",
                salary_period="monthly",
                source="DevKG",
            ),
            Vacancy(
                id_="y1",
                title="Senior Python",
                company="GlobalCo",
                salary_from=100000,
                salary_to=140000,
                currency="USD",
                salary_period="yearly",
                source="RemoteOK",
            ),
            Vacancy(
                id_="h1",
                title="Python Mentor",
                company="IAPWE",
                salary_from=50,
                salary_to=70,
                currency="USD",
                salary_period="hourly",
                source="Remotive",
            ),
        ]
        stats = VacancyAnalyzer.calculate_statistics(mixed)
        self.assertEqual(stats["salary_by_currency"]["USD"]["avg_salary"], 3000)
        self.assertEqual(stats["salary_by_currency"]["USD"]["period"], "monthly")
        self.assertEqual(stats["salary_by_currency_yearly"]["USD"]["avg_salary"], 120000)
        self.assertEqual(stats["salary_by_currency_yearly"]["USD"]["period"], "yearly")
        self.assertEqual(stats["salary_by_currency_hourly"]["USD"]["avg_salary"], 60)
        self.assertEqual(stats["salary_by_currency_hourly"]["USD"]["period"], "hourly")
        self.assertEqual(len(stats["salary_groups"]), 3)


class TestStorageJsonCsvAndApi(unittest.TestCase):
    """Сценарии 4, 5 и 6: слияние без дублей, сохранение/перезагрузка JSON и CSV, CLI и API."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        base = Path(self.temp_dir.name)
        self.storage = VacancyStorage(
            json_path=base / "vacancies.json",
            csv_path=base / "exported.csv",
            professions_path=base / "professions.json",
        )
        self.sample = [
            Vacancy(
                id_="1",
                title="Python Разработчик",
                company="Тест Тех",
                salary_from=150000,
                salary_to=220000,
                currency="RUB",
                skills=["Python", "SQL"],
                location="Москва • Удаленно",
                link="https://hh.ru/vacancy/1",
                source="HeadHunter",
                date="01.12.2026",
            )
        ]

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_scenario_4_merge_deduplicates_by_normalized_url(self):
        """Сценарий 4: обновление базы без дубликатов по нормализованному URL."""
        incoming = [
            Vacancy("1b", "Дубликат", "Тест", link="HTTPS://HH.RU/vacancy/1/", source="HeadHunter"),
            Vacancy("2", "Go Dev", "Corp", link="https://hh.ru/vacancy/2", source="HeadHunter"),
            Vacancy("3", "Без ссылки A", "Corp", link="", source="Local HTML"),
            Vacancy("4", "Без ссылки B", "Corp", link="", source="Local HTML"),
        ]
        merged, added = self.storage.merge_vacancies(self.sample, incoming)
        self.assertEqual(added, 3)
        self.assertEqual(len(merged), 4)

    def test_scenario_4_cross_site_deduplication_by_title_and_company(self):
        """Сценарий 4: дубликаты одной вакансии с разных сайтов (разные URL) удаляются по (title, company)."""
        incoming = [
            Vacancy(
                id_="habr_555",
                title="Python Разработчик",
                company="ООО Тест Тех",
                link="https://career.habr.com/vacancies/555",
                source="Habr Career",
            ),
            Vacancy(
                id_="habr_556",
                title="Senior Python Разработчик",
                company="Тест Тех",
                link="https://career.habr.com/vacancies/556",
                source="Habr Career",
            ),
        ]
        merged, added = self.storage.merge_vacancies(self.sample, incoming)
        self.assertEqual(added, 1)
        self.assertEqual(len(merged), 2)
        self.assertEqual(merged[1].id, "habr_556")

    def test_scenario_5_save_and_reload_json_and_csv(self):
        """Сценарий 5: сохранение и повторная загрузка данных из JSON и CSV (UTF-8 BOM)."""
        self.assertTrue(self.storage.save_all(self.sample))

        # Повторная загрузка из JSON
        from_json = self.storage.load_json()
        self.assertEqual(len(from_json), 1)
        self.assertEqual(from_json[0].title, "Python Разработчик")
        self.assertEqual(from_json[0].skills, ["Python", "SQL"])

        # Проверка BOM в CSV и повторная загрузка из CSV
        raw_bytes = self.storage.csv_path.read_bytes()
        self.assertTrue(raw_bytes.startswith(b"\xef\xbb\xbf"))

        from_csv = self.storage.load_csv()
        self.assertEqual(len(from_csv), 1)
        self.assertEqual(from_csv[0].title, "Python Разработчик")
        self.assertEqual(from_csv[0].salary_from, 150000)
        self.assertEqual(from_csv[0].salary_to, 220000)
        self.assertEqual(from_csv[0].salary_period, "monthly")
        self.assertEqual(from_csv[0].skills, ["Python", "SQL"])
        self.assertEqual(from_csv[0].link, "https://hh.ru/vacancy/1")

        # Проверка сохранения и восстановления годового периода в CSV
        yearly_sample = [
            Vacancy(
                id_="y10",
                title="Remote Python",
                company="CloudCo",
                salary_from=90000,
                salary_to=120000,
                currency="USD",
                salary_period="yearly",
                source="RemoteOK",
                link="https://remoteok.com/remote-jobs/y10",
            )
        ]
        self.assertTrue(self.storage.export_csv(yearly_sample))
        reloaded_yearly = self.storage.load_csv()
        self.assertEqual(len(reloaded_yearly), 1)
        self.assertEqual(reloaded_yearly[0].salary_period, "yearly")

        # Сценарий 3: повреждённый JSON и отсутствующий CSV обрабатываются без падения
        self.storage.json_path.write_text("{broken json,,,", encoding="utf-8")
        self.assertEqual(self.storage.load_json(), [])
        self.assertEqual(self.storage.load_csv(Path(self.temp_dir.name) / "missing.csv"), [])

    def test_scenario_5_professions_crud_and_empty_recovery(self):
        """Сценарий 5: CRUD профессий и автовосстановление стандартного списка при пустом файле."""
        self.assertEqual(self.storage.load_professions(), DEFAULT_PROFESSIONS)

        updated, added = self.storage.add_profession("Golang")
        self.assertTrue(added)
        self.assertIn("Golang", updated)

        _, dup = self.storage.add_profession("golang")
        self.assertFalse(dup)

        with self.assertRaises(ValueError):
            self.storage.add_profession("   ")

        updated, edited = self.storage.update_profession("Golang", "Go")
        self.assertTrue(edited)
        self.assertIn("Go", updated)

        updated, removed = self.storage.remove_profession("Go")
        self.assertTrue(removed)
        self.assertNotIn("Go", updated)

        # Пустой массив [] и битый JSON должны восстанавливать DEFAULT_PROFESSIONS
        self.storage.professions_path.write_text("[]", encoding="utf-8")
        self.assertEqual(self.storage.load_professions(), DEFAULT_PROFESSIONS)

        self.storage.professions_path.write_text("not-json", encoding="utf-8")
        self.assertEqual(self.storage.load_professions(), DEFAULT_PROFESSIONS)

    def test_scenario_6_cli_parse_and_api_handlers(self):
        """Сценарий 6: пакетный CLI-запуск и валидация REST API-обработчиков."""
        args = build_arg_parser().parse_args(["--parse", "--source", "local", "--query", "Python"])
        self.assertTrue(args.parse)
        self.assertEqual(args.source, "local")

        # Ошибка при некорректном --pages
        self.assertEqual(run_cli_parse(self.storage, source="local", query="Python", pages=0), 1)

        # Корректный офлайн-парсинг через CLI
        self.assertEqual(run_cli_parse(self.storage, source="local", query="Python", pages=1), 0)
        self.assertGreaterEqual(len(self.storage.load_json()), 5)

        # Проверка API профессий: добавление и ошибка на пустое имя
        status, payload = process_professions_request(self.storage, {"action": "add", "name": "Rust"})
        self.assertEqual(status, 200)
        self.assertIn("Rust", payload["professions"])

        status, _ = process_professions_request(self.storage, {"action": "add", "name": "  "})
        self.assertEqual(status, 400)

        # Проверка API парсинга: валидный запрос и ошибочные параметры
        mock_vac = Vacancy(
            id_="99",
            title="Python API Dev",
            company="Corp",
            salary_from=250000,
            salary_to=300000,
            currency="RUB",
            link="https://hh.ru/vacancy/99",
            source="HeadHunter",
        )
        with patch("server.run_parsers", return_value=([mock_vac], [])):
            status, payload = process_parse_request(
                self.storage,
                {"query": "Python", "source": "hh", "pages": 1},
            )
            self.assertEqual(status, 200)
            self.assertEqual(payload["added"], 1)

        status, _ = process_parse_request(self.storage, {"source": "unknown", "pages": 1})
        self.assertEqual(status, 400)

        status, _ = process_parse_request(self.storage, {"source": "hh", "pages": -2})
        self.assertEqual(status, 400)


class TestExchangeRatesAndCrossCurrencySorting(unittest.TestCase):
    """Проверка курсов НБКР, локального кеша с датой, сортировки UZS и деградации фильтра."""

    def test_nbkr_xml_parsing_and_local_cache_with_date(self):
        """Разбор XML НБКР (включая Nominal=10 для UZS), сохранение кеша и чтение офлайн."""
        sample_xml = b"""<?xml version="1.0" encoding="utf-8"?>
        <CurrencyRates Name="Weekly Exchange Rates" Date="10.12.2026">
            <Currency ISOCode="USD"><Nominal>1</Nominal><Value>87,4500</Value></Currency>
            <Currency ISOCode="RUB"><Nominal>1</Nominal><Value>1,0548</Value></Currency>
            <Currency ISOCode="UZS"><Nominal>10</Nominal><Value>0,0725</Value></Currency>
        </CurrencyRates>"""

        rates, rate_date = ExchangeRateService.parse_nbkr_xml(sample_xml)
        self.assertEqual(rate_date, "10.12.2026")
        self.assertAlmostEqual(rates["USD"], 87.45, places=4)
        self.assertAlmostEqual(rates["UZS"], 0.00725, places=5)

        with tempfile.TemporaryDirectory() as tmp:
            cache_file = Path(tmp) / "exchange_rates.json"
            service = ExchangeRateService(cache_path=cache_file)
            with patch.object(service, "_download_xml", side_effect=[sample_xml, sample_xml]):
                live = service.get_rates(allow_network=True, force_refresh=True)
            self.assertTrue(live["available"])
            self.assertEqual(live["status"], "live")
            self.assertEqual(live["rate_date"], "10.12.2026")
            self.assertTrue(bool(live["fetched_at"]))
            self.assertTrue(cache_file.exists())

            # Офлайн-чтение из локального кеша при недоступности сайта НБКР
            offline_service = ExchangeRateService(cache_path=cache_file)
            with patch.object(offline_service, "_download_xml", return_value=None):
                cached = offline_service.get_rates(allow_network=True, force_refresh=True)
            self.assertTrue(cached["available"])
            self.assertEqual(cached["status"], "cached")
            self.assertEqual(cached["rate_date"], "10.12.2026")
            self.assertEqual(cached["fetched_at"], live["fetched_at"])

    def test_uzs_sorting_order_and_filter_fallback_without_rates(self):
        """UZS (15 млн сум) сортируется ниже 420 тыс. RUB и 3000 USD; без курсов фильтр по всем валютам не мешает."""
        rates_to_kgs = {"KGS": 1.0, "RUB": 1.0548, "USD": 87.45, "UZS": 0.00725}
        items = [
            Vacancy("uz1", "Backend Dev", "TashCo", 15000000, 15000000, "UZS", source="HeadHunter"),
            Vacancy("ru1", "Principal Python", "RuCo", 420000, 420000, "RUB", source="Habr Career"),
            Vacancy("us1", "BI Engineer", "UsCo", 3000, 3000, "USD", source="HeadHunter"),
        ]

        # С курсами НБКР: 60$/час (~9600$/мес = 839k KGS) > 420k RUB (~443k KGS) > 3000 USD (~262k KGS) > 15M UZS (~108.7k KGS)
        items_with_hourly = items + [
            Vacancy("hr1", "Remote Mentor", "IAPWE", 50, 70, "USD", salary_period="hourly", source="Remotive"),
        ]
        sorted_items = VacancyAnalyzer.sort_vacancies(
            items_with_hourly,
            sort_by="salary",
            descending=True,
            rates_to_kgs=rates_to_kgs,
        )
        self.assertEqual([v.id for v in sorted_items], ["hr1", "ru1", "us1", "uz1"])

        # С курсами фильтр от 200 000 RUB отсекает 15M UZS (~103k RUB)
        filtered = VacancyAnalyzer.filter_vacancies(
            items,
            min_salary=200000,
            currency="ALL",
            rates_to_kgs=rates_to_kgs,
            min_salary_currency="RUB",
            require_rates_for_all_currencies=True,
        )
        self.assertEqual([v.id for v in filtered], ["ru1", "us1"])

        # При недоступности сайта и кеша (rates_to_kgs=None) мультивалютный фильтр безопасно отключается
        unfiltered = VacancyAnalyzer.filter_vacancies(
            items,
            min_salary=200000,
            currency="ALL",
            rates_to_kgs=None,
            require_rates_for_all_currencies=True,
        )
        self.assertEqual(len(unfiltered), 3)


if __name__ == "__main__":
    unittest.main()
