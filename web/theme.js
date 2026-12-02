/* Мгновенное применение сохранённой темы оформления до отрисовки страницы */

(function () {
    try {
        if (localStorage.getItem("devJobParserTheme") === "light") {
            document.documentElement.setAttribute("data-theme", "light");
        }
    } catch (_err) {
        // Игнорируем ошибку доступа к localStorage в строгом приватном режиме
    }
})();
