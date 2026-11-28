"""
Модуль для работы с файлами данных и хранилищем.
Содержит класс DataManager, инкапсулирующий операции сохранения/загрузки JSON,
экспорта в CSV (utf-8-sig для Excel) и генерации data.js для веб-интерфейса.
"""

import csv
import json
import os
from datetime import datetime
from typing import List, Optional

from models import Vacancy


class DataManager:
    """
    Класс управления хранилищем данных вакансий.

    Принцип ООП: Инкапсуляция — скрывает детали работы с файловой системой,
    кодировками (UTF-8, UTF-8-sig), разделителями CSV и форматом данных.
    """

    def __init__(
        self,
        json_path: str = "data/vacancies.json",
        csv_path: str = "data/exported_vacancies.csv",
        js_path: str = "web/data.js"
    ):
        self.json_path = json_path
        self.csv_path = csv_path
        self.js_path = js_path

        # Гарантируем существование целевых директорий
        for path in [self.json_path, self.csv_path, self.js_path]:
            directory = os.path.dirname(path)
            if directory and not os.path.exists(directory):
                os.makedirs(directory, exist_ok=True)

    def save_json(self, vacancies: List[Vacancy], filepath: Optional[str] = None) -> bool:
        """
        Сохраняет список вакансий в формате JSON (UTF-8, ensure_ascii=False).
        Возвращает True в случае успеха, False при ошибке.
        """
        target_path = filepath or self.json_path
        try:
            data = [v.to_dict() for v in vacancies]
            with open(target_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            print(f"[+] Успешно сохранено {len(vacancies)} вакансий в {target_path}")
            return True
        except (IOError, OSError) as e:
            print(f"[!] Ошибка записи в JSON-файл ({target_path}): {e}")
            return False

    def load_json(self, filepath: Optional[str] = None) -> List[Vacancy]:
        """
        Загружает вакансии из JSON-файла.
        Корректно обрабатывает отсутствие файла и повреждённый формат.
        """
        target_path = filepath or self.json_path
        if not os.path.exists(target_path):
            print(f"[!] Файл хранилища не найден: {target_path}")
            return []

        try:
            with open(target_path, "r", encoding="utf-8") as f:
                raw_data = json.load(f)

            if not isinstance(raw_data, list):
                print(f"[!] Некорректный формат данных в {target_path}: ожидался список.")
                return []

            vacancies = [Vacancy.from_dict(item) for item in raw_data if isinstance(item, dict)]
            print(f"[+] Загружено {len(vacancies)} вакансий из {target_path}")
            return vacancies

        except json.JSONDecodeError as e:
            print(f"[!] Файл {target_path} повреждён (ошибка синтаксиса JSON): {e}")
            return []
        except (IOError, OSError) as e:
            print(f"[!] Ошибка чтения файла ({target_path}): {e}")
            return []

    def export_csv(self, vacancies: List[Vacancy], filepath: Optional[str] = None) -> bool:
        """
        Экспортирует список вакансий в CSV с кодировкой 'utf-8-sig'.
        Кодировка utf-8-sig добавляет BOM, благодаря чему файл корректно
        открывается в Microsoft Excel без искажения русских букв и символов валют.
        """
        target_path = filepath or self.csv_path
        if not vacancies:
            print("[!] Нет данных для экспорта в CSV.")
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
            "Дата публикации"
        ]

        try:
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
                        v.date
                    ])

            print(f"[+] Успешно экспортировано {len(vacancies)} вакансий в CSV: {target_path}")
            return True
        except (IOError, OSError) as e:
            print(f"[!] Ошибка записи в CSV ({target_path}): {e}")
            return False

    def export_to_web_js(self, vacancies: List[Vacancy], filepath: Optional[str] = None) -> bool:
        """
        Генерирует JS-файл (web/data.js) со структурой window.VACANCIES = [...].
        Это обеспечивает 100% надёжную работу веб-интерфейса при локальном открытии
        HTML-страницы через file:/// в Google Chrome, Edge и Firefox без блокировки CORS.
        """
        target_path = filepath or self.js_path
        try:
            serialized = [v.to_dict() for v in vacancies]
            now_str = datetime.now().strftime("%d.%m.%Y %H:%M:%S")

            content = (
                "// Данный файл сгенерирован парсером вакансий Python\n"
                f"// Дата обновления: {now_str}\n\n"
                f"window.LAST_UPDATED = '{now_str}';\n"
                f"window.VACANCIES = {json.dumps(serialized, ensure_ascii=False, indent=2)};\n"
            )

            with open(target_path, "w", encoding="utf-8") as f:
                f.write(content)

            print(f"[+] Данные веб-интерфейса успешно обновлены ({target_path})")
            return True
        except (IOError, OSError) as e:
            print(f"[!] Ошибка записи веб-файла ({target_path}): {e}")
            return False
