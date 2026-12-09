"""Интерактивное консольное меню, валидация ввода и табличный вывод вакансий."""

from analytics import VacancyAnalyzer
from models import CURRENCY_SYMBOLS, Vacancy
from parsers import SOURCE_OPTIONS, run_parsers
from rates import ExchangeRateService
from server import run_server
from storage import VacancyStorage


def format_console_card(vac: Vacancy, index: int) -> str:
    """Форматирует подробную карточку одной вакансии для вывода в консоль."""
    if vac.skills:
        skills_preview = ", ".join(vac.skills[:6])
        if len(vac.skills) > 6:
            skills_preview += f" (+{len(vac.skills) - 6})"
    else:
        skills_preview = "Не указаны"

    lines = [
        f"[{index}] {vac.title} ({vac.source})",
        f"    Компания : {vac.company}",
        f"    Зарплата : {vac.formatted_salary}",
        f"    Локация  : {vac.location}",
        f"    Стек     : {skills_preview}",
        f"    Дата     : {vac.date or 'Не указана'}",
        f"    Ссылка   : {vac.link or '-'}",
    ]
    return "\n".join(lines)


class ConsoleApp:
    """
    Контроллер консольного интерфейса (CLI).

    Объединяет все обязательные операции программы:
    сбор вакансий, поиск/фильтрацию, сортировку, статистику,
    сохранение и повторную загрузку JSON/CSV, а также запуск веб-интерфейса.
    """

    def __init__(self, storage: VacancyStorage | None = None):
        self.storage = storage or VacancyStorage()
        self.rate_service = ExchangeRateService(
            cache_path=self.storage.json_path.parent / "exchange_rates.json"
        )
        self.vacancies: list[Vacancy] = self.storage.load_json()

        if not self.vacancies:
            print("[i] Локальная база пуста. Загружаем офлайн-снимок sample_page.html...")
            demo, _ = run_parsers(source="local")
            if demo:
                self.vacancies = demo
                self.storage.save_all(self.vacancies)

        self.current_view: list[Vacancy] = list(self.vacancies)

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
        min_val: int | None = None,
        max_val: int | None = None,
    ) -> int | None:
        """Безопасно запрашивает у пользователя целое число с проверкой границ."""
        while True:
            raw = input(message).strip()
            if not raw:
                return None

            try:
                value = int(raw)
            except ValueError:
                print("[!] Ошибка ввода: введите целое число.")
                continue

            if min_val is not None and value < min_val:
                print(f"[!] Ошибка ввода: значение не может быть меньше {min_val}.")
                continue
            if max_val is not None and value > max_val:
                print(f"[!] Ошибка ввода: значение не может быть больше {max_val}.")
                continue

            return value

    def display_vacancies(self, vacancies: list[Vacancy], limit: int = 15) -> None:
        """Выводит компактную таблицу вакансий и позволяет открыть карточку по номеру."""
        if not vacancies:
            print("[i] По заданным условиям вакансий не найдено.")
            return

        shown = vacancies[:limit]
        print(f"\nПоказано {len(shown)} из {len(vacancies)}:")
        header = (
            f"{'№':>3} | {'Должность':<30} | {'Компания':<18} | "
            f"{'Зарплата':<20} | {'Площадка':<12}"
        )
        sep = "-" * len(header)
        print(sep)
        print(header)
        print(sep)

        for idx, vac in enumerate(shown, start=1):
            print(
                f"{idx:>3} | "
                f"{self._truncate(vac.title, 30):<30} | "
                f"{self._truncate(vac.company, 18):<18} | "
                f"{self._truncate(vac.formatted_salary, 20):<20} | "
                f"{self._truncate(vac.source, 12):<12}"
            )

        print(sep)
        if len(vacancies) > limit:
            print(f"[i] Остальные {len(vacancies) - limit} записей доступны через фильтр, CSV или веб-интерфейс.")

        detail_idx = self.prompt_int(
            "Номер строки для подробной карточки (Enter — пропустить): ",
            min_val=1,
            max_val=len(shown),
        )
        if detail_idx is not None:
            print("\n" + format_console_card(shown[detail_idx - 1], detail_idx))

    def _choose_source(self) -> str:
        """Выводит список доступных площадок и возвращает выбранный ключ."""
        print("\nПлощадки для сбора:")
        for idx, opt in enumerate(SOURCE_OPTIONS, start=1):
            suffix = " (офлайн HTML)" if opt["key"] == "local" else ""
            print(f"  {idx}. {opt['label']}{suffix}")

        choice = self.prompt_int(
            f"Выберите площадку [1-{len(SOURCE_OPTIONS)}, Enter — Все площадки]: ",
            min_val=1,
            max_val=len(SOURCE_OPTIONS),
        )
        return SOURCE_OPTIONS[(choice or 1) - 1]["key"]

    def _choose_query(self) -> str:
        """Предлагает выбрать профессию из списка или ввести запрос вручную."""
        professions = self.storage.load_professions()
        print("\nСпециальность / поисковый запрос:")
        for idx, prof in enumerate(professions, start=1):
            print(f"  {idx}. {prof}")
        print("  0. Ввести свой запрос или оставить пустым (все вакансии)")

        raw = input("Номер профессии или текст запроса: ").strip()
        if not raw:
            return ""
        if raw == "0":
            return input("Введите ключевое слово (Enter — без фильтра): ").strip()
        if raw.isdigit():
            num = int(raw)
            if 1 <= num <= len(professions):
                return professions[num - 1]
            print("[!] Номер вне списка — введите запрос вручную.")
            return input("Введите ключевое слово (Enter — без фильтра): ").strip()
        return raw

    def op_parse_vacancies(self) -> None:
        """Операция 1: сбор вакансий с онлайн-площадок или локального HTML."""
        self.print_header("1. Сбор вакансий")
        source = self._choose_source()
        query = self._choose_query()

        html_file = None
        pages = 1
        if source == "local":
            custom = input("Путь к HTML-файлу [Enter — data/sample_page.html]: ").strip()
            html_file = custom or None
        else:
            pages = self.prompt_int("Количество страниц [1-5, Enter — 1]: ", min_val=1, max_val=5) or 1

        print(f"\n[*] Запуск сбора (площадка: {source}, запрос: '{query or 'все'}')...")
        fetched, errors = run_parsers(source=source, query=query, pages=pages, html_file=html_file)

        if errors:
            print(f"[!] Завершено с предупреждениями ({len(errors)}). Недоступные сайты пропущены.")

        if fetched:
            merged, added = self.storage.merge_vacancies(self.vacancies, fetched)
            self.vacancies = merged
            self.storage.save_all(self.vacancies)
            self.current_view = list(self.vacancies)
            print(
                f"[+] Собрано: {len(fetched)} | Новых (без дублей): {added} | "
                f"Всего в базе: {len(self.vacancies)}"
            )
        else:
            print("[i] Новые вакансии не получены.")

    def op_search_filter(self) -> None:
        """Операция 2: поиск и фильтрация по специальности, навыку и площадке."""
        self.print_header("2. Поиск и фильтрация по специальности / площадке")
        keyword = input("Специальность, навык, компания или город (Enter — пропустить): ").strip()

        sources_set: set[str] = set()
        for vac in self.vacancies:
            sources_set.add(vac.source)
        available_sources = sorted(sources_set)

        selected_source = None
        if available_sources:
            print("\nПлощадки в текущей базе:")
            print("  0. Все площадки")
            for idx, src in enumerate(available_sources, start=1):
                print(f"  {idx}. {src}")

            src_idx = self.prompt_int(
                f"Выберите площадку [0-{len(available_sources)}, Enter — все]: ",
                min_val=0,
                max_val=len(available_sources),
            )
            if src_idx and src_idx > 0:
                selected_source = available_sources[src_idx - 1]

        if not keyword and not selected_source:
            print("[!] Вы не задали ни ключевое слово, ни площадку — показана вся база.")

        self.current_view = VacancyAnalyzer.filter_vacancies(
            self.vacancies,
            keyword=keyword,
            source=selected_source,
        )
        print(f"\n[+] Найдено вакансий: {len(self.current_view)}")
        self.display_vacancies(self.current_view)

    def op_filter_salary(self) -> None:
        """Операция 3: фильтрация по минимальной зарплате и валюте."""
        self.print_header("3. Фильтр по минимальной зарплате")
        min_salary = self.prompt_int("Минимальная зарплата (>= 0, Enter — отмена): ", min_val=0)
        if min_salary is None:
            return

        currency = input("Валюта (RUB / USD / EUR / KGS / KZT / UZS, Enter — любая): ").strip().upper() or None
        include_raw = input("Показывать вакансии без указанной з/п? (д/н, Enter — нет): ").strip().lower()
        include_no_salary = include_raw in ("д", "да", "y", "yes")

        rates_info = self.rate_service.get_rates(allow_network=True)
        rates_map = rates_info.get("rates_to_kgs") if rates_info.get("available") else None
        if currency is None and not rates_map:
            print(
                "[!] Сайт курсов валют НБКР и локальный кеш недоступны — "
                "фильтр по минимальной зарплате для всех валют отключён. Выберите конкретную валюту."
            )

        self.current_view = VacancyAnalyzer.filter_vacancies(
            self.vacancies,
            min_salary=min_salary,
            include_no_salary=include_no_salary,
            currency=currency,
            rates_to_kgs=rates_map,
            min_salary_currency="RUB",
            require_rates_for_all_currencies=True,
        )
        print(f"\n[+] Найдено вакансий: {len(self.current_view)}")
        self.display_vacancies(self.current_view)

    def op_sort_vacancies(self) -> None:
        """Операция 4: сортировка текущей выборки."""
        self.print_header("4. Сортировка текущей выборки")
        print("  1. По зарплате (сначала высокие)")
        print("  2. По зарплате (сначала низкие)")
        print("  3. По должности (А-Я)")
        print("  4. По компании (А-Я)")
        print("  5. По площадке (А-Я)")

        modes = {
            "1": ("salary", True),
            "2": ("salary", False),
            "3": ("title", False),
            "4": ("company", False),
            "5": ("source", False),
        }
        choice = input("Выберите режим (1-5): ").strip()
        if choice not in modes:
            print("[!] Ошибка ввода: выберите пункт от 1 до 5.")
            return

        sort_by, descending = modes[choice]
        rates_map = None
        if sort_by == "salary":
            rates_info = self.rate_service.get_rates(allow_network=True)
            if rates_info.get("available"):
                rates_map = rates_info.get("rates_to_kgs")
                print(
                    f"[i] Сортировка по курсу {rates_info.get('source')} "
                    f"(дата курсов: {rates_info.get('rate_date')}, обращение: {rates_info.get('fetched_at')})."
                )
        self.current_view = VacancyAnalyzer.sort_vacancies(
            self.current_view,
            sort_by=sort_by,
            descending=descending,
            rates_to_kgs=rates_map,
        )
        self.display_vacancies(self.current_view)

    def op_show_statistics(self) -> None:
        """Операция 5: статистика и аналитика по текущей выборке."""
        self.print_header("5. Статистика и аналитика")
        stats = VacancyAnalyzer.calculate_statistics(self.current_view)

        print(f"Всего вакансий       : {stats['total']}")
        print(f"С указанной зарплатой: {stats['with_salary']}")
        print(f"Без зарплаты         : {stats['without_salary']}")
        print(f"Удалённый формат     : {stats['remote_count']} ({stats['remote_percent']}%)")

        if stats["salary_by_currency"]:
            print("\nЗарплаты по валютам (в месяц):")
            for curr, info in stats["salary_by_currency"].items():
                symbol = CURRENCY_SYMBOLS.get(curr, curr)
                min_s = f"{info['min_salary']:,}".replace(",", " ")
                avg_s = f"{info['avg_salary']:,}".replace(",", " ")
                max_s = f"{info['max_salary']:,}".replace(",", " ")
                print(
                    f"  {curr:<4} ({info['count']:>3} вак.): "
                    f"мин {min_s} {symbol} | ср {avg_s} {symbol} | макс {max_s} {symbol}"
                )

        if stats.get("salary_by_currency_yearly"):
            print("\nЗарплаты по валютам (в год):")
            for curr, info in stats["salary_by_currency_yearly"].items():
                symbol = CURRENCY_SYMBOLS.get(curr, curr)
                min_s = f"{info['min_salary']:,}".replace(",", " ")
                avg_s = f"{info['avg_salary']:,}".replace(",", " ")
                max_s = f"{info['max_salary']:,}".replace(",", " ")
                print(
                    f"  {curr:<4} ({info['count']:>3} вак.): "
                    f"мин {min_s} {symbol}/год | ср {avg_s} {symbol}/год | макс {max_s} {symbol}/год"
                )

        if stats.get("salary_by_currency_hourly"):
            print("\nЗарплаты по валютам (в час):")
            for curr, info in stats["salary_by_currency_hourly"].items():
                symbol = CURRENCY_SYMBOLS.get(curr, curr)
                min_s = f"{info['min_salary']:,}".replace(",", " ")
                avg_s = f"{info['avg_salary']:,}".replace(",", " ")
                max_s = f"{info['max_salary']:,}".replace(",", " ")
                print(
                    f"  {curr:<4} ({info['count']:>3} вак.): "
                    f"мин {min_s} {symbol}/час | ср {avg_s} {symbol}/час | макс {max_s} {symbol}/час"
                )

        if stats["sources"]:
            print("\nРаспределение по площадкам:")
            for src_name, count in stats["sources"]:
                print(f"  {src_name:<16}: {count}")

        if stats["top_skills"]:
            print("\nТоп-10 востребованных навыков:")
            for skill, count in stats["top_skills"]:
                percent = round((count / stats["total"]) * 100, 1)
                bar = "#" * int(percent // 5)
                print(f"  {skill:<18} | {count:>3} ({percent:>5}%) {bar}")

        rates_info = self.rate_service.get_rates(allow_network=False)
        if rates_info.get("available"):
            mode_label = "онлайн" if rates_info.get("status") == "live" else "локальный кеш"
            print(
                f"\nКурсы валют ({mode_label}): {rates_info.get('source')} | "
                f"дата курсов: {rates_info.get('rate_date')} | "
                f"обращение: {rates_info.get('fetched_at')}"
            )

    def op_storage_menu(self) -> None:
        """Операция 6: сохранение, экспорт и повторная загрузка из JSON и CSV."""
        self.print_header("6. Сохранение и повторная загрузка (JSON и CSV)")
        print("  1. Сохранить всю базу в JSON и CSV")
        print("  2. Экспортировать текущую выборку в CSV")
        print("  3. Повторно загрузить базу из JSON")
        print("  4. Загрузить вакансии из CSV-файла")
        print("  0. Назад")

        choice = input("Выберите действие (0-4): ").strip()
        if choice == "0":
            return
        if choice == "1":
            if self.storage.save_all(self.vacancies):
                print(f"[+] Сохранено: {self.storage.json_path} и {self.storage.csv_path}")
        elif choice == "2":
            custom = input(f"Путь к CSV [Enter — {self.storage.csv_path}]: ").strip()
            target = custom or self.storage.csv_path
            if self.storage.export_csv(self.current_view, filepath=target):
                print(f"[+] Экспортировано {len(self.current_view)} записей в {target} (UTF-8 BOM).")
        elif choice == "3":
            custom = input(f"Путь к JSON [Enter — {self.storage.json_path}]: ").strip()
            loaded = self.storage.load_json(filepath=custom or None)
            self.vacancies = loaded
            self.current_view = list(loaded)
            print(f"[+] Загружено из JSON: {len(loaded)} вакансий.")
        elif choice == "4":
            custom = input(f"Путь к CSV [Enter — {self.storage.csv_path}]: ").strip()
            loaded = self.storage.load_csv(filepath=custom or None)
            if loaded:
                self.vacancies = loaded
                self.current_view = list(loaded)
                print(f"[+] Загружено из CSV: {len(loaded)} вакансий.")
            else:
                print("[i] Не удалось загрузить вакансии из CSV.")
        else:
            print("[!] Ошибка ввода: выберите пункт от 0 до 4.")

    def op_manage_professions(self) -> None:
        """Операция 7: добавление, изменение и удаление отслеживаемых профессий."""
        while True:
            self.print_header("7. Список профессий (data/professions.json)")
            professions = self.storage.load_professions()
            for idx, prof in enumerate(professions, start=1):
                print(f"  {idx}. {prof}")

            print("-" * 72)
            print("  1. Добавить  |  2. Переименовать  |  3. Удалить  |  0. Назад")
            action = input("Выбор (0-3): ").strip()

            if action == "0":
                break
            if action == "1":
                name = input("Название новой профессии: ").strip()
                try:
                    _, added = self.storage.add_profession(name)
                    print("[+] Профессия добавлена." if added else "[i] Такая профессия уже есть.")
                except ValueError as err:
                    print(f"[!] {err}")
            elif action == "2":
                idx = self.prompt_int("Номер профессии: ", min_val=1, max_val=len(professions))
                if idx is None:
                    continue
                new_name = input(f"Новое название для '{professions[idx - 1]}': ").strip()
                try:
                    _, ok = self.storage.update_profession(professions[idx - 1], new_name)
                    print("[+] Обновлено." if ok else "[!] Профессия не найдена.")
                except ValueError as err:
                    print(f"[!] {err}")
            elif action == "3":
                idx = self.prompt_int("Номер профессии для удаления: ", min_val=1, max_val=len(professions))
                if idx is None:
                    continue
                _, ok = self.storage.remove_profession(professions[idx - 1])
                print("[+] Удалено." if ok else "[!] Профессия не найдена.")
            else:
                print("[!] Ошибка ввода: выберите пункт от 0 до 3.")

    def op_reset_and_show(self) -> None:
        """Операция 8: сбросить фильтры и вывести таблицу."""
        self.current_view = list(self.vacancies)
        print(f"[+] Фильтры сброшены. Всего вакансий: {len(self.current_view)}.")
        self.display_vacancies(self.current_view)

    def op_open_web(self) -> None:
        """Операция 9: запуск локального веб-сервера и открытие браузера."""
        self.print_header("9. Веб-интерфейс dev-job-parser")
        self.storage.save_json(self.vacancies)
        run_server(host="127.0.0.1", port=8000, open_browser=True, storage=self.storage)

    def run(self) -> None:
        """Главный цикл консольного меню."""
        while True:
            self.print_header("dev-job-parser — Парсер IT-вакансий")
            print(f"В базе: {len(self.vacancies)} | Текущая выборка: {len(self.current_view)}")
            print("-" * 72)
            print("  1. Сбор вакансий (онлайн-площадки / локальный HTML)")
            print("  2. Поиск и фильтрация по специальности и площадке")
            print("  3. Фильтр по минимальной зарплате")
            print("  4. Сортировка текущей выборки")
            print("  5. Статистика и аналитика")
            print("  6. Сохранение и повторная загрузка (JSON и CSV)")
            print("  7. Управление списком профессий")
            print("  8. Сбросить фильтры и показать таблицу")
            print("  9. Запустить веб-интерфейс")
            print("  0. Выход")
            print("-" * 72)

            try:
                choice = input("Выберите пункт меню (0-9): ").strip()
            except EOFError:
                print("\nВыход.")
                break

            if choice == "1":
                self.op_parse_vacancies()
            elif choice == "2":
                self.op_search_filter()
            elif choice == "3":
                self.op_filter_salary()
            elif choice == "4":
                self.op_sort_vacancies()
            elif choice == "5":
                self.op_show_statistics()
            elif choice == "6":
                self.op_storage_menu()
            elif choice == "7":
                self.op_manage_professions()
            elif choice == "8":
                self.op_reset_and_show()
            elif choice == "9":
                self.op_open_web()
            elif choice == "0":
                print("До свидания!")
                break
            else:
                print("[!] Неверный пункт меню. Введите число от 0 до 9.")

            try:
                input("\nНажмите Enter, чтобы вернуться в меню...")
            except EOFError:
                break
