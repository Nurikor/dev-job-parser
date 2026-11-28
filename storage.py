"""Работа с хранилищем вакансий и списком профессий (JSON, CSV, data.js)."""

import csv
import json
import os
from datetime import datetime
from typing import List, Optional, Tuple
from urllib.parse import urlsplit, urlunsplit

from models import Vacancy, _clean_spaces


DEFAULT_PROFESSIONS = [
    "Python",
    "Backend",
    "Frontend",
    "Data Science",
    "DevOps",
    "QA",
]


class DataManager:
    """Управляет чтением, дедупликацией и экспортом вакансий и профессий."""

    def __init__(
        self,
        json_path: str = "data/vacancies.json",
        csv_path: str = "data/exported_vacancies.csv",
        js_path: str = "web/data.js",
        professions_path: str = "data/professions.json",
    ):
        self.json_path = json_path
        self.csv_path = csv_path
        self.js_path = js_path
        self.professions_path = professions_path

        for path in (self.json_path, self.csv_path, self.js_path, self.professions_path):
            directory = os.path.dirname(path)
            if directory:
                os.makedirs(directory, exist_ok=True)

    @staticmethod
    def normalize_url(url: str) -> str:
        raw = (url or "").strip()
        if not raw:
            return ""
        parts = urlsplit(raw)
        scheme = parts.scheme.lower()
        netloc = parts.netloc.lower()
        path = parts.path.rstrip("/")
        return urlunsplit((scheme, netloc, path, parts.query, ""))

    @classmethod
    def vacancy_key(cls, vacancy: Vacancy) -> str:
        norm_url = cls.normalize_url(vacancy.link)
        if norm_url:
            return f"url:{norm_url}"
        if vacancy.id:
            return f"id:{vacancy.source.lower()}:{vacancy.id}"
        return f"meta:{vacancy.source.lower()}:{vacancy.title.lower()}:{vacancy.company.lower()}"

    @classmethod
    def merge_vacancies(
        cls,
        existing: List[Vacancy],
        incoming: List[Vacancy],
    ) -> Tuple[List[Vacancy], int]:
        """Добавляет новые вакансии без дубликатов по URL. Возвращает (итог, число добавленных)."""
        merged = list(existing)
        seen_keys = {cls.vacancy_key(v) for v in merged}
        added_count = 0

        for vac in incoming:
            key = cls.vacancy_key(vac)
            if key not in seen_keys:
                merged.append(vac)
                seen_keys.add(key)
                added_count += 1

        return merged, added_count

    def save_json(self, vacancies: List[Vacancy], filepath: Optional[str] = None) -> bool:
        target_path = filepath or self.json_path
        try:
            data = [v.to_dict() for v in vacancies]
            with open(target_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            return True
        except (IOError, OSError) as err:
            print(f"[!] Ошибка записи JSON ({target_path}): {err}")
            return False

    def load_json(self, filepath: Optional[str] = None) -> List[Vacancy]:
        target_path = filepath or self.json_path
        if not os.path.exists(target_path):
            return []

        try:
            with open(target_path, "r", encoding="utf-8") as f:
                raw_data = json.load(f)

            if not isinstance(raw_data, list):
                print(f"[!] Некорректный формат {target_path}: ожидался список JSON.")
                return []

            vacancies: List[Vacancy] = []
            for item in raw_data:
                if not isinstance(item, dict):
                    continue
                try:
                    vacancies.append(Vacancy.from_dict(item))
                except ValueError as err:
                    print(f"[!] Пропущена некорректная запись в {target_path}: {err}")
            return vacancies
        except json.JSONDecodeError as err:
            print(f"[!] Повреждённый JSON ({target_path}): {err}")
            return []
        except (IOError, OSError) as err:
            print(f"[!] Ошибка чтения ({target_path}): {err}")
            return []

    def export_csv(self, vacancies: List[Vacancy], filepath: Optional[str] = None) -> bool:
        target_path = filepath or self.csv_path
        if not vacancies:
            return False

        headers = [
            "ID",
            "Название вакансии",
            "Компания",
            "Зарплата от",
            "Зарплата до",
            "Валюта",
            "Средняя зарплата",
            "Отображение зарплаты",
            "Стек навыков",
            "Город / Формат",
            "Источник",
            "Ссылка",
            "Дата публикации",
        ]

        try:
            # utf-8-sig добавляет BOM для корректного открытия кириллицы в Excel
            with open(target_path, "w", encoding="utf-8-sig", newline="") as f:
                writer = csv.writer(f, delimiter=";", quoting=csv.QUOTE_MINIMAL)
                writer.writerow(headers)
                for v in vacancies:
                    writer.writerow([
                        v.id,
                        v.title,
                        v.company,
                        v.salary_from if v.salary_from is not None else "",
                        v.salary_to if v.salary_to is not None else "",
                        v.currency,
                        int(v.average_salary) if v.average_salary is not None else "",
                        v.formatted_salary,
                        ", ".join(v.skills),
                        v.location,
                        v.source,
                        v.link,
                        v.date,
                    ])
            return True
        except (IOError, OSError) as err:
            print(f"[!] Ошибка записи CSV ({target_path}): {err}")
            return False

    def export_to_web_js(
        self,
        vacancies: List[Vacancy],
        filepath: Optional[str] = None,
        professions: Optional[List[str]] = None,
    ) -> bool:
        target_path = filepath or self.js_path
        prof_list = professions if professions is not None else self.load_professions()
        try:
            serialized = [v.to_dict() for v in vacancies]
            now_str = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
            content = (
                f"window.LAST_UPDATED = {json.dumps(now_str, ensure_ascii=False)};\n"
                f"window.PROFESSIONS = {json.dumps(prof_list, ensure_ascii=False, indent=2)};\n"
                f"window.VACANCIES = {json.dumps(serialized, ensure_ascii=False, indent=2)};\n"
            )
            with open(target_path, "w", encoding="utf-8") as f:
                f.write(content)
            return True
        except (IOError, OSError) as err:
            print(f"[!] Ошибка записи JS ({target_path}): {err}")
            return False

    def save_all(self, vacancies: List[Vacancy]) -> bool:
        """Сохраняет вакансии в JSON, CSV (если список не пуст) и web/data.js."""
        ok_json = self.save_json(vacancies)
        ok_csv = self.export_csv(vacancies) if vacancies else True
        ok_js = self.export_to_web_js(vacancies)
        return ok_json and ok_csv and ok_js

    @staticmethod
    def _clean_professions(items: List[str]) -> List[str]:
        cleaned: List[str] = []
        seen = set()
        for item in items:
            if not isinstance(item, str):
                continue
            name = _clean_spaces(item)
            if not name:
                continue
            key = name.lower()
            if key not in seen:
                seen.add(key)
                cleaned.append(name)
        return cleaned

    def load_professions(self, filepath: Optional[str] = None) -> List[str]:
        target_path = filepath or self.professions_path
        if not os.path.exists(target_path):
            defaults = list(DEFAULT_PROFESSIONS)
            self.save_professions(defaults, filepath=target_path)
            return defaults

        try:
            with open(target_path, "r", encoding="utf-8") as f:
                raw_data = json.load(f)
            if not isinstance(raw_data, list):
                print(f"[!] Некорректный формат {target_path}: ожидался список.")
                return list(DEFAULT_PROFESSIONS)
            return self._clean_professions(raw_data)
        except (json.JSONDecodeError, IOError, OSError) as err:
            print(f"[!] Ошибка чтения профессий ({target_path}): {err}")
            return list(DEFAULT_PROFESSIONS)

    def save_professions(self, professions: List[str], filepath: Optional[str] = None) -> List[str]:
        target_path = filepath or self.professions_path
        cleaned = self._clean_professions(professions)
        try:
            with open(target_path, "w", encoding="utf-8") as f:
                json.dump(cleaned, f, ensure_ascii=False, indent=2)
        except (IOError, OSError) as err:
            print(f"[!] Ошибка сохранения профессий ({target_path}): {err}")
        return cleaned

    def add_profession(self, name: str, filepath: Optional[str] = None) -> Tuple[List[str], bool]:
        cleaned_name = _clean_spaces(name)
        if not cleaned_name:
            raise ValueError("Название профессии не может быть пустым")

        professions = self.load_professions(filepath=filepath)
        if any(p.lower() == cleaned_name.lower() for p in professions):
            return professions, False

        professions.append(cleaned_name)
        saved = self.save_professions(professions, filepath=filepath)
        return saved, True

    def remove_profession(self, name: str, filepath: Optional[str] = None) -> Tuple[List[str], bool]:
        target = _clean_spaces(name).lower()
        if not target:
            return self.load_professions(filepath=filepath), False

        professions = self.load_professions(filepath=filepath)
        filtered = [p for p in professions if p.lower() != target]
        if len(filtered) == len(professions):
            return professions, False

        saved = self.save_professions(filtered, filepath=filepath)
        return saved, True

    def update_profession(
        self,
        old_name: str,
        new_name: str,
        filepath: Optional[str] = None,
    ) -> Tuple[List[str], bool]:
        old_key = _clean_spaces(old_name).lower()
        cleaned_new = _clean_spaces(new_name)
        if not cleaned_new:
            raise ValueError("Новое название профессии не может быть пустым")

        professions = self.load_professions(filepath=filepath)
        updated = False
        result: List[str] = []
        for p in professions:
            if p.lower() == old_key and not updated:
                result.append(cleaned_new)
                updated = True
            else:
                result.append(p)

        if not updated:
            return professions, False

        saved = self.save_professions(result, filepath=filepath)
        return saved, True
