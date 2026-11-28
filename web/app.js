document.addEventListener("DOMContentLoaded", () => {
    let allVacancies = Array.isArray(window.VACANCIES) ? window.VACANCIES : [];
    let professions = Array.isArray(window.PROFESSIONS) && window.PROFESSIONS.length
        ? window.PROFESSIONS
        : ["Python", "Backend", "Frontend", "Data Science", "DevOps", "QA"];
    let filteredVacancies = [];
    let selectedSkillTag = null;
    let serverAvailable = false;

    const modeBadge = document.getElementById("modeBadge");
    const lastUpdatedBadge = document.getElementById("lastUpdatedBadge");
    const exportCsvBtn = document.getElementById("exportCsvBtn");

    const parseQuerySelect = document.getElementById("parseQuerySelect");
    const parseSourceSelect = document.getElementById("parseSourceSelect");
    const parsePagesSelect = document.getElementById("parsePagesSelect");
    const parseRunBtn = document.getElementById("parseRunBtn");
    const parseBtnIcon = document.getElementById("parseBtnIcon");
    const parseBtnLabel = document.getElementById("parseBtnLabel");
    const parseStatus = document.getElementById("parseStatus");
    const professionsBar = document.getElementById("professionsBar");
    const professionAddForm = document.getElementById("professionAddForm");
    const newProfessionInput = document.getElementById("newProfessionInput");
    const addProfessionBtn = document.getElementById("addProfessionBtn");

    const statTotalCount = document.getElementById("statTotalCount");
    const statAvgSalary = document.getElementById("statAvgSalary");
    const statMaxSalary = document.getElementById("statMaxSalary");
    const statRemotePercent = document.getElementById("statRemotePercent");
    const skillsChart = document.getElementById("skillsChart");
    const sourcesChart = document.getElementById("sourcesChart");

    const searchQuery = document.getElementById("searchQuery");
    const sourceFilterSelect = document.getElementById("sourceFilterSelect");
    const minSalaryRange = document.getElementById("minSalaryRange");
    const minSalaryInput = document.getElementById("minSalaryInput");
    const minSalaryValue = document.getElementById("minSalaryValue");
    const currencySelect = document.getElementById("currencySelect");
    const includeNoSalaryCheck = document.getElementById("includeNoSalaryCheck");
    const sortSelect = document.getElementById("sortSelect");
    const resetFiltersBtn = document.getElementById("resetFiltersBtn");
    const emptyResetBtn = document.getElementById("emptyResetBtn");
    const quickSkillsContainer = document.getElementById("quickSkillsContainer");

    const vacanciesList = document.getElementById("vacanciesList");
    const visibleCount = document.getElementById("visibleCount");
    const emptyState = document.getElementById("emptyState");
    const emptyStateText = document.getElementById("emptyStateText");

    const vacancyModal = document.getElementById("vacancyModal");
    const modalCloseBtn = document.getElementById("modalCloseBtn");
    const modalCompany = document.getElementById("modalCompany");
    const modalTitle = document.getElementById("modalTitle");
    const modalSalary = document.getElementById("modalSalary");
    const modalLocation = document.getElementById("modalLocation");
    const modalDate = document.getElementById("modalDate");
    const modalSource = document.getElementById("modalSource");
    const modalSkills = document.getElementById("modalSkills");
    const modalExternalLink = document.getElementById("modalExternalLink");

    const SVG_ICONS = {
        edit: `<svg class="icon icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 20h9"></path><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"></path></svg>`,
        trash: `<svg class="icon icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"></path><path d="M10 11v6"></path><path d="M14 11v6"></path></svg>`,
        arrowUpRight: `<svg class="icon icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><line x1="7" y1="17" x2="17" y2="7"></line><polyline points="7 7 17 7 17 17"></polyline></svg>`
    };

    bootstrap();

    async function bootstrap() {
        if (window.LAST_UPDATED) {
            lastUpdatedBadge.textContent = `Обновлено: ${window.LAST_UPDATED}`;
        }

        const isHttp = window.location.protocol === "http:" || window.location.protocol === "https:";
        if (isHttp) {
            try {
                const [vacRes, profRes] = await Promise.all([
                    fetch("/api/vacancies", { cache: "no-store" }),
                    fetch("/api/professions", { cache: "no-store" })
                ]);

                if (vacRes.ok && profRes.ok) {
                    const vacData = await vacRes.json();
                    const profData = await profRes.json();
                    serverAvailable = true;
                    allVacancies = Array.isArray(vacData.vacancies) ? vacData.vacancies : [];
                    professions = Array.isArray(profData.professions) ? profData.professions : professions;
                    if (vacData.last_updated) {
                        lastUpdatedBadge.textContent = `Обновлено: ${vacData.last_updated}`;
                    }
                }
            } catch (_err) {
                serverAvailable = false;
            }
        }

        configureServerMode();
        renderProfessionsControls();
        refreshView();
    }

    function configureServerMode() {
        if (serverAvailable) {
            modeBadge.textContent = "API-сервер активен";
            parseRunBtn.classList.remove("btn-info-mode");
            parseRunBtn.classList.add("btn-primary");
            parseBtnLabel.textContent = "Обновить вакансии";
            setParseStatus("Выберите профессию и площадку для обновления.", "");
        } else {
            modeBadge.textContent = "Автономный режим (data.js)";
            parseRunBtn.classList.remove("btn-primary");
            parseRunBtn.classList.add("btn-info-mode");
            parseBtnLabel.textContent = "Требуется сервер";
            addProfessionBtn.disabled = true;
            newProfessionInput.disabled = true;
            setParseStatus("Страница открыта из файла. Для парсинга запустите: python server.py", "warn");
        }
    }

    function setParseStatus(text, level) {
        parseStatus.textContent = text;
        parseStatus.className = "parse-status";
        if (level === "accent") parseStatus.classList.add("status-accent");
        if (level === "warn") parseStatus.classList.add("status-warn");
        if (level === "error") parseStatus.classList.add("status-error");
    }

    function setLoadingState(loading) {
        parseRunBtn.disabled = loading;
        if (loading) {
            parseBtnIcon.classList.add("is-spinning");
            parseBtnLabel.textContent = "Загрузка...";
        } else {
            parseBtnIcon.classList.remove("is-spinning");
            parseBtnLabel.textContent = serverAvailable ? "Обновить вакансии" : "Требуется сервер";
        }
    }

    function renderProfessionsControls() {
        const previousSelection = parseQuerySelect.value;
        parseQuerySelect.innerHTML = "";

        const allOption = document.createElement("option");
        allOption.value = "";
        allOption.textContent = "Все запросы";
        parseQuerySelect.appendChild(allOption);

        professions.forEach(prof => {
            const option = document.createElement("option");
            option.value = prof;
            option.textContent = prof;
            parseQuerySelect.appendChild(option);
        });

        if (previousSelection && professions.includes(previousSelection)) {
            parseQuerySelect.value = previousSelection;
        } else if (professions.length > 0 && previousSelection !== "") {
            parseQuerySelect.value = professions[0];
        }

        renderProfessionsChips();
    }

    function renderProfessionsChips() {
        professionsBar.innerHTML = "";
        const selected = parseQuerySelect.value;

        professions.forEach(prof => {
            const chip = document.createElement("div");
            chip.className = `prof-chip${selected === prof ? " active" : ""}`;

            const selectBtn = document.createElement("button");
            selectBtn.type = "button";
            selectBtn.className = "prof-chip-select";
            selectBtn.textContent = prof;
            selectBtn.addEventListener("click", () => {
                parseQuerySelect.value = prof;
                renderProfessionsChips();
            });
            chip.appendChild(selectBtn);

            if (serverAvailable) {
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

            professionsBar.appendChild(chip);
        });
    }

    parseQuerySelect.addEventListener("change", renderProfessionsChips);

    parseSourceSelect.addEventListener("change", () => {
        parsePagesSelect.disabled = parseSourceSelect.value === "local";
    });

    professionAddForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        if (!serverAvailable) {
            setParseStatus("Редактирование доступно при запущенном python server.py", "warn");
            return;
        }

        const name = newProfessionInput.value.trim();
        if (!name) return;

        try {
            const res = await fetch("/api/professions", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ action: "add", name })
            });
            const data = await res.json();
            if (!res.ok) {
                setParseStatus(data.error || "Ошибка добавления профессии", "error");
                return;
            }
            professions = data.professions || professions;
            newProfessionInput.value = "";
            renderProfessionsControls();
            parseQuerySelect.value = name;
            renderProfessionsChips();
            setParseStatus(`Добавлена профессия: ${name}`, "accent");
        } catch (err) {
            setParseStatus(`Ошибка сети: ${err.message}`, "error");
        }
    });

    async function editProfession(oldName) {
        const nextName = window.prompt("Новое название профессии:", oldName);
        if (nextName === null) return;
        const cleaned = nextName.trim();
        if (!cleaned || cleaned === oldName) return;

        try {
            const res = await fetch("/api/professions", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ action: "edit", old_name: oldName, new_name: cleaned })
            });
            const data = await res.json();
            if (!res.ok) {
                setParseStatus(data.error || "Не удалось обновить профессию", "error");
                return;
            }
            professions = data.professions || professions;
            renderProfessionsControls();
            parseQuerySelect.value = cleaned;
            renderProfessionsChips();
            setParseStatus(`Обновлено: ${oldName} -> ${cleaned}`, "accent");
        } catch (err) {
            setParseStatus(`Ошибка сети: ${err.message}`, "error");
        }
    }

    async function deleteProfession(name) {
        try {
            const res = await fetch("/api/professions", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ action: "delete", name })
            });
            const data = await res.json();
            if (!res.ok) {
                setParseStatus(data.error || "Не удалось удалить профессию", "error");
                return;
            }
            professions = data.professions || [];
            renderProfessionsControls();
            setParseStatus(`Удалена профессия: ${name}`, "");
        } catch (err) {
            setParseStatus(`Ошибка сети: ${err.message}`, "error");
        }
    }

    parseRunBtn.addEventListener("click", async () => {
        if (!serverAvailable) {
            setParseStatus("Сервер не запущен. Выполните в терминале: python server.py", "warn");
            return;
        }

        const query = parseQuerySelect.value;
        const source = parseSourceSelect.value;
        const pages = parseInt(parsePagesSelect.value, 10) || 1;

        setLoadingState(true);
        setParseStatus(`Сбор данных (${source}, "${query || "все"}")...`, "accent");

        try {
            const res = await fetch("/api/parse", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ query, source, pages })
            });
            const data = await res.json();
            if (!res.ok) {
                setParseStatus(data.error || "Ошибка запуска парсера", "error");
                return;
            }

            allVacancies = Array.isArray(data.vacancies) ? data.vacancies : allVacancies;
            if (data.last_updated) {
                lastUpdatedBadge.textContent = `Обновлено: ${data.last_updated}`;
            }
            refreshView();

            if (Array.isArray(data.errors) && data.errors.length > 0 && data.fetched === 0) {
                setParseStatus(data.errors[0], "error");
            } else if (Array.isArray(data.errors) && data.errors.length > 0) {
                setParseStatus(
                    `Получено ${data.fetched}, добавлено ${data.added}. Частичные ошибки: ${data.errors.join("; ")}`,
                    "warn"
                );
            } else {
                setParseStatus(`Получено: ${data.fetched}, добавлено новых: ${data.added}, всего: ${data.total}`, "accent");
            }
        } catch (err) {
            setParseStatus(`Сбой запроса к серверу: ${err.message}`, "error");
        } finally {
            setLoadingState(false);
        }
    });

    function refreshView() {
        populateSourceFilter();
        buildQuickSkillsCloud();
        updateGlobalMetrics();
        renderCharts();
        applyFiltersAndRender();
    }

    function populateSourceFilter() {
        const currentVal = sourceFilterSelect.value;
        const uniqueSources = Array.from(new Set(allVacancies.map(v => v.source).filter(Boolean))).sort();

        sourceFilterSelect.innerHTML = `<option value="ALL">Все площадки</option>`;
        uniqueSources.forEach(src => {
            const opt = document.createElement("option");
            opt.value = src;
            opt.textContent = src;
            sourceFilterSelect.appendChild(opt);
        });

        if (uniqueSources.includes(currentVal)) {
            sourceFilterSelect.value = currentVal;
        }
    }

    function updateGlobalMetrics() {
        const total = allVacancies.length;
        statTotalCount.textContent = total;

        const rubSalaries = allVacancies
            .filter(v => v.currency === "RUB" && v.average_salary)
            .map(v => v.average_salary);

        if (rubSalaries.length > 0) {
            const avg = Math.round(rubSalaries.reduce((a, b) => a + b, 0) / rubSalaries.length);
            const max = Math.round(Math.max(...rubSalaries));
            statAvgSalary.textContent = `${avg.toLocaleString("ru-RU")} ₽`;
            statMaxSalary.textContent = `${max.toLocaleString("ru-RU")} ₽`;
        } else {
            statAvgSalary.textContent = "—";
            statMaxSalary.textContent = "—";
        }

        const remoteCount = allVacancies.filter(v => {
            const loc = (v.location || "").toLowerCase();
            return loc.includes("удален") || loc.includes("удалён") || loc.includes("remote");
        }).length;
        const remotePercent = total > 0 ? Math.round((remoteCount / total) * 100) : 0;
        statRemotePercent.textContent = `${remotePercent}%`;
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

        const maxVal = Math.max(...entries.map(([, count]) => count), 1);
        entries.forEach(([label, count]) => {
            const row = document.createElement("div");
            row.className = "bar-row";

            const nameEl = document.createElement("span");
            nameEl.className = "bar-label";
            nameEl.title = label;
            nameEl.textContent = label;

            const track = document.createElement("div");
            track.className = "bar-track";
            const fill = document.createElement("div");
            fill.className = "bar-fill";
            fill.style.width = `${Math.round((count / maxVal) * 100)}%`;
            track.appendChild(fill);

            const countEl = document.createElement("span");
            countEl.className = "bar-count";
            countEl.textContent = count;

            row.appendChild(nameEl);
            row.appendChild(track);
            row.appendChild(countEl);
            container.appendChild(row);
        });
    }

    function renderCharts() {
        const skillCounts = {};
        const sourceCounts = {};

        allVacancies.forEach(v => {
            if (v.source) {
                sourceCounts[v.source] = (sourceCounts[v.source] || 0) + 1;
            }
            (v.skills || []).forEach(skill => {
                const s = skill.trim();
                if (s) skillCounts[s] = (skillCounts[s] || 0) + 1;
            });
        });

        const topSkills = Object.entries(skillCounts).sort((a, b) => b[1] - a[1]).slice(0, 6);
        const topSources = Object.entries(sourceCounts).sort((a, b) => b[1] - a[1]);

        renderBarChart(skillsChart, topSkills);
        renderBarChart(sourcesChart, topSources);
    }

    function buildQuickSkillsCloud() {
        const skillCounts = {};
        allVacancies.forEach(v => {
            (v.skills || []).forEach(skill => {
                const s = skill.trim();
                if (s) skillCounts[s] = (skillCounts[s] || 0) + 1;
            });
        });

        const sortedSkills = Object.entries(skillCounts).sort((a, b) => b[1] - a[1]).slice(0, 12);
        quickSkillsContainer.innerHTML = "";

        sortedSkills.forEach(([skill, count]) => {
            const tag = document.createElement("button");
            tag.type = "button";
            tag.className = `skill-tag${selectedSkillTag === skill ? " active" : ""}`;
            tag.textContent = `${skill} (${count})`;

            tag.addEventListener("click", () => {
                if (selectedSkillTag === skill) {
                    selectedSkillTag = null;
                    tag.classList.remove("active");
                } else {
                    document.querySelectorAll(".skill-tag").forEach(el => el.classList.remove("active"));
                    selectedSkillTag = skill;
                    tag.classList.add("active");
                }
                applyFiltersAndRender();
            });

            quickSkillsContainer.appendChild(tag);
        });
    }

    function applyFiltersAndRender() {
        const queryText = (searchQuery.value || "").toLowerCase().trim();
        const selectedSource = sourceFilterSelect.value;
        const minSal = parseInt(minSalaryInput.value, 10) || 0;
        const selectedCurrency = currencySelect.value;
        const includeNoSalary = includeNoSalaryCheck.checked;
        const sortMode = sortSelect.value;

        filteredVacancies = allVacancies.filter(vac => {
            if (queryText) {
                const inTitle = (vac.title || "").toLowerCase().includes(queryText);
                const inCompany = (vac.company || "").toLowerCase().includes(queryText);
                const inLocation = (vac.location || "").toLowerCase().includes(queryText);
                const inSkills = (vac.skills || []).some(s => s.toLowerCase().includes(queryText));
                if (!inTitle && !inCompany && !inLocation && !inSkills) return false;
            }

            if (selectedSource !== "ALL" && vac.source !== selectedSource) {
                return false;
            }

            if (selectedSkillTag) {
                const hasSkill = (vac.skills || []).some(
                    s => s.toLowerCase() === selectedSkillTag.toLowerCase()
                );
                if (!hasSkill) return false;
            }

            if (selectedCurrency !== "ALL" && vac.currency !== selectedCurrency) {
                return false;
            }

            const hasSalary = vac.salary_from !== null || vac.salary_to !== null;
            if (!hasSalary) {
                if (!includeNoSalary) return false;
            } else {
                const effectiveSalary = vac.salary_to !== null ? vac.salary_to : vac.salary_from;
                if (effectiveSalary < minSal) return false;
            }

            return true;
        });

        filteredVacancies.sort((a, b) => {
            if (sortMode === "salary_desc") {
                const aSal = a.average_salary !== null ? a.average_salary : -Infinity;
                const bSal = b.average_salary !== null ? b.average_salary : -Infinity;
                return bSal - aSal;
            }
            if (sortMode === "salary_asc") {
                const aSal = a.average_salary !== null ? a.average_salary : Infinity;
                const bSal = b.average_salary !== null ? b.average_salary : Infinity;
                return aSal - bSal;
            }
            if (sortMode === "title_asc") {
                return (a.title || "").localeCompare(b.title || "");
            }
            if (sortMode === "company_asc") {
                return (a.company || "").localeCompare(b.company || "");
            }
            if (sortMode === "source_asc") {
                return (a.source || "").localeCompare(b.source || "");
            }
            return 0;
        });

        renderVacancies();
    }

    function renderVacancies() {
        visibleCount.textContent = filteredVacancies.length;

        if (filteredVacancies.length === 0) {
            vacanciesList.innerHTML = "";
            emptyStateText.textContent = allVacancies.length === 0
                ? "База вакансий пуста. Запустите парсинг через панель управления или CLI."
                : "Измените параметры поиска или сбросьте фильтры.";
            emptyState.style.display = "flex";
            return;
        }

        emptyState.style.display = "none";
        vacanciesList.innerHTML = "";

        filteredVacancies.forEach(vac => {
            const card = document.createElement("article");
            card.className = "vacancy-item";

            const hasSal = vac.salary_from !== null || vac.salary_to !== null;
            const salaryClass = hasSal ? "salary-badge" : "salary-badge no-salary";
            const skillsHtml = (vac.skills || []).slice(0, 6).map(
                s => `<span class="skill-chip">${escapeHtml(s)}</span>`
            ).join("");

            card.innerHTML = `
                <div class="vacancy-item-header">
                    <div>
                        <h3 class="vacancy-title">${escapeHtml(vac.title)}</h3>
                        <div class="company-meta">
                            <span class="company-name">${escapeHtml(vac.company)}</span>
                            <span class="source-badge">${escapeHtml(vac.source || "Habr Career")}</span>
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
            vacanciesList.appendChild(card);
        });
    }

    function openModal(vac) {
        modalCompany.textContent = vac.company || "Компания не указана";
        modalTitle.textContent = vac.title || "Без названия";
        modalSalary.textContent = vac.salary_formatted || "Зарплата не указана";
        modalLocation.textContent = vac.location || "Не указано";
        modalDate.textContent = vac.date || "Не указана";
        modalSource.textContent = vac.source || "Habr Career";

        modalSkills.innerHTML = "";
        (vac.skills || []).forEach(s => {
            const chip = document.createElement("span");
            chip.className = "skill-chip";
            chip.textContent = s;
            modalSkills.appendChild(chip);
        });

        if (vac.link) {
            modalExternalLink.href = vac.link;
            modalExternalLink.style.display = "inline-flex";
        } else {
            modalExternalLink.style.display = "none";
        }

        vacancyModal.style.display = "flex";
    }

    function closeModal() {
        vacancyModal.style.display = "none";
    }

    modalCloseBtn.addEventListener("click", closeModal);
    vacancyModal.addEventListener("click", (e) => {
        if (e.target === vacancyModal) closeModal();
    });
    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape" && vacancyModal.style.display === "flex") {
            closeModal();
        }
    });

    minSalaryRange.addEventListener("input", (e) => {
        const val = parseInt(e.target.value, 10);
        minSalaryInput.value = val === 0 ? "" : val;
        minSalaryValue.textContent = val === 0 ? "Любая" : `от ${val.toLocaleString("ru-RU")} ₽`;
        applyFiltersAndRender();
    });

    minSalaryInput.addEventListener("input", (e) => {
        const val = Math.max(0, parseInt(e.target.value, 10) || 0);
        minSalaryRange.value = Math.min(val, 450000);
        minSalaryValue.textContent = val === 0 ? "Любая" : `от ${val.toLocaleString("ru-RU")} ₽`;
        applyFiltersAndRender();
    });

    searchQuery.addEventListener("input", debounce(applyFiltersAndRender, 180));
    sourceFilterSelect.addEventListener("change", applyFiltersAndRender);
    currencySelect.addEventListener("change", applyFiltersAndRender);
    includeNoSalaryCheck.addEventListener("change", applyFiltersAndRender);
    sortSelect.addEventListener("change", applyFiltersAndRender);

    function resetFilters() {
        searchQuery.value = "";
        sourceFilterSelect.value = "ALL";
        minSalaryRange.value = 0;
        minSalaryInput.value = "";
        minSalaryValue.textContent = "Любая";
        currencySelect.value = "ALL";
        includeNoSalaryCheck.checked = true;
        sortSelect.value = "salary_desc";
        selectedSkillTag = null;
        document.querySelectorAll(".skill-tag").forEach(el => el.classList.remove("active"));
        applyFiltersAndRender();
    }

    resetFiltersBtn.addEventListener("click", resetFilters);
    emptyResetBtn.addEventListener("click", resetFilters);

    exportCsvBtn.addEventListener("click", () => {
        if (filteredVacancies.length === 0) {
            setParseStatus("Нет вакансий для экспорта.", "warn");
            return;
        }

        const headers = [
            "ID", "Название", "Компания", "Зарплата от", "Зарплата до",
            "Валюта", "Отображение зарплаты", "Стек", "Локация", "Источник", "Ссылка"
        ];
        const rows = filteredVacancies.map(v => [
            `"${escapeCsv(v.id)}"`,
            `"${escapeCsv(v.title)}"`,
            `"${escapeCsv(v.company)}"`,
            v.salary_from !== null ? v.salary_from : "",
            v.salary_to !== null ? v.salary_to : "",
            `"${escapeCsv(v.currency || "RUB")}"`,
            `"${escapeCsv(v.salary_formatted)}"`,
            `"${escapeCsv((v.skills || []).join(", "))}"`,
            `"${escapeCsv(v.location)}"`,
            `"${escapeCsv(v.source)}"`,
            `"${escapeCsv(v.link)}"`
        ]);

        const csvContent = "\uFEFF" + [headers.join(";"), ...rows.map(r => r.join(";"))].join("\r\n");
        const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = `vacancies_${Date.now()}.csv`;
        link.click();
        URL.revokeObjectURL(url);
    });

    function escapeCsv(value) {
        return String(value || "").replace(/"/g, '""');
    }

    function escapeHtml(text) {
        if (!text) return "";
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
});
