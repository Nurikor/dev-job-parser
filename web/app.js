/* Клиентская логика веб-интерфейса dev-job-parser (чистый JS без фреймворков) */

const THEME_KEY = "devJobParserTheme";
const DEFAULT_PROFESSIONS = ["Python", "Backend", "Frontend", "Data Science", "DevOps", "QA"];
const CURRENCY_SYMBOLS = {
    ALL: "₽",
    RUB: "₽",
    USD: "$",
    EUR: "€",
    KGS: "с",
    KZT: "₸",
    UZS: "сум",
    BYN: "Br",
    UAH: "₴",
    GEL: "₾",
};
const HOURS_PER_MONTH = 160;

const SVG_ICONS = {
    edit: `<svg class="icon icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 20h9"></path><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"></path></svg>`,
    trash: `<svg class="icon icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"></path><path d="M10 11v6"></path><path d="M14 11v6"></path></svg>`,
    arrowUpRight: `<svg class="icon icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><line x1="7" y1="17" x2="17" y2="7"></line><polyline points="7 7 17 7 17 17"></polyline></svg>`,
};

// Состояние приложения
const state = {
    allVacancies: [],
    filteredVacancies: [],
    professions: [...DEFAULT_PROFESSIONS],
    selectedSkill: null,
    serverAvailable: false,
    staticFallbackLoaded: false,
    exchangeRates: {
        available: false,
        status: "unavailable",
        source: "НБКР",
        rate_date: "",
        fetched_at: "",
        rates_to_kgs: {},
    },
};

// Ссылки на элементы DOM
const el = {};

document.addEventListener("DOMContentLoaded", () => {
    cacheElements();
    initTheme();
    bindEvents();
    bootstrap();
});

function cacheElements() {
    const ids = [
        "modeBadge", "lastUpdatedBadge", "reloadDbBtn", "themeToggleBtn",
        "themeIconSun", "themeIconMoon", "themeToggleLabel", "exportCsvBtn",
        "offlineBanner", "jsonFileInput", "loadJsonFileBtn",
        "parseQuerySelect", "parseSourceSelect", "parsePagesSelect",
        "parseRunBtn", "parseBtnIcon", "parseBtnLabel", "parseStatus",
        "professionsBar", "professionAddForm", "newProfessionInput", "addProfessionBtn",
        "statTotalCount", "statAvgLabel", "statAvgSalary", "statMaxLabel", "statMaxSalary", "statRemotePercent",
        "skillsChart", "sourcesChart",
        "searchQuery", "sourceFilterSelect", "currencySelect", "ratesBadge",
        "minSalaryRange", "minSalaryInput", "minSalaryValue", "salaryInputError",
        "includeNoSalaryCheck", "quickSkillsContainer",
        "sortSelect", "resetFiltersBtn", "emptyResetBtn",
        "vacanciesList", "visibleCount", "emptyState", "emptyStateText",
        "vacancyModal", "modalCloseBtn", "modalCompany", "modalTitle", "modalSalary",
        "modalLocation", "modalDate", "modalSource", "modalSkills", "modalExternalLink",
    ];
    for (const id of ids) {
        el[id] = document.getElementById(id);
    }
}

/* ==========================================================================
   Переключение тёмной и светлой янтарной темы (localStorage)
   ========================================================================== */

function initTheme() {
    const saved = localStorage.getItem(THEME_KEY);
    applyTheme(saved === "light" ? "light" : "dark");
}

function applyTheme(theme) {
    if (theme === "light") {
        document.documentElement.setAttribute("data-theme", "light");
        el.themeIconSun.classList.add("is-hidden");
        el.themeIconMoon.classList.remove("is-hidden");
        el.themeToggleLabel.textContent = "Тёмная";
    } else {
        document.documentElement.removeAttribute("data-theme");
        el.themeIconSun.classList.remove("is-hidden");
        el.themeIconMoon.classList.add("is-hidden");
        el.themeToggleLabel.textContent = "Светлая";
    }
    localStorage.setItem(THEME_KEY, theme);
}

function toggleTheme() {
    const isLight = document.documentElement.getAttribute("data-theme") === "light";
    applyTheme(isLight ? "dark" : "light");
}

/* ==========================================================================
   Загрузка данных с Python API-сервера или резервных локальных JSON-файлов
   ========================================================================== */

async function loadStaticFallback() {
    // Пытаемся подгрузить локальную базу напрямую (работает, например, в VS Code Live Server)
    try {
        const vacRes = await fetch("../data/vacancies.json", { cache: "no-store" });
        if (vacRes.ok) {
            const rawVacancies = await vacRes.json();
            if (Array.isArray(rawVacancies)) {
                state.allVacancies = rawVacancies;
                state.staticFallbackLoaded = true;
                el.lastUpdatedBadge.textContent = "Локальный JSON (без API)";
            }
        }
    } catch (_err) {
        // В режиме file:// браузер блокирует fetch() — пользователь сможет выбрать файл кнопкой
    }

    try {
        const profRes = await fetch("../data/professions.json", { cache: "no-store" });
        if (profRes.ok) {
            const rawProfs = await profRes.json();
            if (Array.isArray(rawProfs) && rawProfs.length > 0) {
                state.professions = rawProfs;
            }
        }
    } catch (_err) {
        // Оставляем DEFAULT_PROFESSIONS
    }

    try {
        const ratesRes = await fetch("../data/exchange_rates.json", { cache: "no-store" });
        if (ratesRes.ok) {
            const rawRates = await ratesRes.json();
            if (rawRates && rawRates.rates_to_kgs && Object.keys(rawRates.rates_to_kgs).length > 1) {
                state.exchangeRates = { ...rawRates, available: true, status: "cached" };
            }
        }
    } catch (_err) {
        // Локальный кеш курсов недоступен — мультивалютный фильтр по мин. з/п отключится автоматически
    }
}

async function bootstrap() {
    const isHttp = window.location.protocol === "http:" || window.location.protocol === "https:";
    if (isHttp) {
        try {
            const [vacRes, profRes] = await Promise.all([
                fetch("/api/vacancies", { cache: "no-store" }),
                fetch("/api/professions", { cache: "no-store" }),
            ]);
            if (vacRes.ok && profRes.ok) {
                const vacData = await vacRes.json();
                const profData = await profRes.json();
                if (vacData && Array.isArray(vacData.vacancies)) {
                    state.serverAvailable = true;
                    state.allVacancies = vacData.vacancies;
                    if (Array.isArray(profData.professions) && profData.professions.length > 0) {
                        state.professions = profData.professions;
                    }
                    if (vacData.last_updated) {
                        el.lastUpdatedBadge.textContent = `Обновлено: ${vacData.last_updated}`;
                    }
                    if (vacData.exchange_rates) {
                        state.exchangeRates = vacData.exchange_rates;
                    } else {
                        try {
                            const ratesRes = await fetch("/api/rates", { cache: "no-store" });
                            if (ratesRes.ok) {
                                state.exchangeRates = await ratesRes.json();
                            }
                        } catch (_rateErr) {
                            // Если /api/rates недоступен, оставляем exchangeRates.available = false
                        }
                    }
                }
            }
        } catch (_err) {
            state.serverAvailable = false;
        }
    }

    if (!state.serverAvailable) {
        await loadStaticFallback();
    }

    updateConnectionUI();
    renderProfessionsControls();
    refreshDashboard();
}

function updateConnectionUI() {
    if (state.serverAvailable) {
        el.modeBadge.textContent = "API-сервер активен";
        el.offlineBanner.classList.add("is-hidden");
        el.reloadDbBtn.disabled = false;
        el.parseRunBtn.disabled = false;
        el.addProfessionBtn.disabled = false;
        el.newProfessionInput.disabled = false;
        el.parseBtnLabel.textContent = "Собрать вакансии";
        setParseStatus("Выберите специальность и площадку для сбора.", "");
    } else {
        el.modeBadge.textContent = state.staticFallbackLoaded
            ? "Автономный режим (локальный JSON)"
            : "Автономный режим (без API)";
        el.offlineBanner.classList.remove("is-hidden");
        el.reloadDbBtn.disabled = true;
        el.parseRunBtn.disabled = true;
        el.addProfessionBtn.disabled = true;
        el.newProfessionInput.disabled = true;
        el.parseBtnLabel.textContent = "Требуется сервер";
        if (state.staticFallbackLoaded) {
            setParseStatus(
                `Загружена локальная база (${state.allVacancies.length} вак.). Для парсинга запустите start_web.bat или python server.py.`,
                "accent"
            );
        } else {
            setParseStatus("Запустите start_web.bat / python server.py или загрузите vacancies.json.", "");
        }
    }
}

async function reloadFromServer() {
    if (!state.serverAvailable) {
        return;
    }
    setParseStatus("Повторная загрузка базы из data/vacancies.json...", "accent");
    try {
        const res = await fetch("/api/reload", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ format: "json" }),
        });
        const data = await res.json();
        if (!res.ok) {
            setParseStatus(data.error || "Ошибка перезагрузки базы.", "error");
            return;
        }
        state.allVacancies = Array.isArray(data.vacancies) ? data.vacancies : [];
        if (data.last_updated) {
            el.lastUpdatedBadge.textContent = `Обновлено: ${data.last_updated}`;
        }
        if (data.exchange_rates) {
            state.exchangeRates = data.exchange_rates;
        }
        refreshDashboard();
        setParseStatus(`База обновлена с диска: ${state.allVacancies.length} вакансий.`, "accent");
    } catch (err) {
        setParseStatus(`Ошибка сети: ${err.message}`, "error");
    }
}

function handleLocalJsonUpload(event) {
    const file = event.target.files[0];
    if (!file) {
        return;
    }
    const reader = new FileReader();
    reader.onload = () => {
        try {
            const parsed = JSON.parse(String(reader.result));
            if (!Array.isArray(parsed)) {
                setParseStatus("Некорректный JSON: ожидался список вакансий.", "error");
                return;
            }
            state.allVacancies = parsed;
            el.lastUpdatedBadge.textContent = `Файл: ${file.name}`;
            refreshDashboard();
            setParseStatus(`Загружено ${parsed.length} вакансий из файла ${file.name}.`, "accent");
        } catch (_err) {
            setParseStatus("Не удалось прочитать JSON-файл (проверьте формат).", "error");
        }
    };
    reader.readAsText(file, "utf-8");
    event.target.value = "";
}

/* ==========================================================================
   Управление профессиями и запуск парсеров
   ========================================================================== */

function setParseStatus(text, level) {
    el.parseStatus.textContent = text;
    el.parseStatus.className = "parse-status";
    if (level === "accent") {
        el.parseStatus.classList.add("status-accent");
    } else if (level === "error") {
        el.parseStatus.classList.add("status-error");
    }
}

function renderProfessionsControls() {
    const prevValue = el.parseQuerySelect.value;
    el.parseQuerySelect.innerHTML = "";

    const allOpt = document.createElement("option");
    allOpt.value = "";
    allOpt.textContent = "Все запросы";
    el.parseQuerySelect.appendChild(allOpt);

    for (const prof of state.professions) {
        const opt = document.createElement("option");
        opt.value = prof;
        opt.textContent = prof;
        el.parseQuerySelect.appendChild(opt);
    }

    if (prevValue && state.professions.includes(prevValue)) {
        el.parseQuerySelect.value = prevValue;
    } else if (state.professions.length > 0 && prevValue !== "") {
        el.parseQuerySelect.value = state.professions[0];
    }

    renderProfessionsChips();
}

function renderProfessionsChips() {
    el.professionsBar.innerHTML = "";
    const selected = el.parseQuerySelect.value;

    for (const prof of state.professions) {
        const chip = document.createElement("div");
        chip.className = selected === prof ? "prof-chip active" : "prof-chip";

        const selectBtn = document.createElement("button");
        selectBtn.type = "button";
        selectBtn.className = "prof-chip-select";
        selectBtn.textContent = prof;
        selectBtn.addEventListener("click", () => {
            el.parseQuerySelect.value = prof;
            renderProfessionsChips();
        });
        chip.appendChild(selectBtn);

        if (state.serverAvailable) {
            const actions = document.createElement("div");
            actions.className = "prof-chip-actions";

            const editBtn = document.createElement("button");
            editBtn.type = "button";
            editBtn.className = "prof-icon-btn";
            editBtn.title = `Изменить "${prof}"`;
            editBtn.innerHTML = SVG_ICONS.edit;
            editBtn.addEventListener("click", () => editProfession(prof));

            const delBtn = document.createElement("button");
            delBtn.type = "button";
            delBtn.className = "prof-icon-btn delete";
            delBtn.title = `Удалить "${prof}"`;
            delBtn.innerHTML = SVG_ICONS.trash;
            delBtn.addEventListener("click", () => deleteProfession(prof));

            actions.appendChild(editBtn);
            actions.appendChild(delBtn);
            chip.appendChild(actions);
        }

        el.professionsBar.appendChild(chip);
    }
}

async function addProfession(event) {
    event.preventDefault();
    if (!state.serverAvailable) {
        return;
    }
    const name = el.newProfessionInput.value.trim();
    if (!name) {
        setParseStatus("Введите название профессии перед добавлением.", "error");
        return;
    }
    await sendProfessionAction({ action: "add", name }, `Добавлена профессия: ${name}`, name);
    el.newProfessionInput.value = "";
}

async function editProfession(oldName) {
    const nextName = window.prompt("Новое название профессии:", oldName);
    if (nextName === null) {
        return;
    }
    const cleaned = nextName.trim();
    if (!cleaned || cleaned === oldName) {
        return;
    }
    await sendProfessionAction(
        { action: "edit", old_name: oldName, new_name: cleaned },
        `Профессия переименована: ${oldName} -> ${cleaned}`,
        cleaned
    );
}

async function deleteProfession(name) {
    await sendProfessionAction({ action: "delete", name }, `Удалена профессия: ${name}`, null);
}

async function sendProfessionAction(body, successText, selectName) {
    try {
        const res = await fetch("/api/professions", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
        });
        const data = await res.json();
        if (!res.ok) {
            setParseStatus(data.error || "Не удалось обновить список профессий.", "error");
            return;
        }
        state.professions = Array.isArray(data.professions) ? data.professions : state.professions;
        renderProfessionsControls();
        if (selectName && state.professions.includes(selectName)) {
            el.parseQuerySelect.value = selectName;
            renderProfessionsChips();
        }
        setParseStatus(successText, "accent");
    } catch (err) {
        setParseStatus(`Ошибка сети: ${err.message}`, "error");
    }
}

async function runParse() {
    if (!state.serverAvailable) {
        return;
    }
    const query = el.parseQuerySelect.value;
    const source = el.parseSourceSelect.value;
    const pages = parseInt(el.parsePagesSelect.value, 10) || 1;

    el.parseRunBtn.disabled = true;
    el.parseBtnIcon.classList.add("is-spinning");
    el.parseBtnLabel.textContent = "Сбор данных...";
    setParseStatus(`Сбор вакансий (${source}, "${query || "все"}")...`, "accent");

    try {
        const res = await fetch("/api/parse", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ query, source, pages }),
        });
        const data = await res.json();
        if (!res.ok) {
            setParseStatus(data.error || "Ошибка запуска парсера.", "error");
            return;
        }

        state.allVacancies = Array.isArray(data.vacancies) ? data.vacancies : state.allVacancies;
        if (data.last_updated) {
            el.lastUpdatedBadge.textContent = `Обновлено: ${data.last_updated}`;
        }
        if (data.exchange_rates) {
            state.exchangeRates = data.exchange_rates;
        }
        refreshDashboard();

        if (Array.isArray(data.errors) && data.errors.length > 0 && data.fetched === 0) {
            setParseStatus(data.errors[0], "error");
        } else if (Array.isArray(data.errors) && data.errors.length > 0) {
            setParseStatus(`Получено ${data.fetched}, новых ${data.added}. Ошибки: ${data.errors.join("; ")}`, "");
        } else {
            setParseStatus(`Получено: ${data.fetched}, новых: ${data.added}, всего: ${data.total}`, "accent");
        }
    } catch (err) {
        setParseStatus(`Сбой запроса к серверу: ${err.message}`, "error");
    } finally {
        el.parseRunBtn.disabled = false;
        el.parseBtnIcon.classList.remove("is-spinning");
        el.parseBtnLabel.textContent = "Собрать вакансии";
    }
}

/* ==========================================================================
   Метрики, диаграммы, фильтрация и сортировка
   ========================================================================== */

function refreshDashboard() {
    populateSourceFilter();
    buildQuickSkillsCloud();
    updateSalaryRangeUI();
    updateMetrics();
    renderCharts();
    applyFiltersAndRender();
}

function populateSourceFilter() {
    const current = el.sourceFilterSelect.value;
    const sourcesSet = new Set();
    for (const vac of state.allVacancies) {
        if (vac.source) {
            sourcesSet.add(vac.source);
        }
    }
    const sources = Array.from(sourcesSet).sort();

    el.sourceFilterSelect.innerHTML = `<option value="ALL">Все площадки</option>`;
    for (const src of sources) {
        const opt = document.createElement("option");
        opt.value = src;
        opt.textContent = src;
        el.sourceFilterSelect.appendChild(opt);
    }
    if (sources.includes(current)) {
        el.sourceFilterSelect.value = current;
    }
}

function getActiveCurrency() {
    return el.currencySelect.value || "ALL";
}

function getCurrencySymbol(currencyCode) {
    return CURRENCY_SYMBOLS[currencyCode] || currencyCode || "₽";
}

function hasExchangeRates() {
    const er = state.exchangeRates;
    return Boolean(er && er.available && er.rates_to_kgs && Object.keys(er.rates_to_kgs).length > 1);
}

function getMonthlySalary(vac, preferUpper) {
    const hasSal = vac.salary_from !== null || vac.salary_to !== null;
    if (!hasSal) {
        return null;
    }
    let val = preferUpper
        ? (vac.salary_to !== null ? vac.salary_to : vac.salary_from)
        : vac.average_salary;
    if (val === null || val === undefined) {
        return null;
    }
    if (vac.salary_period === "yearly") {
        return val / 12;
    }
    if (vac.salary_period === "hourly") {
        return val * HOURS_PER_MONTH;
    }
    return val;
}

function convertToKgs(amount, currency) {
    if (amount === null || amount === undefined || !hasExchangeRates()) {
        return null;
    }
    const rate = state.exchangeRates.rates_to_kgs[(currency || "RUB").toUpperCase()];
    return rate && rate > 0 ? amount * rate : null;
}

function convertCurrency(amount, fromCurr, toCurr) {
    if (amount === null || amount === undefined) {
        return null;
    }
    const src = (fromCurr || "RUB").toUpperCase();
    const dst = (toCurr || "RUB").toUpperCase();
    if (src === dst) {
        return amount;
    }
    if (!hasExchangeRates()) {
        return null;
    }
    const srcRate = state.exchangeRates.rates_to_kgs[src];
    const dstRate = state.exchangeRates.rates_to_kgs[dst];
    if (!srcRate || !dstRate || srcRate <= 0 || dstRate <= 0) {
        return null;
    }
    return (amount * srcRate) / dstRate;
}

function updateRatesUI() {
    const selectedCurr = getActiveCurrency();
    const available = hasExchangeRates();
    const er = state.exchangeRates || {};

    if (available) {
        const modeText = er.status === "live" ? "онлайн" : "локальный кеш";
        const datePart = er.rate_date ? ` от ${er.rate_date}` : "";
        const fetchPart = er.fetched_at ? ` (обращение: ${er.fetched_at})` : "";
        el.ratesBadge.textContent = `Курсы НБКР${datePart} [${modeText}]${fetchPart}`;
        el.ratesBadge.className = "parse-status status-accent";
    } else {
        el.ratesBadge.textContent = selectedCurr === "ALL"
            ? "Сайт курсов НБКР недоступен: фильтр по мин. з/п для «Все валюты» отключён."
            : "Курсы НБКР недоступны: фильтрация выполняется только в выбранной валюте.";
        el.ratesBadge.className = "parse-status status-error";
    }

    const disableCrossCurrencyFilter = selectedCurr === "ALL" && !available;
    el.minSalaryRange.disabled = disableCrossCurrencyFilter;
    el.minSalaryInput.disabled = disableCrossCurrencyFilter;
}

function updateSalaryRangeUI() {
    updateRatesUI();
    const currency = getActiveCurrency();
    const symbol = getCurrencySymbol(currency);

    if (currency === "ALL" && !hasExchangeRates()) {
        el.minSalaryValue.textContent = "Отключён (нет курсов)";
        return;
    }

    // Для USD/EUR шаг слайдера меньше, чтобы удобно выбирать вилку
    if (currency === "USD" || currency === "EUR") {
        el.minSalaryRange.max = "200000";
        el.minSalaryRange.step = "500";
    } else if (currency === "UZS") {
        el.minSalaryRange.max = "50000000";
        el.minSalaryRange.step = "500000";
    } else {
        el.minSalaryRange.max = "450000";
        el.minSalaryRange.step = "10000";
    }

    const raw = el.minSalaryInput.value.trim();
    const value = raw === "" ? 0 : Number(raw);
    if (Number.isNaN(value) || value < 0) {
        el.minSalaryValue.textContent = "Ошибка";
        return;
    }

    el.minSalaryRange.value = String(Math.min(value, Number(el.minSalaryRange.max)));
    el.minSalaryValue.textContent = value === 0 ? "Любая" : `от ${value.toLocaleString("ru-RU")} ${symbol}`;
}

function updateMetrics() {
    const total = state.allVacancies.length;
    el.statTotalCount.textContent = String(total);

    // Разделяем месячные, годовые и почасовые зарплаты, чтобы не смешивать их на карточках KPI
    const selectedCurr = getActiveCurrency();
    const monthlyByCurr = {};
    const yearlyByCurr = {};
    const hourlyByCurr = {};
    let remoteCount = 0;

    for (const vac of state.allVacancies) {
        const loc = (vac.location || "").toLowerCase();
        if (loc.includes("удален") || loc.includes("удалён") || loc.includes("remote")) {
            remoteCount += 1;
        }
        if (vac.average_salary !== null && vac.average_salary !== undefined) {
            const curr = vac.currency || "RUB";
            let bucket = monthlyByCurr;
            if (vac.salary_period === "yearly") {
                bucket = yearlyByCurr;
            } else if (vac.salary_period === "hourly") {
                bucket = hourlyByCurr;
            }
            if (!bucket[curr]) {
                bucket[curr] = [];
            }
            bucket[curr].push(vac.average_salary);
        }
    }

    let displayCurr = selectedCurr !== "ALL" ? selectedCurr : "RUB";
    let displayPeriod = "monthly";

    if (selectedCurr === "ALL") {
        if (!monthlyByCurr["RUB"]) {
            const monthlyKeys = Object.keys(monthlyByCurr);
            const yearlyKeys = Object.keys(yearlyByCurr);
            const hourlyKeys = Object.keys(hourlyByCurr);
            if (monthlyKeys.length > 0) {
                displayCurr = monthlyKeys[0];
            } else if (yearlyKeys.length > 0) {
                displayCurr = yearlyKeys[0];
                displayPeriod = "yearly";
            } else if (hourlyKeys.length > 0) {
                displayCurr = hourlyKeys[0];
                displayPeriod = "hourly";
            }
        }
    } else if (!monthlyByCurr[displayCurr]) {
        if (yearlyByCurr[displayCurr]) {
            displayPeriod = "yearly";
        } else if (hourlyByCurr[displayCurr]) {
            displayPeriod = "hourly";
        }
    }

    let salaries = monthlyByCurr[displayCurr] || [];
    let periodTag = "мес.";
    if (displayPeriod === "yearly") {
        salaries = yearlyByCurr[displayCurr] || [];
        periodTag = "год";
    } else if (displayPeriod === "hourly") {
        salaries = hourlyByCurr[displayCurr] || [];
        periodTag = "час";
    }
    const symbol = getCurrencySymbol(displayCurr);
    el.statAvgLabel.textContent = `Средняя з/п (${displayCurr} / ${periodTag})`;
    el.statMaxLabel.textContent = `Максимум (${displayCurr} / ${periodTag})`;

    if (salaries.length > 0) {
        let sum = 0;
        let maxVal = salaries[0];
        for (const num of salaries) {
            sum += num;
            if (num > maxVal) {
                maxVal = num;
            }
        }
        const avgVal = Math.round(sum / salaries.length);
        el.statAvgSalary.textContent = `${avgVal.toLocaleString("ru-RU")} ${symbol}`;
        el.statMaxSalary.textContent = `${Math.round(maxVal).toLocaleString("ru-RU")} ${symbol}`;
    } else {
        el.statAvgSalary.textContent = "—";
        el.statMaxSalary.textContent = "—";
    }

    const remotePercent = total > 0 ? Math.round((remoteCount / total) * 100) : 0;
    el.statRemotePercent.textContent = `${remotePercent}%`;
}

function countFrequencies(vacancies) {
    const skills = {};
    const sources = {};
    for (const vac of vacancies) {
        if (vac.source) {
            sources[vac.source] = (sources[vac.source] || 0) + 1;
        }
        for (const skill of vac.skills || []) {
            const clean = String(skill).trim();
            if (clean) {
                skills[clean] = (skills[clean] || 0) + 1;
            }
        }
    }
    return { skills, sources };
}

function renderBarChart(container, entries) {
    container.innerHTML = "";
    if (entries.length === 0) {
        const empty = document.createElement("div");
        empty.className = "chart-empty";
        empty.textContent = "Недостаточно данных";
        container.appendChild(empty);
        return;
    }

    let maxCount = 1;
    for (const [, count] of entries) {
        if (count > maxCount) {
            maxCount = count;
        }
    }

    for (const [label, count] of entries) {
        const row = document.createElement("div");
        row.className = "bar-row";

        const labelEl = document.createElement("span");
        labelEl.className = "bar-label";
        labelEl.title = label;
        labelEl.textContent = label;

        const track = document.createElement("div");
        track.className = "bar-track";
        const fill = document.createElement("div");
        fill.className = "bar-fill";
        fill.style.width = `${Math.round((count / maxCount) * 100)}%`;
        track.appendChild(fill);

        const countEl = document.createElement("span");
        countEl.className = "bar-count";
        countEl.textContent = String(count);

        row.appendChild(labelEl);
        row.appendChild(track);
        row.appendChild(countEl);
        container.appendChild(row);
    }
}

function renderCharts() {
    const { skills, sources } = countFrequencies(state.allVacancies);
    const topSkills = Object.entries(skills).sort((a, b) => b[1] - a[1]).slice(0, 6);
    const topSources = Object.entries(sources).sort((a, b) => b[1] - a[1]);

    renderBarChart(el.skillsChart, topSkills);
    renderBarChart(el.sourcesChart, topSources);
}

function buildQuickSkillsCloud() {
    const { skills } = countFrequencies(state.allVacancies);
    const topSkills = Object.entries(skills).sort((a, b) => b[1] - a[1]).slice(0, 12);
    el.quickSkillsContainer.innerHTML = "";

    for (const [skill, count] of topSkills) {
        const tag = document.createElement("button");
        tag.type = "button";
        tag.className = state.selectedSkill === skill ? "skill-tag active" : "skill-tag";
        tag.textContent = `${skill} (${count})`;

        tag.addEventListener("click", () => {
            state.selectedSkill = state.selectedSkill === skill ? null : skill;
            buildQuickSkillsCloud();
            applyFiltersAndRender();
        });
        el.quickSkillsContainer.appendChild(tag);
    }
}

function matchesSearch(vac, queryText) {
    if (!queryText) {
        return true;
    }
    const fields = [vac.title, vac.company, vac.location, vac.source];
    for (const field of fields) {
        if ((field || "").toLowerCase().includes(queryText)) {
            return true;
        }
    }
    for (const skill of vac.skills || []) {
        if (String(skill).toLowerCase().includes(queryText)) {
            return true;
        }
    }
    return false;
}

function applyFiltersAndRender() {
    const queryText = (el.searchQuery.value || "").toLowerCase().trim();
    const selectedSource = el.sourceFilterSelect.value;
    const selectedCurrency = getActiveCurrency();
    const includeNoSalary = el.includeNoSalaryCheck.checked;
    const sortMode = el.sortSelect.value;

    const rawMin = el.minSalaryInput.value.trim();
    let minSalary = 0;
    if (rawMin !== "") {
        const parsed = Number(rawMin);
        if (Number.isNaN(parsed) || parsed < 0) {
            el.salaryInputError.textContent = "Минимальная зарплата не может быть отрицательной.";
            el.salaryInputError.classList.remove("is-hidden");
            return;
        }
        minSalary = Math.floor(parsed);
    }
    el.salaryInputError.classList.add("is-hidden");

    const result = [];
    for (const vac of state.allVacancies) {
        if (!matchesSearch(vac, queryText)) {
            continue;
        }
        if (selectedSource !== "ALL" && vac.source !== selectedSource) {
            continue;
        }
        if (selectedCurrency !== "ALL" && vac.currency !== selectedCurrency) {
            continue;
        }
        if (state.selectedSkill) {
            let hasSkill = false;
            for (const s of vac.skills || []) {
                if (String(s).toLowerCase() === state.selectedSkill.toLowerCase()) {
                    hasSkill = true;
                    break;
                }
            }
            if (!hasSkill) {
                continue;
            }
        }

        const applySalaryFilter = !(selectedCurrency === "ALL" && !hasExchangeRates()) && minSalary > 0;
        const hasSalary = vac.salary_from !== null || vac.salary_to !== null;
        if (applySalaryFilter) {
            if (!hasSalary) {
                if (!includeNoSalary) {
                    continue;
                }
            } else if (selectedCurrency === "ALL" && hasExchangeRates()) {
                const monthlyUpper = getMonthlySalary(vac, true);
                const inRub = convertCurrency(monthlyUpper, vac.currency, "RUB");
                if (inRub !== null && inRub < minSalary) {
                    continue;
                }
            } else {
                const candidate = vac.salary_to !== null ? vac.salary_to : vac.salary_from;
                if (candidate < minSalary) {
                    continue;
                }
            }
        } else if (!hasSalary && !includeNoSalary) {
            continue;
        }

        result.push(vac);
    }

    result.sort((a, b) => compareVacancies(a, b, sortMode));
    state.filteredVacancies = result;
    renderVacancies();
}

function compareVacancies(a, b, sortMode) {
    if (sortMode === "salary_desc" || sortMode === "salary_asc") {
        const useRates = hasExchangeRates();
        const getSortVal = (vac, fallback) => {
            if (vac.average_salary === null || vac.average_salary === undefined) {
                return fallback;
            }
            if (useRates) {
                const monthlyVal = getMonthlySalary(vac, false);
                const kgsVal = convertToKgs(monthlyVal, vac.currency);
                if (kgsVal !== null) {
                    return kgsVal;
                }
            }
            return vac.average_salary;
        };
        if (sortMode === "salary_desc") {
            return getSortVal(b, -Infinity) - getSortVal(a, -Infinity);
        }
        return getSortVal(a, Infinity) - getSortVal(b, Infinity);
    }
    if (sortMode === "title_asc") {
        return (a.title || "").localeCompare(b.title || "", "ru");
    }
    if (sortMode === "company_asc") {
        return (a.company || "").localeCompare(b.company || "", "ru");
    }
    if (sortMode === "source_asc") {
        return (a.source || "").localeCompare(b.source || "", "ru");
    }
    return 0;
}

function renderVacancies() {
    el.visibleCount.textContent = String(state.filteredVacancies.length);
    el.vacanciesList.innerHTML = "";

    if (state.filteredVacancies.length === 0) {
        el.emptyStateText.textContent = state.allVacancies.length === 0
            ? "База вакансий пуста. Запустите парсинг или загрузите data/vacancies.json."
            : "По текущим фильтрам ничего не найдено. Попробуйте сбросить фильтры.";
        el.emptyState.style.display = "flex";
        return;
    }

    el.emptyState.style.display = "none";

    for (const vac of state.filteredVacancies) {
        const card = document.createElement("article");
        card.className = "vacancy-item";

        const hasSal = vac.salary_from !== null || vac.salary_to !== null;
        const salaryClass = hasSal ? "salary-badge" : "salary-badge no-salary";

        let skillsHtml = "";
        const previewSkills = (vac.skills || []).slice(0, 6);
        for (const skill of previewSkills) {
            skillsHtml += `<span class="skill-chip">${escapeHtml(skill)}</span>`;
        }

        card.innerHTML = `
            <div class="vacancy-item-header">
                <div>
                    <h3 class="vacancy-title">${escapeHtml(vac.title)}</h3>
                    <div class="company-meta">
                        <span class="company-name">${escapeHtml(vac.company)}</span>
                        <span class="source-badge">${escapeHtml(vac.source || "Не указан")}</span>
                        <span>${escapeHtml(vac.location || "Не указано")}</span>
                    </div>
                </div>
                <div class="${salaryClass}">${escapeHtml(vac.salary_formatted || "Зарплата не указана")}</div>
            </div>
            <div class="skills-list">${skillsHtml}</div>
            <div class="vacancy-footer">
                <span>${escapeHtml(vac.date || "Актуальная")}</span>
                <button type="button" class="btn-link">
                    <span>Подробнее</span>
                    ${SVG_ICONS.arrowUpRight}
                </button>
            </div>
        `;

        card.addEventListener("click", () => openModal(vac));
        el.vacanciesList.appendChild(card);
    }
}

/* ==========================================================================
   Модальное окно и экспорт в CSV
   ========================================================================== */

function openModal(vac) {
    el.modalCompany.textContent = vac.company || "Компания не указана";
    el.modalTitle.textContent = vac.title || "Без названия";
    el.modalSalary.textContent = vac.salary_formatted || "Зарплата не указана";
    el.modalLocation.textContent = vac.location || "Не указано";
    el.modalDate.textContent = vac.date || "Не указана";
    el.modalSource.textContent = vac.source || "Не указан";

    el.modalSkills.innerHTML = "";
    for (const skill of vac.skills || []) {
        const chip = document.createElement("span");
        chip.className = "skill-chip";
        chip.textContent = skill;
        el.modalSkills.appendChild(chip);
    }

    if (vac.link) {
        el.modalExternalLink.href = vac.link;
        el.modalExternalLink.style.display = "inline-flex";
    } else {
        el.modalExternalLink.style.display = "none";
    }

    el.vacancyModal.style.display = "flex";
}

function closeModal() {
    el.vacancyModal.style.display = "none";
}

function exportFilteredCsv() {
    if (state.filteredVacancies.length === 0) {
        setParseStatus("Нет вакансий для экспорта в CSV.", "error");
        return;
    }

    const headers = [
        "ID", "Название вакансии", "Компания", "Зарплата от", "Зарплата до",
        "Валюта", "Период зарплаты", "Отображение зарплаты", "Стек навыков", "Город / Формат", "Источник", "Ссылка",
    ];
    const lines = [headers.join(";")];

    for (const v of state.filteredVacancies) {
        const hasSalary = v.salary_from !== null || v.salary_to !== null;
        let periodLabel = "";
        if (hasSalary) {
            if (v.salary_period === "yearly") {
                periodLabel = "год";
            } else if (v.salary_period === "hourly") {
                periodLabel = "час";
            } else {
                periodLabel = "мес.";
            }
        }
        const row = [
            `"${escapeCsv(v.id)}"`,
            `"${escapeCsv(v.title)}"`,
            `"${escapeCsv(v.company)}"`,
            v.salary_from !== null ? v.salary_from : "",
            v.salary_to !== null ? v.salary_to : "",
            `"${escapeCsv(v.currency || "RUB")}"`,
            `"${escapeCsv(periodLabel)}"`,
            `"${escapeCsv(v.salary_formatted)}"`,
            `"${escapeCsv((v.skills || []).join(", "))}"`,
            `"${escapeCsv(v.location)}"`,
            `"${escapeCsv(v.source)}"`,
            `"${escapeCsv(v.link)}"`,
        ];
        lines.push(row.join(";"));
    }

    const csvContent = "\uFEFF" + lines.join("\r\n");
    const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `dev_job_parser_${Date.now()}.csv`;
    link.click();
    URL.revokeObjectURL(url);
}

function resetFilters() {
    el.searchQuery.value = "";
    el.sourceFilterSelect.value = "ALL";
    el.currencySelect.value = "ALL";
    el.minSalaryRange.value = "0";
    el.minSalaryInput.value = "";
    el.salaryInputError.classList.add("is-hidden");
    el.includeNoSalaryCheck.checked = true;
    el.sortSelect.value = "salary_desc";
    state.selectedSkill = null;

    updateSalaryRangeUI();
    updateMetrics();
    buildQuickSkillsCloud();
    applyFiltersAndRender();
}

/* ==========================================================================
   Привязка обработчиков событий и утилиты
   ========================================================================== */

function bindEvents() {
    el.themeToggleBtn.addEventListener("click", toggleTheme);
    el.reloadDbBtn.addEventListener("click", reloadFromServer);
    el.exportCsvBtn.addEventListener("click", exportFilteredCsv);
    el.loadJsonFileBtn.addEventListener("click", () => el.jsonFileInput.click());
    el.jsonFileInput.addEventListener("change", handleLocalJsonUpload);

    el.parseQuerySelect.addEventListener("change", renderProfessionsChips);
    el.parseSourceSelect.addEventListener("change", () => {
        el.parsePagesSelect.disabled = el.parseSourceSelect.value === "local";
    });
    el.professionAddForm.addEventListener("submit", addProfession);
    el.parseRunBtn.addEventListener("click", runParse);

    el.minSalaryRange.addEventListener("input", () => {
        const val = Number(el.minSalaryRange.value) || 0;
        el.minSalaryInput.value = val === 0 ? "" : String(val);
        updateSalaryRangeUI();
        applyFiltersAndRender();
    });

    el.minSalaryInput.addEventListener("input", () => {
        updateSalaryRangeUI();
        applyFiltersAndRender();
    });

    el.currencySelect.addEventListener("change", () => {
        updateSalaryRangeUI();
        updateMetrics();
        applyFiltersAndRender();
    });

    el.searchQuery.addEventListener("input", debounce(applyFiltersAndRender, 180));
    el.sourceFilterSelect.addEventListener("change", applyFiltersAndRender);
    el.includeNoSalaryCheck.addEventListener("change", applyFiltersAndRender);
    el.sortSelect.addEventListener("change", applyFiltersAndRender);
    el.resetFiltersBtn.addEventListener("click", resetFilters);
    el.emptyResetBtn.addEventListener("click", resetFilters);

    el.modalCloseBtn.addEventListener("click", closeModal);
    el.vacancyModal.addEventListener("click", (event) => {
        if (event.target === el.vacancyModal) {
            closeModal();
        }
    });
    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && el.vacancyModal.style.display === "flex") {
            closeModal();
        }
    });
}

function escapeCsv(value) {
    return String(value || "").replace(/"/g, '""');
}

function escapeHtml(text) {
    if (!text) {
        return "";
    }
    return String(text)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

function debounce(fn, delay) {
    let timer;
    return function (...args) {
        clearTimeout(timer);
        timer = setTimeout(() => fn.apply(this, args), delay);
    };
}
