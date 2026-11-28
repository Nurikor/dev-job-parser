import io
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from analytics import VacancyService
from main import build_arg_parser, run_cli_parse
from models import Vacancy
from server import AppRequestHandler
from storage import DEFAULT_PROFESSIONS, DataManager


class TestDataManagerAndStorage(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.json_path = os.path.join(self.temp_dir.name, "vacancies.json")
        self.csv_path = os.path.join(self.temp_dir.name, "vacancies.csv")
        self.js_path = os.path.join(self.temp_dir.name, "data.js")
        self.prof_path = os.path.join(self.temp_dir.name, "professions.json")
        self.manager = DataManager(self.json_path, self.csv_path, self.js_path, self.prof_path)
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
            )
        ]

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_json_save_load_and_corrupted(self):
        self.assertTrue(self.manager.save_json(self.sample))
        loaded = self.manager.load_json()
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0].source, "HeadHunter")

        with open(self.json_path, "w", encoding="utf-8") as f:
            f.write("{broken json,,,")
        self.assertEqual(self.manager.load_json(), [])

    def test_csv_utf8_sig_and_web_js(self):
        self.assertTrue(self.manager.export_csv(self.sample))
        with open(self.csv_path, "rb") as f:
            raw = f.read()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertIn("Python Разработчик", raw.decode("utf-8-sig"))

        self.assertTrue(self.manager.export_to_web_js(self.sample))
        with open(self.js_path, "r", encoding="utf-8") as f:
            js_text = f.read()
        self.assertIn("window.VACANCIES =", js_text)
        self.assertIn("window.PROFESSIONS =", js_text)

    def test_url_deduplication_on_merge(self):
        incoming = [
            Vacancy("1b", "Duplicate", "Test", link="HTTPS://HH.RU/vacancy/1/", source="HeadHunter"),
            Vacancy("2", "Go Dev", "Corp", link="https://hh.ru/vacancy/2", source="HeadHunter"),
            Vacancy("3", "No Link A", "Corp", link="", source="Local HTML"),
            Vacancy("4", "No Link B", "Corp", link="", source="Local HTML"),
        ]
        merged, added = self.manager.merge_vacancies(self.sample, incoming)
        self.assertEqual(added, 3)
        self.assertEqual(len(merged), 4)

    def test_professions_crud_and_validation(self):
        initial = self.manager.load_professions()
        self.assertEqual(initial, DEFAULT_PROFESSIONS)

        updated, added = self.manager.add_profession("Golang")
        self.assertTrue(added)
        self.assertIn("Golang", updated)

        _, dup_added = self.manager.add_profession("golang")
        self.assertFalse(dup_added)

        with self.assertRaises(ValueError):
            self.manager.add_profession("   ")

        updated, edited = self.manager.update_profession("Golang", "Go")
        self.assertTrue(edited)
        self.assertIn("Go", updated)
        self.assertNotIn("Golang", updated)

        updated, removed = self.manager.remove_profession("Go")
        self.assertTrue(removed)
        self.assertNotIn("Go", updated)

        with open(self.prof_path, "w", encoding="utf-8") as f:
            f.write("not json")
        self.assertEqual(self.manager.load_professions(), DEFAULT_PROFESSIONS)


class TestServiceServerAndCLI(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.manager = DataManager(
            json_path=os.path.join(self.temp_dir.name, "vacancies.json"),
            csv_path=os.path.join(self.temp_dir.name, "exported.csv"),
            js_path=os.path.join(self.temp_dir.name, "data.js"),
            professions_path=os.path.join(self.temp_dir.name, "professions.json"),
        )
        self.vacancies = [
            Vacancy("1", "Junior Python", "A", 80000, 100000, "RUB", location="Москва", link="https://example.com/1", source="Habr Career"),
            Vacancy("2", "Senior Go", "B", 300000, 400000, "RUB", location="Удаленно", link="https://example.com/2", source="HeadHunter"),
            Vacancy("3", "Intern", "C", None, None, "RUB", location="Офис", link="https://example.com/3", source="HeadHunter"),
        ]
        self.manager.save_all(self.vacancies)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_vacancy_service_filter_sort_stats(self):
        by_source = VacancyService.filter_vacancies(self.vacancies, source="HeadHunter")
        self.assertEqual(len(by_source), 2)

        sorted_desc = VacancyService.sort_vacancies(self.vacancies, sort_by="salary", descending=True)
        self.assertEqual(sorted_desc[0].id, "2")
        self.assertEqual(sorted_desc[-1].id, "3")

        stats = VacancyService.calculate_statistics(self.vacancies)
        self.assertEqual(stats["total"], 3)
        self.assertEqual(stats["remote_count"], 1)

    def test_cli_args_and_batch_parse(self):
        args = build_arg_parser().parse_args(["--parse", "--source", "local", "--query", "Python"])
        self.assertTrue(args.parse)
        self.assertEqual(args.source, "local")
        self.assertEqual(args.query, "Python")

        code = run_cli_parse(self.manager, source="local", query="Python", pages=1)
        self.assertEqual(code, 0)
        loaded = self.manager.load_json()
        self.assertGreater(len(loaded), 3)

    def _dispatch_http(self, method: str, path: str, body: bytes = b"") -> tuple:
        class _Buffer(io.BytesIO):
            def __init__(self, initial: bytes = b""):
                super().__init__(initial)
                self.captured = b""

            def close(self) -> None:
                self.captured = self.getvalue()
                super().close()

        class _FakeSocket:
            def __init__(self, req_bytes: bytes):
                self._rfile = io.BytesIO(req_bytes)
                self._wfile = _Buffer()

            def makefile(self, mode: str, *args, **kwargs):
                return self._rfile if "r" in mode else self._wfile

            def sendall(self, data: bytes) -> None:
                self._wfile.write(data)

        headers = f"{method} {path} HTTP/1.1\r\nHost: 127.0.0.1\r\n"
        if body:
            headers += f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n"
        raw_request = headers.encode("ascii") + b"\r\n" + body
        sock = _FakeSocket(raw_request)

        AppRequestHandler(
            sock,
            ("127.0.0.1", 50000),
            None,
            storage=self.manager,
            quiet=True,
        )
        raw_response = sock._wfile.captured or sock._wfile.getvalue()
        head, _, resp_body = raw_response.partition(b"\r\n\r\n")
        status_line = head.split(b"\r\n")[0].decode("ascii")
        status_code = int(status_line.split()[1])
        return status_code, resp_body

    def test_http_server_endpoints(self):
        status, body = self._dispatch_http("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"parser-it-job", body)

        status, body = self._dispatch_http("GET", "/api/vacancies")
        self.assertEqual(status, 200)
        vac_payload = json.loads(body.decode("utf-8"))
        self.assertEqual(len(vac_payload["vacancies"]), 3)

        status, body = self._dispatch_http(
            "POST",
            "/api/professions",
            json.dumps({"action": "add", "name": "Rust"}).encode("utf-8"),
        )
        self.assertEqual(status, 200)
        prof_payload = json.loads(body.decode("utf-8"))
        self.assertIn("Rust", prof_payload["professions"])

        mock_vac = Vacancy(
            "99",
            "Python API Dev",
            "Corp",
            250000,
            300000,
            "RUB",
            link="https://hh.ru/vacancy/99",
            source="HeadHunter",
        )
        with patch("server.run_parsers", return_value=([mock_vac], [])):
            status, body = self._dispatch_http(
                "POST",
                "/api/parse",
                json.dumps({"query": "Python", "source": "hh", "pages": 1}).encode("utf-8"),
            )
            self.assertEqual(status, 200)
            parse_payload = json.loads(body.decode("utf-8"))
            self.assertEqual(parse_payload["added"], 1)
            self.assertEqual(parse_payload["total"], 4)

        status, _ = self._dispatch_http("POST", "/api/parse", b"{bad json")
        self.assertEqual(status, 400)

        status, _ = self._dispatch_http("GET", "/api/unknown")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
