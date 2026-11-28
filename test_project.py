"""
Модуль автоматизированного тестирования курсового проекта.
Проверяет корректность работы моделей, регулярных выражений, алгоритмов парсинга,
фильтрации, сортировки и файловых операций.
"""

import os
import unittest
import tempfile
import json

from models import Vacancy
from parsers.base_parser import BaseParser
from parsers.habr_parser import HabrParser
from analytics import VacancyService
from storage import DataManager


class TestVacancyModel(unittest.TestCase):
    """Тестирование класса модели Vacancy."""

    def setUp(self):
        self.vac = Vacancy(
            id_="999",
            title="Senior Python Developer",
            company="Яндекс",
            salary_from=200000,
            salary_to=300000,
            currency="RUB",
            skills=["Python", "FastAPI", "Docker"],
            location="Москва"
        )

    def test_properties(self):
        self.assertTrue(self.vac.has_salary)
        self.assertEqual(self.vac.average_salary, 250000.0)
        self.assertIn("200 000", self.vac.formatted_salary)
        self.assertIn("300 000", self.vac.formatted_salary)

    def test_matches_keyword(self):
        self.assertTrue(self.vac.matches_keyword("python"))
        self.assertTrue(self.vac.matches_keyword("fastapi"))
        self.assertTrue(self.vac.matches_keyword("яндекс"))
        self.assertTrue(self.vac.matches_keyword("москва"))
        self.assertFalse(self.vac.matches_keyword("Java"))

    def test_matches_salary(self):
        # При min_salary = 250000 подходит, так как потолок 300000
        self.assertTrue(self.vac.matches_salary(250000))
        # При min_salary = 350000 не подходит
        self.assertFalse(self.vac.matches_salary(350000))

    def test_serialization(self):
        data = self.vac.to_dict()
        restored = Vacancy.from_dict(data)
        self.assertEqual(self.vac.id, restored.id)
        self.assertEqual(self.vac.title, restored.title)
        self.assertEqual(self.vac.average_salary, restored.average_salary)


class TestSalaryRegexParser(unittest.TestCase):
    """Тестирование разбора зарплат регулярными выражениями (re)."""

    def test_range_rub(self):
        s_from, s_to, curr = BaseParser.parse_salary("от 150 000 до 250 000 руб.")
        self.assertEqual(s_from, 150000)
        self.assertEqual(s_to, 250000)
        self.assertEqual(curr, "RUB")

    def test_dash_range(self):
        s_from, s_to, curr = BaseParser.parse_salary("120 000 - 180 000 ₽")
        self.assertEqual(s_from, 120000)
        self.assertEqual(s_to, 180000)
        self.assertEqual(curr, "RUB")

    def test_only_from(self):
        s_from, s_to, curr = BaseParser.parse_salary("от 100 000 руб.")
        self.assertEqual(s_from, 100000)
        self.assertIsNone(s_to)
        self.assertEqual(curr, "RUB")

    def test_only_to(self):
        s_from, s_to, curr = BaseParser.parse_salary("до 300 000 ₽")
        self.assertIsNone(s_from)
        self.assertEqual(s_to, 300000)
        self.assertEqual(curr, "RUB")

    def test_usd_currency(self):
        s_from, s_to, curr = BaseParser.parse_salary("$2 000 - $3 500")
        self.assertEqual(s_from, 2000)
        self.assertEqual(s_to, 3500)
        self.assertEqual(curr, "USD")

    def test_kgs_currency(self):
        s_from, s_to, curr = BaseParser.parse_salary("от 120 000 сом")
        self.assertEqual(s_from, 120000)
        self.assertIsNone(s_to)
        self.assertEqual(curr, "KGS")

    def test_no_salary(self):
        s_from, s_to, curr = BaseParser.parse_salary("Зарплата не указана")
        self.assertIsNone(s_from)
        self.assertIsNone(s_to)


class TestHabrParser(unittest.TestCase):
    """Тестирование парсинга локального образца HTML."""

    def test_parse_sample_file(self):
        parser = HabrParser()
        vacancies = parser.parse(force_offline=True)
        self.assertGreaterEqual(len(vacancies), 10)

        # Проверяем, что у первой вакансии корректно извлечены поля
        v1 = vacancies[0]
        self.assertTrue(len(v1.title) > 0)
        self.assertTrue(len(v1.company) > 0)
        self.assertTrue(len(v1.skills) > 0)


class TestVacancyService(unittest.TestCase):
    """Тестирование фильтрации и сортировки."""

    def setUp(self):
        self.vacancies = [
            Vacancy("1", "Junior Python Developer", "Company A", salary_from=80000, salary_to=100000),
            Vacancy("2", "Middle Go Developer", "Company B", salary_from=200000, salary_to=250000),
            Vacancy("3", "Senior Python Architect", "Company C", salary_from=300000, salary_to=400000),
            Vacancy("4", "Intern Developer", "Company D", salary_from=None, salary_to=None),
        ]

    def test_filter_by_keyword(self):
        res = VacancyService.filter_vacancies(self.vacancies, keyword="Python")
        self.assertEqual(len(res), 2)
        titles = [v.title for v in res]
        self.assertIn("Junior Python Developer", titles)
        self.assertIn("Senior Python Architect", titles)

    def test_filter_by_min_salary(self):
        # Исключая вакансии без зарплаты
        res = VacancyService.filter_vacancies(self.vacancies, min_salary=200000, include_no_salary=False)
        self.assertEqual(len(res), 2)
        # Включая вакансии без зарплаты
        res_with_none = VacancyService.filter_vacancies(self.vacancies, min_salary=200000, include_no_salary=True)
        self.assertEqual(len(res_with_none), 3)

    def test_sort_by_salary_descending(self):
        sorted_list = VacancyService.sort_vacancies(self.vacancies, sort_by="salary", descending=True)
        self.assertEqual(sorted_list[0].id, "3")  # Senior (350k avg)
        self.assertEqual(sorted_list[1].id, "2")  # Middle (225k avg)
        self.assertEqual(sorted_list[2].id, "1")  # Junior (90k avg)
        self.assertEqual(sorted_list[3].id, "4")  # Без зарплаты в конце


class TestDataManager(unittest.TestCase):
    """Тестирование сохранения/загрузки JSON и экспорта CSV."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.json_path = os.path.join(self.temp_dir.name, "test_vac.json")
        self.csv_path = os.path.join(self.temp_dir.name, "test_vac.csv")
        self.js_path = os.path.join(self.temp_dir.name, "test_data.js")
        self.manager = DataManager(self.json_path, self.csv_path, self.js_path)
        self.sample_vacancies = [
            Vacancy("1", "Python Dev", "Test Corp", 100000, 150000, "RUB", skills=["Python", "SQL"])
        ]

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_json_save_and_load(self):
        self.assertTrue(self.manager.save_json(self.sample_vacancies))
        loaded = self.manager.load_json()
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0].title, "Python Dev")

    def test_csv_export_encoding(self):
        self.assertTrue(self.manager.export_csv(self.sample_vacancies))
        # Проверяем наличие BOM для Excel (utf-8-sig)
        with open(self.csv_path, "rb") as f:
            raw_bytes = f.read(3)
            self.assertEqual(raw_bytes, b"\xef\xbb\xbf")

    def test_js_export(self):
        self.assertTrue(self.manager.export_to_web_js(self.sample_vacancies))
        with open(self.js_path, "r", encoding="utf-8") as f:
            content = f.read()
            self.assertIn("window.VACANCIES =", content)

    def test_corrupted_json_handling(self):
        with open(self.json_path, "w", encoding="utf-8") as f:
            f.write("{invalid json syntax,,")
        loaded = self.manager.load_json()
        self.assertEqual(loaded, [])


if __name__ == "__main__":
    unittest.main()
