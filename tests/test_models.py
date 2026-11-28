import unittest

from models import Vacancy


class TestVacancyModel(unittest.TestCase):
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

    def test_normalization_and_properties(self):
        self.assertEqual(self.vac.title, "Senior Python Developer")
        self.assertEqual(self.vac.company, "Яндекс")
        self.assertEqual(self.vac.currency, "RUB")
        self.assertEqual(self.vac.skills, ["Python", "FastAPI", "Docker"])
        self.assertTrue(self.vac.has_salary)
        self.assertEqual(self.vac.average_salary, 250000.0)
        self.assertIn("200 000", self.vac.formatted_salary)
        self.assertIn("300 000", self.vac.formatted_salary)

    def test_salary_bounds_swap_and_string_parsing(self):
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

    def test_invalid_inputs_raise_value_error(self):
        with self.assertRaises(ValueError):
            Vacancy(id_="1", title="Dev", company="Co", salary_from=-50000, source="HeadHunter")

        with self.assertRaises(ValueError):
            Vacancy(id_="2", title="Dev", company="Co", salary_to="много", source="HeadHunter")

        with self.assertRaises(ValueError):
            Vacancy(id_="3", title="Dev", company="Co", source="   ")

        with self.assertRaises(ValueError):
            self.vac.source = ""

    def test_matching_and_serialization(self):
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


if __name__ == "__main__":
    unittest.main()
