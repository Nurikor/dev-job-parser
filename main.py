import os
import sys
import webbrowser
from typing import List, Optional

from analytics import VacancyService
from models import Vacancy
from parsers.habr_parser import HabrParser
from storage import DataManager


class ConsoleApp:
    """
    Класс контроллера консольного приложения.
    Управляет жизненным циклом программы, пользовательским меню и обработкой ошибок.
    """

    def __init__(self):
        self.storage = DataManager()
        self.parser = HabrParser()
        self.vacancies: List[Vacancy] = []
        self.current_view: List[Vacancy] = []

        # Загрузка существующих вакансий из JSON при старте программы
        self.vacancies = self.storage.load_json()
        if not self.vacancies:
            print("[i] База вакансий пуста. Загружаем стартовый демонстрационный каталог...")
            self.vacancies = self.parser.parse(force_offline=True)
            self.storage.save_json(self.vacancies)
            self.storage.export_to_web_js(self.vacancies)

        self.current_view = list(self.vacancies)

    @staticmethod
    def print_header(title: str):
        """Печатает форматированный заголовок раздела."""
        print("\n" + "=" * 65)
        print(f"  {title.upper()}")
        print("=" * 65)

    @staticmethod
    def prompt_int(message: str, min_val: Optional[int] = None, max_val: Optional[int] = None) -> Optional[int]:
        """
        Безопасный ввод целого числа с валидацией диапазона.
        Предотвращает сбои программы при вводе текста или пустых строк.
        """
        while True:
            raw = input(message).strip()
            if not raw:
                return None
            try:
                val = int(raw)
                if min_val is not None and val < min_val:
                    print(f"[!] Число должно быть не меньше {min_val}. Попробуйте снова.")
                    continue
                if max_val is not None and val > max_val:
                    print(f"[!] Число должно быть не больше {max_val}. Попробуйте снова.")
                    continue
                return val
            except ValueError:
                print("[!] Ошибка ввода: необходимо ввести целое число (например, 150000).")

    def display_vacancies(self, vacancies: List[Vacancy], limit: int = 10):
        """Отображает список вакансий в удобном для чтения виде."""
        if not vacancies:
            print("[i] Список вакансий пуст.")
            return

        print(f"\nПоказано {min(limit, len(vacancies))} из {len(vacancies)} вакансий:")
        print("-" * 65)
        for i, vac in enumerate(vacancies[:limit], start=1):
            print(VacancyService.format_console_card(vac, i))
            print("-" * 65)

        if len(vacancies) > limit:
            print(f"... и ещё {len(vacancies) - limit} вакансий (доступны в веб-интерфейсе или при экспорте в CSV).")

    # -------------------------------------------------------------------------
    # Пользовательские операции
    # -------------------------------------------------------------------------
    def op_parse_vacancies(self):
        """Операция 1: Сбор (парсинг) новых вакансий."""
        self.print_header("Сбор вакансий с Хабр Карьера")
        query = input("Введите поисковый запрос (специальность, например 'Python', или Enter для всех): ").strip()

        print("\nВыберите количество страниц для сбора (от 1 до 5):")
        pages = self.prompt_int("Количество страниц [по умолчанию 1]: ", min_val=1, max_val=5) or 1

        print("\nВыберите режим сбора данных:")
        print("1. Онлайн-сбор с сайта career.habr.com (требуется подключение к сети)")
        print("2. Демонстрационный офлайн-парсинг (локальный HTML-образец без интернета)")
        mode_choice = input("Ваш выбор [1/2, по умолчанию 1]: ").strip()

        force_offline = (mode_choice == "2")

        try:
            new_vacancies = self.parser.parse(query=query, pages=pages, force_offline=force_offline)
            if new_vacancies:
                # Обновляем коллекцию (избегаем полных дубликатов по ID)
                existing_ids = {v.id for v in self.vacancies}
                added_count = 0
                for v in new_vacancies:
                    if v.id not in existing_ids:
                        self.vacancies.append(v)
                        existing_ids.add(v.id)
                        added_count += 1

                # Сохраняем в JSON и обновляем JS-файл для веб-интерфейса
                self.storage.save_json(self.vacancies)
                self.storage.export_to_web_js(self.vacancies)
                self.current_view = list(self.vacancies)

                print(f"\n[+] Сбор завершён! Получено вакансий: {len(new_vacancies)}. Добавлено новых: {added_count}.")
                print(f"[+] Всего в базе программы: {len(self.vacancies)} вакансий.")
            else:
                print("\n[!] Вакансий по данному запросу не найдено.")
        except Exception as e:
            print(f"\n[!] Произошла непредвиденная ошибка при сборе данных: {e}")

    def op_search_filter(self):
        """Операция 2: Поиск и фильтрация по ключевому слову и стеку технологий."""
        self.print_header("Поиск и фильтрация по навыкам / специальности")
        keyword = input("Введите ключевое слово для поиска (например: Django, Junior, SQL): ").strip()
        if not keyword:
            print("[i] Поисковый запрос пуст. Отображается текущая выборка.")
            return

        filtered = VacancyService.filter_vacancies(self.vacancies, keyword=keyword)
        self.current_view = filtered
        print(f"\n[+] Найдено вакансий по запросу '{keyword}': {len(filtered)}")
        self.display_vacancies(filtered)

    def op_filter_salary(self):
        """Операция 3: Фильтрация по минимальной зарплате."""
        self.print_header("Фильтрация по минимальной зарплате")
        print("Введите минимальную желаемую зарплату (в рублях):")
        min_salary = self.prompt_int("Минимальная зарплата (например, 150000): ", min_val=0)

        if min_salary is None:
            print("[i] Фильтр зарплаты отменён.")
            return

        include_raw = input("Включать вакансии без указанной зарплаты? (д/н, по умолчанию 'д'): ").strip().lower()
        include_no_salary = include_raw not in ["н", "n", "нет", "no"]

        filtered = VacancyService.filter_vacancies(
            self.vacancies,
            min_salary=min_salary,
            include_no_salary=include_no_salary
        )
        self.current_view = filtered

        status_msg = "включая" if include_no_salary else "исключая"
        print(f"\n[+] Найдено вакансий с зарплатой от {min_salary:,} ₽ ({status_msg} вакансии без з/п): {len(filtered)}")
        self.display_vacancies(filtered)

    def op_sort_vacancies(self):
        """Операция 4: Сортировка вакансий."""
        self.print_header("Сортировка вакансий")
        print("Выберите критерий сортировки:")
        print("1. По зарплате (по убыванию: сначала высокие)")
        print("2. По зарплате (по возрастанию: сначала низкие)")
        print("3. По названию должности (А-Я)")
        print("4. По названию компании (А-Я)")

        choice = input("Ваш выбор (1-4): ").strip()
        if choice == "1":
            self.current_view = VacancyService.sort_vacancies(self.current_view, sort_by="salary", descending=True)
            print("\n[+] Вакансии отсортированы по убыванию зарплаты.")
        elif choice == "2":
            self.current_view = VacancyService.sort_vacancies(self.current_view, sort_by="salary", descending=False)
            print("\n[+] Вакансии отсортированы по возрастанию зарплаты.")
        elif choice == "3":
            self.current_view = VacancyService.sort_vacancies(self.current_view, sort_by="title", descending=False)
            print("\n[+] Вакансии отсортированы по названию должности (А-Я).")
        elif choice == "4":
            self.current_view = VacancyService.sort_vacancies(self.current_view, sort_by="company", descending=False)
            print("\n[+] Вакансии отсортированы по названию компании (А-Я).")
        else:
            print("[!] Неверный выбор. Сортировка отменена.")
            return

        self.display_vacancies(self.current_view)

    def op_export_csv(self):
        """Операция 5: Экспорт текущего списка в CSV (UTF-8-sig)."""
        self.print_header("Экспорт вакансий в CSV")
        if not self.current_view:
            print("[!] Нет данных для экспорта.")
            return

        default_filename = "data/exported_vacancies.csv"
        custom_name = input(f"Введите путь/имя файла [по умолчанию '{default_filename}']: ").strip()
        target_path = custom_name if custom_name else default_filename

        success = self.storage.export_csv(self.current_view, filepath=target_path)
        if success:
            print(f"[+] Экспорт завершён успешно. Файл открывается в MS Excel без проблем с кодировкой.")

    def op_open_web(self):
        """Операция 6: Обновление данных и открытие веб-интерфейса в браузере."""
        self.print_header("Веб-интерфейс каталога вакансий")
        # Синхронизируем последние данные перед открытием браузера
        self.storage.export_to_web_js(self.vacancies)

        web_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "web", "index.html"))
        print(f"[i] Открываем веб-интерфейс: {web_path}")

        try:
            webbrowser.open(f"file:///{web_path.replace(os.sep, '/')}")
            print("[+] Веб-страница открыта в браузере по умолчанию.")
        except Exception as e:
            print(f"[!] Не удалось открыть браузер автоматически: {e}")
            print(f"[i] Вы можете открыть файл вручную в проводнике: {web_path}")

    def op_show_statistics(self):
        """Операция 7: Аналитический отчет по вакансиям."""
        self.print_header("Аналитический отчёт по рынку IT-вакансий")
        stats = VacancyService.calculate_statistics(self.current_view)

        print(f"• Всего анализируемых вакансий: {stats['total']}")
        print(f"• Вакансий с указанной зарплатой: {stats['with_salary']}")
        print(f"• Вакансий без указания зарплаты: {stats['without_salary']}")
        print(f"• Вакансий с удалённым форматом : {stats['remote_count']}")

        if stats['avg_salary'] > 0:
            print(f"\nСтатистика по рублёвым зарплатам:")
            print(f"  - Минимальная ставка: {stats['min_salary']:,} ₽".replace(",", " "))
            print(f"  - Средняя зарплата  : {stats['avg_salary']:,} ₽".replace(",", " "))
            print(f"  - Максимальная ставка: {stats['max_salary']:,} ₽".replace(",", " "))

        if stats['top_skills']:
            print(f"\nТоп-10 самых востребованных навыков:")
            for skill, count in stats['top_skills']:
                percent = round((count / stats['total']) * 100, 1)
                bar = "█" * int(percent // 5)
                print(f"  {skill:<18} | {count:>2} вакансий ({percent:>5}%) {bar}")

    def op_reset_view(self):
        """Операция 8: Сброс фильтров к полной базе вакансий."""
        self.current_view = list(self.vacancies)
        print(f"\n[+] Фильтры сброшены. В текущем списке {len(self.current_view)} вакансий.")

    # -------------------------------------------------------------------------
    # Главный цикл меню
    # -------------------------------------------------------------------------
    def run(self):
        """Основной рабочий цикл приложения."""
        while True:
            self.print_header("DevJobs Parser • Главное меню")
            print(f"В базе данных: {len(self.vacancies)} вакансий | В текущем списке: {len(self.current_view)}")
            print("-" * 65)
            print("1. Собрать (спарсить) вакансии с Хабр Карьера")
            print("2. Поиск вакансий по ключевому слову или навыкам")
            print("3. Фильтровать по минимальной зарплате")
            print("4. Сортировать текущий список (по зарплате/названию)")
            print("5. Экспортировать текущий список в CSV для Excel")
            print("6. Открыть интерактивный веб-интерфейс в браузере")
            print("7. Показать статистику и аналитику рынка")
            print("8. Сбросить все фильтры к полному списку")
            print("0. Выход из программы")
            print("-" * 65)

            choice = input("Выберите пункт меню (0-8): ").strip()

            if choice == "1":
                self.op_parse_vacancies()
            elif choice == "2":
                self.op_search_filter()
            elif choice == "3":
                self.op_filter_salary()
            elif choice == "4":
                self.op_sort_vacancies()
            elif choice == "5":
                self.op_export_csv()
            elif choice == "6":
                self.op_open_web()
            elif choice == "7":
                self.op_show_statistics()
            elif choice == "8":
                self.op_reset_view()
            elif choice == "0":
                print("\n[i] Завершение работы программы. До свидания!")
                break
            else:
                print("\n[!] Некорректный пункт меню! Введите цифру от 0 до 8.")

            input("\nНажмите Enter, чтобы продолжить...")


if __name__ == "__main__":
    try:
        app = ConsoleApp()
        app.run()
    except KeyboardInterrupt:
        print("\n\n[i] Программа принудительно остановлена пользователем.")
        sys.exit(0)
    except Exception as fatal_error:
        print(f"\n[!] Критическая ошибка приложения: {fatal_error}")
        sys.exit(1)
