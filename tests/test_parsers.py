import os
import tempfile
import unittest
from unittest.mock import patch

from parsers import (
    ArbeitnowParser,
    DevKGParser,
    HHParser,
    HabrParser,
    LocalHTMLParser,
    RemoteOKParser,
    RemotiveParser,
    run_parsers,
)
from parsers.base_parser import BaseParser


class TestSalaryRegexParser(unittest.TestCase):
    def test_salary_formats(self):
        self.assertEqual(BaseParser.parse_salary("от 150 000 до 250 000 руб."), (150000, 250000, "RUB"))
        self.assertEqual(BaseParser.parse_salary("120 000 - 180 000 ₽"), (120000, 180000, "RUB"))
        self.assertEqual(BaseParser.parse_salary("от 100 000 руб."), (100000, None, "RUB"))
        self.assertEqual(BaseParser.parse_salary("до 300 000 ₽"), (None, 300000, "RUB"))
        self.assertEqual(BaseParser.parse_salary("$2 000 - $3 500"), (2000, 3500, "USD"))
        self.assertEqual(BaseParser.parse_salary("$120k - $150k"), (120000, 150000, "USD"))
        self.assertEqual(BaseParser.parse_salary("от 120 000 сом"), (120000, None, "KGS"))
        self.assertEqual(BaseParser.parse_salary("Зарплата не указана"), (None, None, "RUB"))


class TestHabrAndLocalParsers(unittest.TestCase):
    def test_habr_ignores_predicted_salary_and_parses_new_company_markup(self):
        parser = HabrParser()
        html = """
        <div class="vacancy-card">
            <div class="vacancy-card__date"><time class="basic-date">26 ноября</time></div>
            <div class="vacancy-card__company"><a class="link-comp" href="/companies/pulsea">Pulsea</a><div class="vacancy-card__company-rating">4.85</div></div>
            <div class="vacancy-card__title"><a class="vacancy-card__title-link" href="/vacancies/1000170506">Python FastAPI Dev</a></div>
            <div class="vacancy-card__salary">
                <div class="predicted-salary">
                    <h4 class="predicted-salary__title">Зарплата не указана</h4>
                    <span class="tooltip">Похожие специалисты получают 292 000 - 425 000 ₽</span>
                </div>
            </div>
            <div class="vacancy-card__meta">
                <div class="vacancy-meta">
                    <div class="basic-chip"><div class="chip-with-icon__text">Middle</div></div>
                    <div class="basic-chip"><div class="chip-with-icon__text">Можно удалённо</div></div>
                </div>
            </div>
        </div>
        <div class="vacancy-card">
            <div class="vacancy-card__company"><a href="/companies/acme">Acme</a></div>
            <div class="vacancy-card__title"><a href="/vacancies/1000170999">Backend Python</a></div>
            <div class="vacancy-card__salary"><div class="basic-salary">от 150 000 до 220 000 ₽</div></div>
        </div>
        """
        parsed = parser.parse_html_content(html)
        self.assertEqual(len(parsed), 2)

        self.assertEqual(parsed[0].id, "1000170506")
        self.assertEqual(parsed[0].company, "Pulsea")
        self.assertFalse(parsed[0].has_salary)
        self.assertEqual(parsed[0].formatted_salary, "Зарплата не указана")
        self.assertEqual(parsed[0].location, "Middle • Можно удалённо")

        self.assertEqual(parsed[1].id, "1000170999")
        self.assertEqual(parsed[1].salary_from, 150000)
        self.assertEqual(parsed[1].salary_to, 220000)

    def test_habr_broken_markup_and_empty_html(self):
        parser = HabrParser()
        self.assertEqual(parser.parse_html_content(""), [])
        self.assertEqual(parser.parse_html_content("<html><body><div>broken</div></body></html>"), [])

        broken_cards = """
        <article class="vacancy-card" data-id="broken-1">
            <div>нет заголовка</div>
        </article>
        <article class="vacancy-card" data-id="ok-2">
            <div class="vacancy-card__title"><a href="/vacancies/ok-2">Python Engineer</a></div>
            <div class="vacancy-card__company-title">TestLab</div>
            <div class="vacancy-card__salary"><div class="basic-salary">от 180 000 руб.</div></div>
        </article>
        """
        parsed = parser.parse_html_content(broken_cards)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0].title, "Python Engineer")
        self.assertEqual(parsed[0].source, "Habr Career")
        self.assertEqual(parsed[0].salary_from, 180000)

    def test_habr_network_failure_returns_empty_list(self):
        parser = HabrParser()
        with patch.object(parser, "fetch_html", return_value=None):
            result = parser.parse(query="Python", pages=2)
        self.assertEqual(result, [])

    def test_local_html_parser_sample_and_missing_file(self):
        parser = LocalHTMLParser()
        vacancies = parser.parse(query="Python")
        self.assertGreaterEqual(len(vacancies), 5)
        self.assertTrue(all(v.source == "Local HTML" for v in vacancies))

        missing_parser = LocalHTMLParser(file_path=os.path.join(tempfile.gettempdir(), "no_such_page_12345.html"))
        self.assertEqual(missing_parser.parse(), [])
        self.assertIsNotNone(missing_parser.last_error)


class TestHHAndDevKGAndInternationalParsers(unittest.TestCase):
    def test_hh_web_ssr_initial_state_parsing(self):
        parser = HHParser()
        self.assertEqual(parser.parse_web_html(""), [])
        html = """
        <html><body>
        <template id="HH-Lux-InitialState">{
            "vacancySearchResult": {
                "vacancies": [
                    {
                        "vacancyId": 139885419,
                        "name": "Python-разработчик (FastAPI)",
                        "company": {"visibleName": "Selectel"},
                        "compensation": {"from": 200000, "to": 300000, "currencyCode": "RUR"},
                        "area": {"name": "Москва"},
                        "workFormats": [{"workFormatsElement": ["REMOTE"]}],
                        "links": {"desktop": "https://hh.ru/vacancy/139885419"},
                        "publicationTime": {"$": "2026-11-26T12:00:00+03:00"}
                    },
                    {
                        "vacancyId": 139885420,
                        "name": "Рекламная вакансия",
                        "@isAdv": true,
                        "compensation": {"noCompensation": {}}
                    }
                ]
            }
        }</template>
        </body></html>
        """
        vacancies = parser.parse_web_html(html)
        self.assertEqual(len(vacancies), 1)
        vac = vacancies[0]
        self.assertEqual(vac.id, "hh_139885419")
        self.assertEqual(vac.source, "HeadHunter")
        self.assertEqual(vac.company, "Selectel")
        self.assertEqual(vac.currency, "RUB")
        self.assertEqual(vac.salary_from, 200000)
        self.assertIn("Удаленно", vac.location)
        self.assertIn("FastAPI", vac.skills)
        self.assertEqual(vac.date, "26.11.2026")

    def test_hh_api_response_valid_and_empty(self):
        parser = HHParser()
        self.assertEqual(parser.parse_api_response(None), [])
        self.assertEqual(parser.parse_api_response({"items": []}), [])
        with patch.object(parser, "fetch_html", return_value=None):
            self.assertEqual(parser.parse(query="Python"), [])

    def test_devkg_api_response_and_filtering(self):
        parser = DevKGParser()
        self.assertEqual(parser.parse_api_response(None), [])
        sample = {
            "success": True,
            "result": {
                "meta": {"total": 2, "page": 1, "limit": 20, "pages": 1},
                "items": [
                    {
                        "id": 32220,
                        "position": "Python Backend Developer",
                        "specialization": "backend-developer",
                        "description": "FastAPI, PostgreSQL, Docker",
                        "requirements": ["Опыт с Python от 1 года"],
                        "type": "REMOTE",
                        "priceFrom": 80000,
                        "priceTo": 140000,
                        "currency": "KGS",
                        "city": "Бишкек",
                        "tags": [],
                        "publishedAt": "2026-11-28T03:09:39.388Z",
                        "archived": False,
                        "company": {"name": "Mad Devs"},
                        "path": "/jumush-python-backend-32220",
                    },
                    {
                        "id": 32221,
                        "position": "UI/UX Designer",
                        "specialization": "designer",
                        "description": "Figma",
                        "type": "OFFICE",
                        "priceFrom": 0,
                        "priceTo": 0,
                        "currency": "USD",
                        "city": "Бишкек",
                        "archived": False,
                        "company": {"name": "Studio"},
                        "path": "/jumush-ui-32221",
                    },
                ],
            },
        }
        vacs = parser.parse_api_response(sample, query="Python")
        self.assertEqual(len(vacs), 1)
        self.assertEqual(vacs[0].source, "DevKG")
        self.assertEqual(vacs[0].currency, "KGS")
        self.assertIn("Удаленно", vacs[0].location)
        self.assertEqual(vacs[0].link, "https://devkg.com/jumush-python-backend-32220")

    def test_remoteok_remotive_and_arbeitnow(self):
        rok = RemoteOKParser()
        self.assertEqual(rok.parse_api_response(None), [])
        rok_items = rok.parse_api_response([
            {"legal": "Notice"},
            {
                "id": "8801",
                "position": "Senior Python Engineer",
                "company": "CloudCo",
                "salary_min": 90000,
                "salary_max": 130000,
                "tags": ["python", "docker"],
                "location": "Europe",
                "url": "https://remoteok.com/remote-jobs/8801",
                "date": "2026-11-20T09:00:00+00:00",
            },
        ], query="Python")
        self.assertEqual(len(rok_items), 1)
        self.assertEqual(rok_items[0].source, "RemoteOK")

        rem = RemotiveParser()
        self.assertEqual(rem.parse_api_response(None), [])
        rem_items = rem.parse_api_response({
            "jobs": [{
                "id": 101,
                "title": "Python Data Engineer",
                "company_name": "DataLab",
                "salary": "$90k - $120k",
                "tags": ["python", "sql"],
                "candidate_required_location": "Worldwide",
                "url": "https://remotive.com/remote-jobs/101",
                "publication_date": "2026-11-25T10:00:00",
            }]
        }, query="Python")
        self.assertEqual(len(rem_items), 1)
        self.assertEqual(rem_items[0].source, "Remotive")
        self.assertEqual(rem_items[0].salary_from, 90000)

        arb = ArbeitnowParser()
        self.assertEqual(arb.parse_api_response(None), [])
        arb_items = arb.parse_api_response({
            "data": [{
                "slug": "python-berlin-1",
                "title": "Python Backend Developer",
                "company_name": "FinTech GmbH",
                "description": "FastAPI and Docker",
                "remote": True,
                "tags": ["Python"],
                "location": "Berlin",
                "url": "https://www.arbeitnow.com/jobs/python-berlin-1",
                "created_at": 1795851925,
            }]
        }, query="Python")
        self.assertEqual(len(arb_items), 1)
        self.assertEqual(arb_items[0].source, "Arbeitnow")
        self.assertIn("Remote", arb_items[0].location)

    def test_run_parsers_unknown_source(self):
        items, errors = run_parsers(source="unknown_board", query="Python")
        self.assertEqual(items, [])
        self.assertEqual(len(errors), 1)


if __name__ == "__main__":
    unittest.main()
