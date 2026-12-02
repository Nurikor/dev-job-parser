"""Автотесты фильтрации, сортировки, аналитики, JSON/CSV хранилища, CLI и API (Сценарии 2–6)."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from analytics import VacancyAnalyzer
from main import build_arg_parser, run_cli_parse
from models import Vacancy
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
        self.assertEqual(from_csv[0].skills, ["Python", "SQL"])
        self.assertEqual(from_csv[0].link, "https://hh.ru/vacancy/1")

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


if __name__ == "__main__":
    unittest.main()
