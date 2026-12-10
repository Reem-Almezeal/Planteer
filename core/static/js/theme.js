// Runs before the page is drawn, so a saved dark theme does not flash white.
(function () {
    var theme;
    try {
        theme = localStorage.getItem("planteer-theme");
    } catch (error) {
        // Storage can be blocked, for example in private browsing.
    }
    document.documentElement.dataset.theme = theme === "dark" ? "dark" : "light";
})();
