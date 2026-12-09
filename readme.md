# dev-job-parser

Учебный проект (курсовая работа по дисциплине «Основы алгоритмизации и программирования», тема №22: **«Разработка парсера вакансий для программистов»**).

Приложение собирает IT-вакансии с популярных площадок и локального HTML-снимка, фильтрует и сортирует их, рассчитывает статистику, сохраняет и повторно загружает данные в `JSON` и `CSV`, а также предоставляет консольный (CLI) и веб-интерфейс (GUI).

---

## Архитектура проекта и ООП

Проект разделён на понятные модули с применением ключевых принципов ООП:

- `models.py` — класс `Vacancy` (**инкапсуляция**: защита полей `_salary_from`, `_salary_to`, `_currency`, `_skills`, `_source` через `@property`/`@setter` с валидацией и нормализацией).
- `parsers/` — пакет парсеров:
  - `base_parser.py` — абстрактный базовый класс `BaseParser(ABC)` (**абстракция** и **наследование**: общие HTTP-запросы, обработка ошибок, разбор зарплат, очистка текста и извлечение навыков).
  - `habr_parser.py` — парсер `Habr Career` (`career.habr.com`).
  - `hh_parser.py` — парсер `HeadHunter` (`bishkek.headhunter.kg/search/vacancy`).
  - `devkg_parser.py` — парсер `DevKG` (`devkg.com/api/jobs`).
  - `remoteok_parser.py` — парсер `RemoteOK` (`remoteok.com/api`).
  - `remotive_parser.py` — парсер `Remotive` (`remotive.com/api/remote-jobs`).
  - `arbeitnow_parser.py` — парсер `Arbeitnow` (`arbeitnow.com/api/job-board-api`).
  - `local_parser.py` — парсер локального HTML-файла (`data/sample_page.html`) для офлайн-демонстрации.
  - `__init__.py` — реестр парсеров и функция `run_parsers()` (**полиморфизм**: последовательный вызов единого метода `parser.parse()` для любых наследников `BaseParser`).
- `storage.py` — класс `VacancyStorage` (сохранение, повторная загрузка и экспорт в `JSON` и `CSV` с UTF-8 BOM, двухэтапная дедупликация по URL и кросс-сайтовой сигнатуре `title+company`, управление `data/professions.json`).
- `rates.py` — класс `ExchangeRateService` (официальные XML-курсы НБКР `nbkr.kg/XML/daily.xml` и `weekly.xml`, локальный кеш `data/exchange_rates.json` с датой обращения, конвертация для сортировки и фильтрации и безопасная деградация при недоступности сети).
- `analytics.py` — класс `VacancyAnalyzer` и `@dataclass CurrencySalaryStats` (поиск, фильтрация, межвалютная сортировка по курсам НБКР, раздельная статистика по валютам и периодам мес./год и топ навыков).
- `cli.py` — класс `ConsoleApp` (интерактивное консольное меню со всеми операциями и валидацией ввода).
- `server.py` — локальный HTTP-сервер (`DevJobHTTPServer` на базе `http.server.HTTPServer`), раздача `web/` и REST API (`/api/vacancies`, `/api/professions`, `/api/parse`, `/api/reload`).
- `main.py` — единая точка входа (CLI, пакетный парсинг или запуск веб-сервера).
- `web/` — веб-интерфейс (`index.html`, `style.css`, `theme.js`, `app.js`) с тёмной и светлой янтарной темой.
- `start_web.bat` / `start_cli.bat` — скрипты быстрого запуска веб-интерфейса и CLI в один клик на Windows.
- `tests/` — автотесты (`unittest`), покрывающие все обязательные сценарии и ошибочные данные.

---

## Требования и установка

Требуется **Python 3.10–3.14**. Из внешних библиотек используются только `requests` и `beautifulsoup4`.

```bash
pip install -r requirements.txt
```

---

## Способы запуска

### 1. Быстрый запуск в 1 клик (Windows)

- Дважды кликните **`start_web.bat`** — запустится локальный сервер (`python main.py --serve --open`) и автоматически откроется веб-интерфейс в браузере.
- Дважды кликните **`start_cli.bat`** — откроется интерактивное консольное меню (`python main.py`).

### 2. Интерактивный консольный режим (CLI)

```bash
python main.py
```

Доступны: сбор вакансий (онлайн и офлайн HTML), поиск и фильтрация по специальности/площадке/зарплате, сортировка, статистика, сохранение и повторная загрузка `JSON` и `CSV`, управление профессиями и запуск веб-интерфейса.

### 3. Пакетный парсинг через аргументы командной строки

```bash
python main.py --parse --source hh --query "Python"
python main.py --parse --source all --query "Backend" --pages 2
python main.py --parse --offline --query "Python"
```

Доступные значения `--source`: `all`, `habr`, `hh`, `devkg`, `remoteok`, `remotive`, `arbeitnow`, `local`.

### 4. Веб-интерфейс (локальный сервер)

```bash
python server.py
```

При прямом запуске `python server.py` браузер открывается автоматически по адресу `http://127.0.0.1:8000` (отключить автооткрытие можно флагом `python server.py --no-open`).

Также доступен запуск через `main.py` с указанием хоста и порта:

```bash
python main.py --serve --port 8000 --open
```

Единый источник данных — `data/vacancies.json`. Если страница открыта без Python-сервера (например, через VS Code Live Server или как файл `file://`), веб-интерфейс автоматически попробует загрузить `../data/vacancies.json` и покажет баннер автономного режима с кнопкой ручной загрузки JSON и подсказкой запустить `start_web.bat` или `python server.py`.

---

## REST API (`server.py`)

- `GET /api/vacancies` — список вакансий, статистика, список площадок, время обновления и курсы НБКР (`exchange_rates`).
- `GET /api/rates` — официальные курсы валют НБКР (онлайн или локальный кеш с датой обращения; `?refresh=1` для принудительного обновления).
- `GET /api/professions` — список отслеживаемых профессий из `data/professions.json`.
- `POST /api/professions` — добавление, переименование и удаление профессий (`{"action": "add"|"edit"|"delete", ...}`).
- `POST /api/parse` — запуск сбора (`{"query": "Python", "source": "all", "pages": 1}`), дедупликация по URL и сохранение в `JSON` и `CSV`.
- `POST /api/reload` — повторная загрузка базы с диска (`{"format": "json"|"csv"}`).

---

## Автотесты

Запуск всех тестов (сценарии создания/парсинга, фильтрации, ошибочного ввода, сортировки/аналитики, сохранения и повторной загрузки JSON/CSV, CLI и API):

```bash
python -m unittest discover -s tests -v
```
