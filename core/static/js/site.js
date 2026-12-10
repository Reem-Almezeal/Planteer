(function () {
    "use strict";

    // Theme switch
    var root = document.documentElement;
    var themeToggle = document.getElementById("theme-toggle");

    function showTheme() {
        var dark = root.dataset.theme === "dark";
        themeToggle.setAttribute("aria-pressed", String(dark));
        themeToggle.querySelector("i").className = dark ? "fa-solid fa-sun" : "fa-solid fa-moon";
    }

    showTheme();
    themeToggle.addEventListener("click", function () {
        root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
        try {
            localStorage.setItem("planteer-theme", root.dataset.theme);
        } catch (error) {
            // The theme still changes for this page.
        }
        showTheme();
    });

    // Notifications
    document.querySelectorAll(".site-message button").forEach(function (button) {
        button.addEventListener("click", function () {
            button.closest(".site-message").remove();
        });
    });

    // Show the fallback picture when one cannot be loaded
    document.querySelectorAll("img[data-fallback]").forEach(function (image) {
        function useFallback() {
            var fallback = image.dataset.fallback;
            if (fallback) {
                delete image.dataset.fallback;
                image.src = fallback;
            }
        }
        image.addEventListener("error", useFallback);
        // The error may have happened before this script ran. Asking for the
        // picture again reports it to the listener above.
        if (image.complete && image.naturalWidth === 0) {
            image.src = image.src;
        }
    });

    // Avoid sending a form twice
    document.querySelectorAll("form[method='post']").forEach(function (form) {
        form.addEventListener("submit", function (event) {
            if (form.dataset.sent) {
                event.preventDefault();
            }
            form.dataset.sent = "true";
        });
    });
    window.addEventListener("pageshow", function () {
        document.querySelectorAll("form[data-sent]").forEach(function (form) {
            delete form.dataset.sent;
        });
    });

    // Plant finder
    var chat = document.getElementById("chat-log");
    var chatInput = document.getElementById("chat-message");
    if (chat) {
        chat.scrollTop = chat.scrollHeight;
    }
    document.querySelectorAll("[data-suggestion]").forEach(function (button) {
        button.addEventListener("click", function () {
            chatInput.value = button.dataset.suggestion;
            chatInput.form.requestSubmit();
        });
    });
})();
