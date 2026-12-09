"""Хранилище вакансий и списка профессий (JSON и CSV)."""

import csv
import json
import re
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from models import Vacancy, clean_text


# Список профессий по умолчанию (создаётся автоматически, если файл пуст или отсутствует)
DEFAULT_PROFESSIONS = [
    "Python",
    "Backend",
    "Frontend",
    "Data Science",
    "DevOps",
    "QA",
]

# Заголовки столбцов для экспорта и повторной загрузки CSV
CSV_HEADERS = [
    "ID",
    "Название вакансии",
    "Компания",
    "Зарплата от",
    "Зарплата до",
    "Валюта",
    "Период зарплаты",
    "Средняя зарплата",
    "Отображение зарплаты",
    "Стек навыков",
    "Город / Формат",
    "Источник",
    "Ссылка",
    "Дата публикации",
]

# Организационно-правовые формы, игнорируемые при кросс-сайтовом сравнении компаний
COMPANY_LEGAL_RE = re.compile(
    r"\b(?:ооо|зао|оао|пао|ао|осоо|ип|inc|llc|ltd|gmbh|corp|co)\b",
    re.IGNORECASE,
)


class VacancyStorage:
    """
    Класс отвечает за сохранение, повторную загрузку и экспорт данных.

    Принцип ООП — ИНКАПСУЛЯЦИЯ:
    работа с файловой системой (JSON, CSV, professions.json) и дедупликация
    скрыты внутри одного класса с понятным интерфейсом.
    """

    def __init__(
        self,
        json_path: str | Path = "data/vacancies.json",
        csv_path: str | Path = "data/exported_vacancies.csv",
        professions_path: str | Path = "data/professions.json",
    ):
        self.json_path = Path(json_path)
        self.csv_path = Path(csv_path)
        self.professions_path = Path(professions_path)

        # Создаём папки для файлов данных, если их ещё нет
        for path in (self.json_path, self.csv_path, self.professions_path):
            path.parent.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def normalize_url(url: str) -> str:
        """Приводит ссылку к единому виду для точного поиска дубликатов."""
        raw = (url or "").strip()
        if not raw:
            return ""
        parts = urlsplit(raw)
        scheme = parts.scheme.lower()
        netloc = parts.netloc.lower()
        path = parts.path.rstrip("/")
        return urlunsplit((scheme, netloc, path, parts.query, ""))

    @classmethod
    def _normalize_entity(cls, text: str, strip_legal: bool = False) -> str:
        """Нормализует название должности или компании для кросс-сайтовой дедупликации."""
        cleaned = clean_text(text).lower().replace("ё", "е")
        if strip_legal:
            cleaned = COMPANY_LEGAL_RE.sub(" ", cleaned)
        cleaned = re.sub(r"[^a-zа-я0-9+#]+", " ", cleaned)
        return re.sub(r"\s+", " ", cleaned).strip()

    @classmethod
    def content_signature(cls, vacancy: Vacancy) -> str:
        """
        Формирует кросс-сайтовый ключ дубликата по нормализованной паре (должность + компания).
        Позволяет находить одну и ту же вакансию, размещённую на разных сайтах с разными URL.
        """
        title_norm = cls._normalize_entity(vacancy.title)
        company_norm = cls._normalize_entity(vacancy.company, strip_legal=True)
        if not title_norm or title_norm == "без названия":
            return ""
        if not company_norm or company_norm == "компания не указана":
            return ""
        return f"sig:{title_norm}|{company_norm}"

    @classmethod
    def vacancy_key(cls, vacancy: Vacancy) -> str:
        """Формирует уникальный ключ вакансии (в приоритете — нормализованный URL)."""
        norm_url = cls.normalize_url(vacancy.link)
        if norm_url:
            return f"url:{norm_url}"
        if vacancy.id:
            return f"id:{vacancy.source.lower()}:{vacancy.id}"
        return f"meta:{vacancy.source.lower()}:{vacancy.title.lower()}:{vacancy.company.lower()}"

    @classmethod
    def merge_vacancies(
        cls,
        existing: list[Vacancy],
        incoming: list[Vacancy],
    ) -> tuple[list[Vacancy], int]:
        """
        Объединяет старые и новые вакансии без дубликатов за O(n + m).
        Двухэтапная проверка:
        1) по нормализованному URL (или source+id при отсутствии ссылки);
        2) по кросс-сайтовой сигнатуре (нормализованные должность + компания).
        Возвращает (итоговый список, количество добавленных).
        """
        merged = list(existing)
        seen_keys: set[str] = set()
        seen_signatures: set[str] = set()
        for vac in merged:
            seen_keys.add(cls.vacancy_key(vac))
            sig = cls.content_signature(vac)
            if sig:
                seen_signatures.add(sig)

        added_count = 0
        for vac in incoming:
            key = cls.vacancy_key(vac)
            sig = cls.content_signature(vac)
            if key in seen_keys:
                continue
            if sig and sig in seen_signatures:
                continue

            merged.append(vac)
            seen_keys.add(key)
            if sig:
                seen_signatures.add(sig)
            added_count += 1

        return merged, added_count

    def save_json(self, vacancies: list[Vacancy], filepath: str | Path | None = None) -> bool:
        """Сохраняет список вакансий в JSON-файл в кодировке UTF-8."""
        target = Path(filepath) if filepath else self.json_path
        target.parent.mkdir(parents=True, exist_ok=True)

        try:
            payload = []
            for vac in vacancies:
                payload.append(vac.to_dict())

            with target.open("w", encoding="utf-8") as file:
                json.dump(payload, file, ensure_ascii=False, indent=2)
            return True
        except OSError as err:
            print(f"[!] Ошибка записи JSON ({target}): {err}")
            return False

    def load_json(self, filepath: str | Path | None = None) -> list[Vacancy]:
        """Загружает вакансии из JSON-файла. При ошибке возвращает пустой список."""
        target = Path(filepath) if filepath else self.json_path
        if not target.exists():
            return []

        try:
            with target.open("r", encoding="utf-8") as file:
                raw_data = json.load(file)
        except json.JSONDecodeError as err:
            print(f"[!] Повреждённый JSON-файл ({target}): {err}")
            return []
        except OSError as err:
            print(f"[!] Ошибка чтения JSON ({target}): {err}")
            return []

        if not isinstance(raw_data, list):
            print(f"[!] Некорректная структура {target}: ожидался JSON-список.")
            return []

        vacancies: list[Vacancy] = []
        for item in raw_data:
            if not isinstance(item, dict):
                continue
            try:
                vacancies.append(Vacancy.from_dict(item))
            except ValueError as err:
                print(f"[!] Пропущена некорректная запись в {target}: {err}")

        return vacancies

    def export_csv(self, vacancies: list[Vacancy], filepath: str | Path | None = None) -> bool:
        """Экспортирует вакансии в CSV (разделитель ';', UTF-8 с BOM для Excel)."""
        target = Path(filepath) if filepath else self.csv_path
        target.parent.mkdir(parents=True, exist_ok=True)

        try:
            # Кодировка utf-8-sig добавляет BOM, чтобы Excel корректно читал кириллицу
            with target.open("w", encoding="utf-8-sig", newline="") as file:
                writer = csv.writer(file, delimiter=";", quoting=csv.QUOTE_MINIMAL)
                writer.writerow(CSV_HEADERS)
                for vac in vacancies:
                    avg_text = int(vac.average_salary) if vac.average_salary is not None else ""
                    if vac.salary_period == "yearly":
                        period_label = "год"
                    elif vac.salary_period == "hourly":
                        period_label = "час"
                    else:
                        period_label = "мес."
                    writer.writerow([
                        vac.id,
                        vac.title,
                        vac.company,
                        vac.salary_from if vac.salary_from is not None else "",
                        vac.salary_to if vac.salary_to is not None else "",
                        vac.currency,
                        period_label if vac.has_salary else "",
                        avg_text,
                        vac.formatted_salary,
                        ", ".join(vac.skills),
                        vac.location,
                        vac.source,
                        vac.link,
                        vac.date,
                    ])
            return True
        except OSError as err:
            print(f"[!] Ошибка записи CSV ({target}): {err}")
            return False

    def load_csv(self, filepath: str | Path | None = None) -> list[Vacancy]:
        """Повторно загружает вакансии из CSV-файла, созданного методом export_csv()."""
        target = Path(filepath) if filepath else self.csv_path
        if not target.exists():
            print(f"[!] CSV-файл не найден: {target}")
            return []

        vacancies: list[Vacancy] = []
        try:
            with target.open("r", encoding="utf-8-sig", newline="") as file:
                reader = csv.DictReader(file, delimiter=";")
                for row_num, row in enumerate(reader, start=2):
                    if not row:
                        continue
                    try:
                        vac = Vacancy(
                            id_=row.get("ID", ""),
                            title=row.get("Название вакансии", ""),
                            company=row.get("Компания", ""),
                            salary_from=row.get("Зарплата от") or None,
                            salary_to=row.get("Зарплата до") or None,
                            currency=row.get("Валюта") or "RUB",
                            salary_period=row.get("Период зарплаты") or "monthly",
                            salary_text=row.get("Отображение зарплаты") or "Зарплата не указана",
                            skills=row.get("Стек навыков", ""),
                            location=row.get("Город / Формат") or "Не указано",
                            source=row.get("Источник") or "CSV",
                            link=row.get("Ссылка", ""),
                            date=row.get("Дата публикации", ""),
                        )
                        vacancies.append(vac)
                    except ValueError as err:
                        print(f"[!] Пропущена некорректная строка #{row_num} в {target}: {err}")
        except OSError as err:
            print(f"[!] Ошибка чтения CSV ({target}): {err}")
            return []

        return vacancies

    def save_all(self, vacancies: list[Vacancy]) -> bool:
        """Сохраняет актуальный список вакансий в JSON и CSV."""
        ok_json = self.save_json(vacancies)
        ok_csv = self.export_csv(vacancies)
        return ok_json and ok_csv

    @staticmethod
    def _clean_professions(items: list[str]) -> list[str]:
        """Удаляет пустые строки и дубликаты из списка профессий."""
        cleaned: list[str] = []
        seen: set[str] = set()
        for item in items:
            if not isinstance(item, str):
                continue
            name = clean_text(item)
            if not name:
                continue
            key = name.lower()
            if key not in seen:
                seen.add(key)
                cleaned.append(name)
        return cleaned

    def load_professions(self, filepath: str | Path | None = None) -> list[str]:
        """Загружает список профессий. Если файл отсутствует, пуст или повреждён — возвращает стандартный."""
        target = Path(filepath) if filepath else self.professions_path
        if not target.exists():
            defaults = list(DEFAULT_PROFESSIONS)
            self.save_professions(defaults, filepath=target)
            return defaults

        try:
            with target.open("r", encoding="utf-8") as file:
                raw_data = json.load(file)
        except (json.JSONDecodeError, OSError) as err:
            print(f"[!] Ошибка чтения списка профессий ({target}): {err}")
            return list(DEFAULT_PROFESSIONS)

        if not isinstance(raw_data, list):
            print(f"[!] Некорректный формат {target}: ожидался список.")
            return list(DEFAULT_PROFESSIONS)

        cleaned = self._clean_professions(raw_data)
        if not cleaned:
            defaults = list(DEFAULT_PROFESSIONS)
            self.save_professions(defaults, filepath=target)
            return defaults

        return cleaned

    def save_professions(
        self,
        professions: list[str],
        filepath: str | Path | None = None,
    ) -> list[str]:
        """Сохраняет очищенный список профессий в JSON."""
        target = Path(filepath) if filepath else self.professions_path
        target.parent.mkdir(parents=True, exist_ok=True)
        cleaned = self._clean_professions(professions)

        try:
            with target.open("w", encoding="utf-8") as file:
                json.dump(cleaned, file, ensure_ascii=False, indent=2)
        except OSError as err:
            print(f"[!] Ошибка сохранения списка профессий ({target}): {err}")

        return cleaned

    def add_profession(
        self,
        name: str,
        filepath: str | Path | None = None,
    ) -> tuple[list[str], bool]:
        """Добавляет новую профессию в список, если её ещё нет."""
        cleaned_name = clean_text(name)
        if not cleaned_name:
            raise ValueError("Название профессии не может быть пустым.")

        professions = self.load_professions(filepath=filepath)
        for existing in professions:
            if existing.lower() == cleaned_name.lower():
                return professions, False

        professions.append(cleaned_name)
        saved = self.save_professions(professions, filepath=filepath)
        return saved, True

    def update_profession(
        self,
        old_name: str,
        new_name: str,
        filepath: str | Path | None = None,
    ) -> tuple[list[str], bool]:
        """Переименовывает существующую профессию в списке."""
        old_key = clean_text(old_name).lower()
        cleaned_new = clean_text(new_name)
        if not cleaned_new:
            raise ValueError("Новое название профессии не может быть пустым.")

        professions = self.load_professions(filepath=filepath)
        updated = False
        result: list[str] = []

        for item in professions:
            if item.lower() == old_key and not updated:
                result.append(cleaned_new)
                updated = True
            else:
                result.append(item)

        if not updated:
            return professions, False

        saved = self.save_professions(result, filepath=filepath)
        return saved, True

    def remove_profession(
        self,
        name: str,
        filepath: str | Path | None = None,
    ) -> tuple[list[str], bool]:
        """Удаляет профессию из списка по названию."""
        target_key = clean_text(name).lower()
        if not target_key:
            return self.load_professions(filepath=filepath), False

        professions = self.load_professions(filepath=filepath)
        remaining: list[str] = []
        removed = False

        for item in professions:
            if item.lower() == target_key:
                removed = True
            else:
                remaining.append(item)

        if not removed:
            return professions, False

        saved = self.save_professions(remaining, filepath=filepath)
        return saved, True
