"""Интерактивное консольное меню, ввод параметров и табличный вывод вакансий."""

import threading
import webbrowser
from typing import List, Optional

from analytics import VacancyService
from models import Vacancy
from parsers import SOURCE_OPTIONS, run_parsers
from server import create_server
from storage import DataManager


class ConsoleApp:
    """Контроллер интерактивного CLI."""

    def __init__(self, storage: Optional[DataManager] = None):
        self.storage = storage or DataManager()
        self.vacancies: List[Vacancy] = self.storage.load_json()
        if not self.vacancies:
            print("[i] База пуста. Загрузка локального снимка...")
            demo, _ = run_parsers(source="local")
            if demo:
                self.vacancies = demo
                self.storage.save_all(self.vacancies)

        self.current_view: List[Vacancy] = list(self.vacancies)

    @staticmethod
    def print_header(title: str) -> None:
        print("\n" + "=" * 72)
        print(f"  {title}")
        print("=" * 72)

    @staticmethod
    def _truncate(text: str, width: int) -> str:
        text = text or ""
        if len(text) <= width:
            return text
        return text[: width - 3] + "..."

    @staticmethod
    def prompt_int(
        message: str,
        min_val: Optional[int] = None,
        max_val: Optional[int] = None,
    ) -> Optional[int]:
        while True:
            raw = input(message).strip()
            if not raw:
                return None
            try:
                val = int(raw)
                if min_val is not None and val < min_val:
                    print(f"[!] Значение должно быть не меньше {min_val}.")
                    continue
                if max_val is not None and val > max_val:
                    print(f"[!] Значение должно быть не больше {max_val}.")
                    continue
                return val
            except ValueError:
                print("[!] Введите целое число.")

    def display_vacancies(self, vacancies: List[Vacancy], limit: int = 15) -> None:
        if not vacancies:
            print("[i] Список вакансий пуст.")
            return

        shown = vacancies[:limit]
        print(f"\nПоказано {len(shown)} из {len(vacancies)}:")
        header = (
            f"{'№':>3} | {'Должность':<32} | {'Компания':<18} | "
            f"{'Зарплата':<20} | {'Площадка':<12} | {'Локация':<18}"
        )
        sep = "-" * len(header)
        print(sep)
        print(header)
        print(sep)

        for idx, vac in enumerate(shown, start=1):
            row = (
                f"{idx:>3} | "
                f"{self._truncate(vac.title, 32):<32} | "
                f"{self._truncate(vac.company, 18):<18} | "
                f"{self._truncate(vac.formatted_salary, 20):<20} | "
                f"{self._truncate(vac.source, 12):<12} | "
                f"{self._truncate(vac.location, 18):<18}"
            )
            print(row)

        print(sep)
        if len(vacancies) > limit:
            print(f"Остальные {len(vacancies) - limit} записей доступны через фильтр, CSV или веб-интерфейс.")

        detail_idx = self.prompt_int(
            "Номер строки для карточки с описанием и ссылкой (Enter — пропустить): ",
            min_val=1,
            max_val=len(shown),
        )
        if detail_idx is not None:
            print("\n" + VacancyService.format_console_card(shown[detail_idx - 1], detail_idx))

    def _choose_source(self) -> Optional[str]:
        print("\nПлощадки сбора:")
        for idx, opt in enumerate(SOURCE_OPTIONS, start=1):
            suffix = " (офлайн HTML)" if opt["key"] == "local" else ""
            print(f"{idx}. {opt['label']}{suffix}")

        choice = self.prompt_int(
            f"Выберите площадку [1-{len(SOURCE_OPTIONS)}, по умолчанию 1]: ",
            min_val=1,
            max_val=len(SOURCE_OPTIONS),
        )
        selected = SOURCE_OPTIONS[(choice or 1) - 1]
        return selected["key"]

    def _choose_query(self) -> str:
        professions = self.storage.load_professions()
        if professions:
            print("\nОтслеживаемые профессии:")
            for idx, prof in enumerate(professions, start=1):
                print(f"{idx}. {prof}")
            print("0. Ввести запрос вручную / без фильтра")

            raw = input("Выберите номер профессии или введите запрос: ").strip()
            if not raw or raw == "0":
                return input("Поисковый запрос (Enter — все): ").strip()
            if raw.isdigit():
                num = int(raw)
                if 1 <= num <= len(professions):
                    return professions[num - 1]
                print("[!] Номер вне диапазона, используется ручной ввод.")
                return input("Поисковый запрос (Enter — все): ").strip()
            return raw

        return input("Поисковый запрос (Enter — все): ").strip()

    def op_parse_vacancies(self) -> None:
        self.print_header("Сбор вакансий")
        source = self._choose_source() or "all"
        query = self._choose_query()

        html_file = None
        pages = 1
        if source == "local":
            custom_path = input("Путь к HTML-файлу [по умолчанию data/sample_page.html]: ").strip()
            html_file = custom_path or None
        else:
            pages = self.prompt_int("Количество страниц [1-5, по умолчанию 1]: ", min_val=1, max_val=5) or 1

        print(f"\n[*] Запуск парсинга (источник: {source}, запрос: '{query or 'все'}')...")
        fetched, errors = run_parsers(source=source, query=query, pages=pages, html_file=html_file)

        if errors:
            for err in errors:
                print(f"[!] {err}")

        if fetched:
            merged, added = self.storage.merge_vacancies(self.vacancies, fetched)
            self.vacancies = merged
            self.storage.save_all(self.vacancies)
            self.current_view = list(self.vacancies)
            print(f"[+] Получено: {len(fetched)}. Новых (после дедупликации по URL): {added}. Всего в базе: {len(self.vacancies)}.")
        else:
            print("[i] Новые вакансии не получены.")

    def op_manage_professions(self) -> None:
        while True:
            self.print_header("Список профессий (data/professions.json)")
            professions = self.storage.load_professions()
            if professions:
                for idx, prof in enumerate(professions, start=1):
                    print(f"{idx}. {prof}")
            else:
                print("[i] Список профессий пуст.")

            print("-" * 72)
            print("1. Добавить профессию")
            print("2. Редактировать профессию")
            print("3. Удалить профессию")
            print("0. Вернуться в меню")

            action = input("Выбор (0-3): ").strip()
            if action == "0":
                break
            if action == "1":
                name = input("Название новой профессии: ").strip()
                try:
                    updated, added = self.storage.add_profession(name)
                    self.storage.export_to_web_js(self.vacancies, professions=updated)
                    print("[+] Добавлено." if added else "[i] Такая профессия уже есть.")
                except ValueError as err:
                    print(f"[!] {err}")
            elif action == "2":
                if not professions:
                    continue
                idx = self.prompt_int("Номер профессии для изменения: ", min_val=1, max_val=len(professions))
                if idx is None:
                    continue
                old_name = professions[idx - 1]
                new_name = input(f"Новое название для '{old_name}': ").strip()
                try:
                    updated, ok = self.storage.update_profession(old_name, new_name)
                    if ok:
                        self.storage.export_to_web_js(self.vacancies, professions=updated)
                        print("[+] Обновлено.")
                    else:
                        print("[!] Позиция не найдена.")
                except ValueError as err:
                    print(f"[!] {err}")
            elif action == "3":
                if not professions:
                    continue
                idx = self.prompt_int("Номер профессии для удаления: ", min_val=1, max_val=len(professions))
                if idx is None:
                    continue
                updated, ok = self.storage.remove_profession(professions[idx - 1])
                if ok:
                    self.storage.export_to_web_js(self.vacancies, professions=updated)
                    print("[+] Удалено.")
                else:
                    print("[!] Позиция не найдена.")
            else:
                print("[!] Выберите пункт от 0 до 3.")

    def op_search_filter(self) -> None:
        self.print_header("Поиск и фильтр по площадке")
        keyword = input("Ключевое слово (название, компания, навык, город; Enter — пропустить): ").strip()

        available_sources = sorted({v.source for v in self.vacancies})
        selected_source = None
        if available_sources:
            print("Доступные площадки в базе:")
            print("0. Все")
            for idx, src in enumerate(available_sources, start=1):
                print(f"{idx}. {src}")
            src_idx = self.prompt_int(
                f"Фильтр по площадке [0-{len(available_sources)}, Enter — все]: ",
                min_val=0,
                max_val=len(available_sources),
            )
            if src_idx and src_idx > 0:
                selected_source = available_sources[src_idx - 1]

        filtered = VacancyService.filter_vacancies(
            self.vacancies,
            keyword=keyword,
            source=selected_source,
        )
        self.current_view = filtered
        print(f"\n[+] Найдено: {len(filtered)}")
        self.display_vacancies(filtered)

    def op_filter_salary(self) -> None:
        self.print_header("Фильтр по минимальной зарплате")
        min_salary = self.prompt_int("Минимальная зарплата (Enter — отмена): ", min_val=0)
        if min_salary is None:
            return

        include_raw = input("Показывать вакансии без указанной з/п? (д/н, по умолчанию 'д'): ").strip().lower()
        include_no_salary = include_raw not in ("н", "n", "нет", "no")

        filtered = VacancyService.filter_vacancies(
            self.vacancies,
            min_salary=min_salary,
            include_no_salary=include_no_salary,
        )
        self.current_view = filtered
        print(f"\n[+] Найдено: {len(filtered)}")
        self.display_vacancies(filtered)

    def op_sort_vacancies(self) -> None:
        self.print_header("Сортировка")
        print("1. По зарплате (убывание)")
        print("2. По зарплате (возрастание)")
        print("3. По должности (А-Я)")
        print("4. По компании (А-Я)")
        print("5. По площадке (А-Я)")

        modes = {
            "1": ("salary", True),
            "2": ("salary", False),
            "3": ("title", False),
            "4": ("company", False),
            "5": ("source", False),
        }
        choice = input("Режим (1-5): ").strip()
        if choice not in modes:
            print("[!] Неверный режим сортировки.")
            return

        sort_by, descending = modes[choice]
        self.current_view = VacancyService.sort_vacancies(
            self.current_view,
            sort_by=sort_by,
            descending=descending,
        )
        self.display_vacancies(self.current_view)

    def op_export_csv(self) -> None:
        self.print_header("Экспорт в CSV")
        if not self.current_view:
            print("[!] Список пуст.")
            return

        default_path = self.storage.csv_path
        custom_path = input(f"Файл назначения [{default_path}]: ").strip()
        target_path = custom_path or default_path

        if self.storage.export_csv(self.current_view, filepath=target_path):
            print(f"[+] Сохранено в {target_path} (кодировка utf-8-sig).")

    def op_open_web(self) -> None:
        self.print_header("Веб-интерфейс")
        self.storage.export_to_web_js(self.vacancies)

        try:
            server = create_server(host="127.0.0.1", port=8000, storage=self.storage, quiet=True)
        except OSError:
            server = create_server(host="127.0.0.1", port=0, storage=self.storage, quiet=True)

        port = server.server_address[1]
        url = f"http://127.0.0.1:{port}"
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        print(f"[+] Локальный сервер запущен: {url}")
        try:
            webbrowser.open(url)
        except Exception as err:
            print(f"[!] Откройте адрес вручную: {url} ({err})")

        try:
            input("Нажмите Enter для остановки сервера и возврата в меню...")
        finally:
            server.shutdown()
            server.server_close()
            print("[i] Сервер остановлен.")

    def op_show_statistics(self) -> None:
        self.print_header("Статистика")
        stats = VacancyService.calculate_statistics(self.current_view)

        print(f"Всего вакансий       : {stats['total']}")
        print(f"С указанной зарплатой: {stats['with_salary']}")
        print(f"Без зарплаты         : {stats['without_salary']}")
        print(f"Удалённый формат     : {stats['remote_count']} ({stats['remote_percent']}%)")

        if stats["avg_salary"] > 0:
            print("\nЗарплаты (RUB):")
            print(f"  Минимум : {stats['min_salary']:,} ₽".replace(",", " "))
            print(f"  Средняя : {stats['avg_salary']:,} ₽".replace(",", " "))
            print(f"  Максимум: {stats['max_salary']:,} ₽".replace(",", " "))

        if stats["sources"]:
            print("\nПо площадкам:")
            for src_name, count in stats["sources"]:
                print(f"  {src_name:<16}: {count}")

        if stats["top_skills"]:
            print("\nТоп-10 навыков:")
            for skill, count in stats["top_skills"]:
                percent = round((count / stats["total"]) * 100, 1)
                bar = "#" * int(percent // 5)
                print(f"  {skill:<18} | {count:>2} ({percent:>5}%) {bar}")

    def op_reset_view(self) -> None:
        self.current_view = list(self.vacancies)
        print(f"[+] Фильтры сброшены. Записей: {len(self.current_view)}.")

    def run(self) -> None:
        while True:
            self.print_header("parser-it-job")
            print(f"В базе: {len(self.vacancies)} | Выборка: {len(self.current_view)}")
            print("-" * 72)
            print("1. Сбор вакансий (выбор площадки и профессии)")
            print("2. Управление списком профессий")
            print("3. Поиск по ключевому слову и площадке")
            print("4. Фильтр по минимальной зарплате")
            print("5. Сортировка")
            print("6. Экспорт в CSV")
            print("7. Запустить веб-интерфейс")
            print("8. Статистика")
            print("9. Сбросить фильтры")
            print("0. Выход")
            print("-" * 72)

            choice = input("Пункт (0-9): ").strip()
            if choice == "1":
                self.op_parse_vacancies()
            elif choice == "2":
                self.op_manage_professions()
            elif choice == "3":
                self.op_search_filter()
            elif choice == "4":
                self.op_filter_salary()
            elif choice == "5":
                self.op_sort_vacancies()
            elif choice == "6":
                self.op_export_csv()
            elif choice == "7":
                self.op_open_web()
            elif choice == "8":
                self.op_show_statistics()
            elif choice == "9":
                self.op_reset_view()
            elif choice == "0":
                print("Выход.")
                break
            else:
                print("[!] Некорректный пункт меню (0-9).")

            input("\nEnter — продолжить...")
