# parser-it-job

Инструмент для сбора, хранения, фильтрации и анализа IT-вакансий с интерфейсами CLI и Web.

## Архитектура модулей

- `main.py` — разбор аргументов командной строки и выбор режима запуска (CLI, пакетный парсинг, HTTP-сервер).
- `cli.py` — интерактивное консольное меню, табличный вывод вакансий, управление профессиями.
- `server.py` — HTTP-сервер на базе `http.server.ThreadingHTTPServer`, раздача статики из `web/` и REST API.
- `models.py` — класс `Vacancy` с инкапсуляцией и валидацией полей через `@property` (нормализация границ зарплаты, валют, пробелов, обязательное поле `source`).
- `storage.py` — класс `DataManager` для работы с JSON, CSV (`utf-8-sig`), `web/data.js`, `data/professions.json` и дедупликации вакансий по URL.
- `analytics.py` — класс `VacancyService` для фильтрации, сортировки и расчёта статистики.
- `parsers/` — пакет парсеров:
  - `base_parser.py` — абстрактный базовый класс `BaseParser` (`abc.ABC`), HTTP-сессия и разбор зарплатных строк.
  - `habr_parser.py` — парсер HTML-выдачи `career.habr.com` (`Habr Career`).
  - `hh_parser.py` — парсер выдачи `hh.ru/search/vacancy` (`HeadHunter`).
  - `devkg_parser.py` — парсер API `https://devkg.com/api/jobs` (`DevKG`).
  - `remoteok_parser.py` — парсер API `https://remoteok.com/api` (`RemoteOK`).
  - `remotive_parser.py` — парсер API `https://remotive.com/api/remote-jobs` (`Remotive`).
  - `arbeitnow_parser.py` — парсер API `https://www.arbeitnow.com/api/job-board-api` (`Arbeitnow`).
  - `local_parser.py` — парсер локальных HTML-снимков для работы без интернета (`Local HTML`).
- `web/` — клиентский интерфейс (`index.html`, `style.css`, `app.js`, `data.js`).
- `tests/` — модульные и интеграционные тесты (`unittest`).

## Установка зависимостей

Требуется Python 3.9+.

```bash
pip install -r requirements.txt
```

## Запуск

### Консольный режим (CLI)

```bash
python main.py
```

### Запуск сбора через аргументы командной строки

```bash
python main.py --parse --source hh --query "Python"
python main.py --parse --source all --query "Backend" --pages 2
python main.py --parse --offline --query "Python"
```

Доступные значения `--source`: `all`, `habr`, `hh`, `devkg`, `remoteok`, `remotive`, `arbeitnow`, `local`.

### Веб-интерфейс через локальный сервер

```bash
python server.py
```

Либо через `main.py`:

```bash
python main.py --serve --port 8000 --open
```

После запуска интерфейс доступен по адресу `http://127.0.0.1:8000`.
При открытии `web/index.html` напрямую как файла (`file://`) данные загружаются из `web/data.js`, а запуск парсинга блокируется с подсказкой о запуске `server.py`.

## REST API (`server.py`)

- `GET /api/vacancies` — возвращает список вакансий, статистику, площадки и время обновления.
- `GET /api/professions` — возвращает список отслеживаемых профессий из `data/professions.json`.
- `POST /api/professions` — обновляет `data/professions.json` (`{"professions": [...]}` или `{"action": "add"|"edit"|"delete", ...}`).
- `POST /api/parse` — запускает парсинг (`{"query": "Python", "source": "all", "pages": 1}`), выполняет дедупликацию по URL и обновляет `data/vacancies.json`, `data/exported_vacancies.csv` и `web/data.js`.

## Формат данных

- `data/professions.json` — JSON-массив строк с поисковыми запросами профессий (`["Python", "Backend", ...]`).
- `data/vacancies.json` — база собранных вакансий в формате UTF-8 JSON.
- `data/exported_vacancies.csv` — таблица вакансий с разделителем `;` в кодировке `utf-8-sig` (с BOM для корректного открытия кириллицы в Excel).
- `web/data.js` — сгенерированный JS-снимок (`window.VACANCIES`, `window.PROFESSIONS`, `window.LAST_UPDATED`) для работы в режиме `file://`.

## Тестирование

```bash
python -m unittest discover -s tests -v
```
