/**
 * devJobs - Клиентский скрипт для отображения, фильтрации и сортировки вакансий.
 * Работает без сторонних фреймворков (чистый JavaScript ES6).
 */

document.addEventListener("DOMContentLoaded", () => {
    // 1. Инициализация данных
    let allVacancies = window.VACANCIES || [];
    let filteredVacancies = [];
    let selectedSkillTag = null;

    // Ссылки на элементы DOM
    const vacanciesList = document.getElementById("vacanciesList");
    const emptyState = document.getElementById("emptyState");
    const visibleCount = document.getElementById("visibleCount");
    const lastUpdatedBadge = document.getElementById("lastUpdatedBadge");

    // Метрики
    const statTotalCount = document.getElementById("statTotalCount");
    const statAvgSalary = document.getElementById("statAvgSalary");
    const statMaxSalary = document.getElementById("statMaxSalary");
    const statRemotePercent = document.getElementById("statRemotePercent");

    // Фильтры
    const searchQuery = document.getElementById("searchQuery");
    const minSalaryRange = document.getElementById("minSalaryRange");
    const minSalaryInput = document.getElementById("minSalaryInput");
    const minSalaryValue = document.getElementById("minSalaryValue");
    const currencySelect = document.getElementById("currencySelect");
    const includeNoSalaryCheck = document.getElementById("includeNoSalaryCheck");
    const sortSelect = document.getElementById("sortSelect");
    const resetFiltersBtn = document.getElementById("resetFiltersBtn");
    const emptyResetBtn = document.getElementById("emptyResetBtn");
    const quickSkillsContainer = document.getElementById("quickSkillsContainer");

    // Модальное окно
    const vacancyModal = document.getElementById("vacancyModal");
    const modalCloseBtn = document.getElementById("modalCloseBtn");
    const modalCompany = document.getElementById("modalCompany");
    const modalTitle = document.getElementById("modalTitle");
    const modalSalary = document.getElementById("modalSalary");
    const modalLocation = document.getElementById("modalLocation");
    const modalDate = document.getElementById("modalDate");
    const modalSkills = document.getElementById("modalSkills");
    const modalExternalLink = document.getElementById("modalExternalLink");

    // Кнопки шапки
    const themeToggleBtn = document.getElementById("themeToggleBtn");
    const themeIcon = document.getElementById("themeIcon");
    const exportCsvBtn = document.getElementById("exportCsvBtn");

    // ----------------------------------------------------
    // Управление темой оформления
    // ----------------------------------------------------
    const savedTheme = localStorage.getItem("devjobs_theme") || "dark";
    document.documentElement.setAttribute("data-theme", savedTheme);
    themeIcon.textContent = savedTheme === "dark" ? "☀️" : "🌙";

    themeToggleBtn.addEventListener("click", () => {
        const currentTheme = document.documentElement.getAttribute("data-theme");
        const newTheme = currentTheme === "dark" ? "light" : "dark";
        document.documentElement.setAttribute("data-theme", newTheme);
        localStorage.setItem("devjobs_theme", newTheme);
        themeIcon.textContent = newTheme === "dark" ? "☀️" : "🌙";
    });

    // ----------------------------------------------------
    // Проверка наличия данных
    // ----------------------------------------------------
    if (window.LAST_UPDATED) {
        lastUpdatedBadge.textContent = `Обновлено: ${window.LAST_UPDATED}`;
    }

    if (!allVacancies || allVacancies.length === 0) {
        // Попытка асинхронно подгрузить JSON, если страница открыта через веб-сервер
        fetch("../data/vacancies.json")
            .then(res => res.json())
            .then(data => {
                allVacancies = data;
                initApp();
            })
            .catch(() => {
                showEmptyPlaceholder("Данные ещё не собраны. Запустите парсер через консоль: python main.py");
            });
    } else {
        initApp();
    }

    function initApp() {
        buildQuickSkillsCloud();
        updateGlobalMetrics();
        applyFiltersAndRender();
    }

    // ----------------------------------------------------
    // Подсчёт глобальных метрик
    // ----------------------------------------------------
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

        const remoteCount = allVacancies.filter(v => 
            v.location && v.location.toLowerCase().includes("удален")
        ).length;
        const remotePercent = total > 0 ? Math.round((remoteCount / total) * 100) : 0;
        statRemotePercent.textContent = `${remotePercent}%`;
    }

    // ----------------------------------------------------
    // Облако популярных навыков
    // ----------------------------------------------------
    function buildQuickSkillsCloud() {
        const skillCounts = {};
        allVacancies.forEach(v => {
            (v.skills || []).forEach(skill => {
                const s = skill.trim();
                skillCounts[s] = (skillCounts[s] || 0) + 1;
            });
        });

        // Топ 12 популярных навыков
        const sortedSkills = Object.entries(skillCounts)
            .sort((a, b) => b[1] - a[1])
            .slice(0, 12);

        quickSkillsContainer.innerHTML = "";
        sortedSkills.forEach(([skill, count]) => {
            const tag = document.createElement("button");
            tag.type = "button";
            tag.className = "skill-tag";
            tag.textContent = `${skill} (${count})`;
            tag.dataset.skill = skill;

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

    // ----------------------------------------------------
    // Фильтрация и сортировка
    // ----------------------------------------------------
    function applyFiltersAndRender() {
        const queryText = (searchQuery.value || "").toLowerCase().trim();
        const minSal = parseInt(minSalaryInput.value, 10) || 0;
        const selectedCurrency = currencySelect.value;
        const includeNoSalary = includeNoSalaryCheck.checked;
        const sortMode = sortSelect.value;

        filteredVacancies = allVacancies.filter(vac => {
            // 1. Поиск по тексту (название, компания, стек, город)
            if (queryText) {
                const inTitle = (vac.title || "").toLowerCase().includes(queryText);
                const inCompany = (vac.company || "").toLowerCase().includes(queryText);
                const inLocation = (vac.location || "").toLowerCase().includes(queryText);
                const inSkills = (vac.skills || []).some(s => s.toLowerCase().includes(queryText));
                if (!inTitle && !inCompany && !inLocation && !inSkills) {
                    return false;
                }
            }

            // 2. Выбранный быстрый тег
            if (selectedSkillTag) {
                const hasSkill = (vac.skills || []).some(s => 
                    s.toLowerCase() === selectedSkillTag.toLowerCase()
                );
                if (!hasSkill) return false;
            }

            // 3. Валюта
            if (selectedCurrency !== "ALL") {
                if (vac.currency !== selectedCurrency) return false;
            }

            // 4. Минимальная зарплата
            const hasSalary = vac.salary_from !== null || vac.salary_to !== null;
            if (!hasSalary) {
                if (!includeNoSalary) return false;
            } else {
                const effectiveSalary = vac.salary_to !== null ? vac.salary_to : vac.salary_from;
                if (effectiveSalary < minSal) return false;
            }

            return true;
        });

        // Сортировка
        filteredVacancies.sort((a, b) => {
            if (sortMode === "salary_desc") {
                const aSal = a.average_salary !== null ? a.average_salary : -Infinity;
                const bSal = b.average_salary !== null ? b.average_salary : -Infinity;
                return bSal - aSal;
            } else if (sortMode === "salary_asc") {
                const aSal = a.average_salary !== null ? a.average_salary : Infinity;
                const bSal = b.average_salary !== null ? b.average_salary : Infinity;
                return aSal - bSal;
            } else if (sortMode === "title_asc") {
                return (a.title || "").localeCompare(b.title || "");
            } else if (sortMode === "company_asc") {
                return (a.company || "").localeCompare(b.company || "");
            }
            return 0;
        });

        renderVacancies();
    }

    // ----------------------------------------------------
    // Отрисовка списка карточек вакансий
    // ----------------------------------------------------
    function renderVacancies() {
        visibleCount.textContent = filteredVacancies.length;

        if (filteredVacancies.length === 0) {
            vacanciesList.innerHTML = "";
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

            const skillsHtml = (vac.skills || []).slice(0, 6).map(s => 
                `<span class="skill-chip">${escapeHtml(s)}</span>`
            ).join("");

            card.innerHTML = `
                <div class="vacancy-item-header">
                    <div>
                        <h3 class="vacancy-title">${escapeHtml(vac.title)}</h3>
                        <div class="company-meta">
                            <span class="company-name">${escapeHtml(vac.company)}</span>
                            <span class="meta-dot">•</span>
                            <span class="location">${escapeHtml(vac.location || "Удаленно / Офис")}</span>
                        </div>
                    </div>
                    <div class="${salaryClass}">${escapeHtml(vac.salary_formatted || "Не указана")}</div>
                </div>

                <div class="skills-list">
                    ${skillsHtml}
                </div>

                <div class="vacancy-footer">
                    <span>${escapeHtml(vac.source || "Хабр Карьера")} • ${escapeHtml(vac.date || "Свежая")}</span>
                    <button class="btn-link view-details-link">Подробнее ↗</button>
                </div>
            `;

            // Клик по карточке открывает модальное окно
            card.addEventListener("click", () => openModal(vac));
            vacanciesList.appendChild(card);
        });
    }

    // ----------------------------------------------------
    // Модальное окно деталей вакансии
    // ----------------------------------------------------
    function openModal(vac) {
        modalCompany.textContent = vac.company;
        modalTitle.textContent = vac.title;
        modalSalary.textContent = vac.salary_formatted || "Зарплата не указана";
        modalLocation.textContent = vac.location || "Локация не указана";
        modalDate.textContent = vac.date || "Дата не указана";
        modalSource.textContent = vac.source || "Хабр Карьера";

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

    // ----------------------------------------------------
    // Синхронизация слайдера и инпута минимальной зарплаты
    // ----------------------------------------------------
    minSalaryRange.addEventListener("input", (e) => {
        const val = parseInt(e.target.value, 10);
        minSalaryInput.value = val === 0 ? "" : val;
        minSalaryValue.textContent = val === 0 ? "Любая" : `от ${val.toLocaleString("ru-RU")} ₽`;
        applyFiltersAndRender();
    });

    minSalaryInput.addEventListener("input", (e) => {
        const val = parseInt(e.target.value, 10) || 0;
        minSalaryRange.value = val;
        minSalaryValue.textContent = val === 0 ? "Любая" : `от ${val.toLocaleString("ru-RU")} ₽`;
        applyFiltersAndRender();
    });

    // ----------------------------------------------------
    // Слушатели событий фильтров
    // ----------------------------------------------------
    searchQuery.addEventListener("input", debounce(applyFiltersAndRender, 200));
    currencySelect.addEventListener("change", applyFiltersAndRender);
    includeNoSalaryCheck.addEventListener("change", applyFiltersAndRender);
    sortSelect.addEventListener("change", applyFiltersAndRender);

    function resetFilters() {
        searchQuery.value = "";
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

    // ----------------------------------------------------
    // Экспорт текущей выборки в CSV прямо из браузера
    // ----------------------------------------------------
    exportCsvBtn.addEventListener("click", () => {
        if (filteredVacancies.length === 0) {
            alert("Нет вакансий для экспорта.");
            return;
        }

        const headers = ["ID", "Название", "Компания", "Зарплата от", "Зарплата до", "Валюта", "Отображение зарплаты", "Стек", "Локация", "Ссылка"];
        const rows = filteredVacancies.map(v => [
            `"${v.id}"`,
            `"${(v.title || '').replace(/"/g, '""')}"`,
            `"${(v.company || '').replace(/"/g, '""')}"`,
            v.salary_from !== null ? v.salary_from : "",
            v.salary_to !== null ? v.salary_to : "",
            `"${v.currency || 'RUB'}"`,
            `"${(v.salary_formatted || '').replace(/"/g, '""')}"`,
            `"${(v.skills || []).join(', ').replace(/"/g, '""')}"`,
            `"${(v.location || '').replace(/"/g, '""')}"`,
            `"${(v.link || '').replace(/"/g, '""')}"`
        ]);

        const csvContent = "\uFEFF" + [headers.join(";"), ...rows.map(r => r.join(";"))].join("\r\n");
        const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `vacancies_export_${Date.now()}.csv`;
        a.click();
        URL.revokeObjectURL(url);
    });

    // ----------------------------------------------------
    // Вспомогательные функции
    // ----------------------------------------------------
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
        let timeout;
        return function(...args) {
            clearTimeout(timeout);
            timeout = setTimeout(() => fn.apply(this, args), delay);
        };
    }

    function showEmptyPlaceholder(msg) {
        visibleCount.textContent = "0";
        statTotalCount.textContent = "0";
        emptyState.style.display = "flex";
        emptyState.querySelector("p").textContent = msg;
    }
});
