"""Автотесты парсеров (Сценарий 1: парсинг 7 площадок, Сценарий 3: битые данные и сбои)."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from parsers import (
    ArbeitnowParser,
    BaseParser,
    DevKGParser,
    HHParser,
    HabrParser,
    LocalHTMLParser,
    RemoteOKParser,
    RemotiveParser,
    run_parsers,
)


class TestBaseAndSalaryParser(unittest.TestCase):
    """Проверка абстракции BaseParser и алгоритма разбора зарплатных строк."""

    def test_scenario_3_base_parser_is_abstract(self):
        """Принцип абстракции: создать экземпляр BaseParser напрямую нельзя."""
        with self.assertRaises(TypeError):
            BaseParser()

    def test_scenario_1_salary_string_formats(self):
        """Сценарий 1: разбор всех основных форматов зарплат и валют."""
        self.assertEqual(BaseParser.parse_salary("от 150 000 до 250 000 руб."), (150000, 250000, "RUB"))
        self.assertEqual(BaseParser.parse_salary("120 000 - 180 000 ₽"), (120000, 180000, "RUB"))
        self.assertEqual(BaseParser.parse_salary("от 100 000 руб."), (100000, None, "RUB"))
        self.assertEqual(BaseParser.parse_salary("до 300 000 ₽"), (None, 300000, "RUB"))
        self.assertEqual(BaseParser.parse_salary("$2 000 - $3 500"), (2000, 3500, "USD"))
        self.assertEqual(BaseParser.parse_salary("$120k - $150k"), (120000, 150000, "USD"))
        self.assertEqual(BaseParser.parse_salary("$3.5k–$5k/month"), (3500, 5000, "USD"))
        self.assertEqual(BaseParser.parse_salary("$35,3k - $52k"), (35300, 52000, "USD"))
        self.assertEqual(BaseParser.parse_salary("от 120 000 сом"), (120000, None, "KGS"))
        self.assertEqual(BaseParser.parse_salary("Зарплата не указана"), (None, None, "RUB"))

    def test_salary_period_detection(self):
        """Определение месячного, годового и почасового периода зарплаты по маркерам и порядку суммы."""
        self.assertEqual(BaseParser.detect_salary_period("$50-$75 /hour", "USD", 50, 75), "hourly")
        self.assertEqual(BaseParser.detect_salary_period("$14 - $20/hour", "USD", 14, 20), "hourly")
        self.assertEqual(BaseParser.detect_salary_period("от 1 500 ₽ в час", "RUB", 1500, None), "hourly")
        self.assertEqual(BaseParser.detect_salary_period("$90k - $120k per year", "USD", 90000, 120000), "yearly")
        self.assertEqual(BaseParser.detect_salary_period("$3 000 per month", "USD", 3000, None), "monthly")
        self.assertEqual(BaseParser.detect_salary_period("от 200 000 ₽", "RUB", 200000, None), "monthly")
        self.assertEqual(BaseParser.detect_salary_period("$110 000", "USD", 110000, None), "yearly")
        self.assertEqual(BaseParser.detect_salary_period("$4 000", "USD", 4000, None), "monthly")
        self.assertEqual(BaseParser.detect_salary_period("$45", "USD", 45, None, default_period="yearly"), "hourly")
        self.assertEqual(BaseParser.detect_salary_period("от 100 $", "USD", 100, None, default_period="monthly"), "monthly")


class TestHtmlParsers(unittest.TestCase):
    """Проверка HTML-парсеров (Habr Career, HeadHunter, Local HTML) и регрессии бага Habr."""

    def test_scenario_1_habr_clean_skills_and_ignore_predicted_salary(self):
        """Сценарий 1 + регрессия бага Habr: компания и рейтинг .link-comp НЕ попадают в навыки."""
        parser = HabrParser()
        html = """
        <div class="vacancy-card">
            <div class="vacancy-card__date"><time>26 ноября</time></div>
            <div class="vacancy-card__company">
                <a class="link-comp" href="/companies/pulsea">Pulsea</a>
                <a class="link-comp">4.85</a>
            </div>
            <div class="vacancy-card__title">
                <a href="/vacancies/1000170506">Python FastAPI Dev</a>
            </div>
            <div class="vacancy-card__salary">
                <div class="predicted-salary">
                    <span class="tooltip">Похожие специалисты получают 292 000 - 425 000 ₽</span>
                </div>
            </div>
            <div class="vacancy-card__skills">
                <a class="link-comp" href="#">Python</a>
                <a class="link-comp" href="#">FastAPI</a>
                <a class="link-comp" href="#">Docker</a>
            </div>
            <div class="vacancy-card__meta">
                <div class="chip-with-icon__text">Middle</div>
                <div class="chip-with-icon__text">Можно удалённо</div>
            </div>
        </div>
        <div class="vacancy-card">
            <div class="vacancy-card__company"><a href="/companies/acme">Acme</a></div>
            <div class="vacancy-card__title"><a href="/vacancies/1000170999">Backend Python</a></div>
            <div class="vacancy-card__salary"><div class="basic-salary">от 150 000 до 220 000 ₽</div></div>
        </div>
        """
        parsed = parser.parse_html(html)
        self.assertEqual(len(parsed), 2)

        first = parsed[0]
        self.assertEqual(first.id, "1000170506")
        self.assertEqual(first.company, "Pulsea")
        self.assertFalse(first.has_salary)
        self.assertEqual(first.skills, ["Python", "FastAPI", "Docker"])
        self.assertNotIn("Pulsea", first.skills)
        self.assertNotIn("4.85", first.skills)
        self.assertEqual(first.location, "Middle • Можно удалённо")

        second = parsed[1]
        self.assertEqual(second.salary_from, 150000)
        self.assertEqual(second.salary_to, 220000)

    def test_scenario_3_habr_broken_html_and_network_error(self):
        """Сценарий 3: пустой/битый/изменённый HTML и сетевой сбой безопасно обрабатываются."""
        parser = HabrParser()
        self.assertEqual(parser.parse_html(""), [])
        self.assertEqual(parser.parse_html("<html><body><div>новая вёрстка без карточек</div></body></html>"), [])
        self.assertIsNotNone(parser.last_error)

        with patch.object(parser, "fetch_html", return_value=None):
            self.assertEqual(parser.parse(query="Python", pages=2), [])

    def test_scenario_3_hh_changed_html_and_vpn_notice(self):
        """Сценарий 3: при изменённой HTML-структуре или VPN-странице HH фиксирует ошибку без падения."""
        parser = HHParser()
        self.assertEqual(parser.parse_html("<html><body><h1>Новая верстка</h1></body></html>"), [])
        self.assertIsNotNone(parser.last_error)

        self.assertEqual(parser.parse_html("<html><body><h1>VPN мешает работе сайта</h1></body></html>"), [])
        self.assertIn("VPN", parser.last_error or "")

    def test_scenario_1_hh_ssr_and_html_fallback(self):
        """Сценарий 1: парсинг HeadHunter (SSR-состояние и резервные HTML-карточки)."""
        parser = HHParser()
        self.assertEqual(parser.parse_html(""), [])

        ssr_html = """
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
                        "@isAdv": true
                    }
                ]
            }
        }</template>
        </body></html>
        """
        vacancies = parser.parse_html(ssr_html)
        self.assertEqual(len(vacancies), 1)
        vac = vacancies[0]
        self.assertEqual(vac.id, "hh_139885419")
        self.assertEqual(vac.source, "HeadHunter")
        self.assertEqual(vac.currency, "RUB")
        self.assertEqual(vac.salary_from, 200000)
        self.assertIn("Удаленно", vac.location)
        self.assertIn("FastAPI", vac.skills)
        self.assertEqual(vac.date, "26.11.2026")

        fallback_html = """
        <div data-qa="vacancy-serp__vacancy">
            <a data-qa="serp-item__title" href="https://hh.ru/vacancy/555?from=test">Python Backend</a>
            <span data-qa="vacancy-serp__vacancy-employer">CloudTech</span>
            <span data-qa="vacancy-serp__vacancy-compensation">от 180 000 ₽</span>
            <span data-qa="vacancy-serp__vacancy-address">Казань</span>
        </div>
        """
        fallback_items = parser.parse_html(fallback_html)
        self.assertEqual(len(fallback_items), 1)
        self.assertEqual(fallback_items[0].id, "hh_555")
        self.assertEqual(fallback_items[0].salary_from, 180000)

    def test_scenario_1_and_3_local_html_parser(self):
        """Сценарии 1 и 3: офлайн-парсинг sample_page.html и обработка отсутствующего файла."""
        parser = LocalHTMLParser()
        vacancies = parser.parse(query="Python")
        self.assertGreaterEqual(len(vacancies), 5)
        self.assertTrue(all(v.source == "Local HTML" for v in vacancies))

        missing_path = Path(tempfile.gettempdir()) / "non_existent_vacancies_99999.html"
        missing_parser = LocalHTMLParser(file_path=missing_path)
        self.assertEqual(missing_parser.parse(), [])
        self.assertIsNotNone(missing_parser.last_error)


class TestApiParsersAndRegistry(unittest.TestCase):
    """Проверка JSON API-парсеров и полиморфного запуска run_parsers()."""

    def test_scenario_1_api_parsers_devkg_remoteok_remotive_arbeitnow(self):
        """Сценарий 1: разбор ответов API площадок DevKG, RemoteOK, Remotive и Arbeitnow."""
        devkg = DevKGParser()
        dev_items = devkg.parse_api_response({
            "result": {
                "items": [
                    {
                        "id": 32220,
                        "position": "Python Backend Developer",
                        "description": "FastAPI, PostgreSQL, Docker",
                        "type": "REMOTE",
                        "priceFrom": 80000,
                        "priceTo": 140000,
                        "currency": "KGS",
                        "city": "Бишкек",
                        "archived": False,
                        "company": {"name": "Mad Devs"},
                        "path": "/jumush-python-32220",
                    },
                    {
                        "id": 32221,
                        "position": "UI Designer",
                        "type": "OFFICE",
                        "archived": False,
                        "company": {"name": "Studio"},
                    },
                ]
            }
        }, query="Python")
        self.assertEqual(len(dev_items), 1)
        self.assertEqual(dev_items[0].currency, "KGS")
        self.assertIn("Удаленно", dev_items[0].location)

        rok = RemoteOKParser()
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
        self.assertEqual(rok_items[0].salary_period, "yearly")

        # Аномальные значения RemoteOK ($1 и $4 000 000) должны отбрасываться
        rok_anomaly = rok.parse_api_response([
            {
                "id": "8802",
                "position": "Python Dev",
                "company": "TestCo",
                "salary_min": 1,
                "salary_max": 4000000,
                "tags": ["python"],
            }
        ], query="Python")
        self.assertEqual(len(rok_anomaly), 1)
        self.assertFalse(rok_anomaly[0].has_salary)

        rem = RemotiveParser()
        rem_items = rem.parse_api_response({
            "jobs": [{
                "id": 101,
                "title": "Python Data Engineer",
                "company_name": "DataLab",
                "salary": "90k - 120k",
                "tags": ["python", "sql"],
                "candidate_required_location": "Worldwide",
                "url": "https://remotive.com/remote-jobs/101",
                "publication_date": "2026-11-25T10:00:00",
            }]
        }, query="Python")
        self.assertEqual(len(rem_items), 1)
        self.assertEqual(rem_items[0].currency, "USD")
        self.assertEqual(rem_items[0].salary_from, 90000)

        arb = ArbeitnowParser()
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
        self.assertIn("Remote", arb_items[0].location)

    def test_scenario_3_unknown_source_returns_error(self):
        """Сценарий 3: передача неизвестного источника корректно возвращает ошибку."""
        items, errors = run_parsers(source="unknown_site", query="Python")
        self.assertEqual(items, [])
        self.assertEqual(len(errors), 1)

    def test_scenario_3_run_parsers_isolates_site_failures(self):
        """Сценарий 3: недоступность части сайтов не прерывает сбор с остальных площадок."""
        import requests

        with patch.object(HabrParser, "parse", side_effect=requests.exceptions.Timeout("timeout")):
            with patch.object(HHParser, "parse", return_value=[]):
                with patch.object(DevKGParser, "parse", side_effect=requests.exceptions.ConnectionError("down")):
                    with patch.object(RemoteOKParser, "parse", return_value=[]):
                        with patch.object(RemotiveParser, "parse", return_value=[]):
                            with patch.object(ArbeitnowParser, "parse", return_value=[]):
                                items, errors = run_parsers(source="all", query="Python", pages=1)
        self.assertEqual(items, [])
        self.assertEqual(len(errors), 2)


if __name__ == "__main__":
    unittest.main()
