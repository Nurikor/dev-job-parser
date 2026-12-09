"""Автотесты модели Vacancy (Сценарий 1: создание, Сценарий 3: некорректный ввод)."""

import unittest

from models import Vacancy


class TestVacancyModel(unittest.TestCase):
    """Проверка создания вакансии, инкапсуляции и обработки ошибочных данных."""

    def setUp(self):
        self.vac = Vacancy(
            id_="999",
            title="  Senior   Python\u00a0Developer ",
            company="  Яндекс  ",
            salary_from=200000,
            salary_to=300000,
            currency="rur",
            skills=["Python", "FastAPI", "python", "Docker", "  "],
            location="Москва • Удаленно",
            source="Habr Career",
            link="https://career.habr.com/vacancies/999",
        )

    def test_scenario_1_create_vacancy_and_encapsulation(self):
        """Сценарий 1: корректное создание, нормализация полей и защита списка навыков."""
        self.assertEqual(self.vac.title, "Senior Python Developer")
        self.assertEqual(self.vac.company, "Яндекс")
        self.assertEqual(self.vac.currency, "RUB")
        self.assertEqual(self.vac.skills, ["Python", "FastAPI", "Docker"])
        self.assertTrue(self.vac.has_salary)
        self.assertEqual(self.vac.average_salary, 250000.0)
        self.assertIn("200 000", self.vac.formatted_salary)
        self.assertIn("300 000", self.vac.formatted_salary)

        # Проверка инкапсуляции: изменение полученной копии не меняет объект Vacancy
        external_copy = self.vac.skills
        external_copy.append("PHP")
        self.assertEqual(self.vac.skills, ["Python", "FastAPI", "Docker"])

    def test_scenario_1_salary_swap_and_string_parsing(self):
        """Сценарий 1: разбор строковых зарплат и автоисправление порядка границ."""
        vac = Vacancy(
            id_="10",
            title="Backend Dev",
            company="Acme",
            salary_from="350 000",
            salary_to="200 000",
            currency="$",
            source="HeadHunter",
        )
        self.assertEqual(vac.salary_from, 200000)
        self.assertEqual(vac.salary_to, 350000)
        self.assertEqual(vac.currency, "USD")

    def test_scenario_3_invalid_inputs_raise_value_error(self):
        """Сценарий 3: некорректные входные данные вызывают понятную ошибку ValueError."""
        with self.assertRaises(ValueError):
            Vacancy(id_="1", title="Dev", company="Co", salary_from=-50000, source="HeadHunter")

        with self.assertRaises(ValueError):
            Vacancy(id_="2", title="Dev", company="Co", salary_to="много", source="HeadHunter")

        with self.assertRaises(ValueError):
            Vacancy(id_="3", title="Dev", company="Co", salary_from=True, source="HeadHunter")

        with self.assertRaises(ValueError):
            Vacancy(id_="4", title="Dev", company="Co", source="   ")

        with self.assertRaises(ValueError):
            self.vac.source = ""

        with self.assertRaises(ValueError):
            self.vac.matches_salary(-1000)

    def test_matching_and_dict_serialization(self):
        """Проверка поиска по ключевому слову/зарплате и сериализации to_dict/from_dict."""
        self.assertTrue(self.vac.matches_keyword("python"))
        self.assertTrue(self.vac.matches_keyword("яндекс"))
        self.assertTrue(self.vac.matches_keyword("habr"))
        self.assertFalse(self.vac.matches_keyword("Java"))
        self.assertTrue(self.vac.matches_salary(250000))
        self.assertFalse(self.vac.matches_salary(350000))

        payload = self.vac.to_dict()
        restored = Vacancy.from_dict(payload)
        self.assertEqual(restored.id, self.vac.id)
        self.assertEqual(restored.source, "Habr Career")
        self.assertEqual(restored.average_salary, self.vac.average_salary)
        self.assertEqual(restored.salary_period, "monthly")

    def test_salary_period_validation_and_formatting(self):
        """Проверка периода оплаты (monthly/yearly), валидации и форматирования '/ год'."""
        yearly_vac = Vacancy(
            id_="77",
            title="Remote Engineer",
            company="GlobalCo",
            salary_from=90000,
            salary_to=130000,
            currency="USD",
            source="RemoteOK",
            salary_period="год",
        )
        self.assertEqual(yearly_vac.salary_period, "yearly")
        self.assertIn("/ год", yearly_vac.formatted_salary)
        restored = Vacancy.from_dict(yearly_vac.to_dict())
        self.assertEqual(restored.salary_period, "yearly")

        hourly_vac = Vacancy(
            id_="79",
            title="Remote Mentor",
            company="IAPWE",
            salary_from=50,
            salary_to=75,
            currency="USD",
            source="Remotive",
            salary_period="час",
        )
        self.assertEqual(hourly_vac.salary_period, "hourly")
        self.assertIn("/ час", hourly_vac.formatted_salary)
        self.assertEqual(Vacancy.from_dict(hourly_vac.to_dict()).salary_period, "hourly")

        with self.assertRaises(ValueError):
            Vacancy(id_="78", title="Dev", company="Co", source="HH", salary_period="weekly")


if __name__ == "__main__":
    unittest.main()
