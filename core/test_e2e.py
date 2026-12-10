"""
Browser tests for the main journeys. They need Playwright and its browsers:

    pip install -r requirements-dev.txt
    playwright install chromium firefox webkit

Without them, these tests are skipped.
"""

import os
import unittest

from django.contrib.auth import get_user_model
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.core.management import call_command

from plants.models import Plant

from .models import Contact

try:
    from playwright.sync_api import Error, expect, sync_playwright
except ImportError:
    sync_playwright = None

SIZES = {"phone": (360, 740), "tablet": (820, 1180), "desktop": (1440, 900)}


class BrowserTests:
    browser_name = ""

    @classmethod
    def setUpClass(cls):
        if sync_playwright is None:
            raise unittest.SkipTest("Playwright is not installed")
        # Playwright runs an event loop in this thread, which Django's ORM objects to.
        previous = os.environ.get("DJANGO_ALLOW_ASYNC_UNSAFE")
        os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] = "true"
        cls.addClassCleanup(
            lambda: os.environ.update(DJANGO_ALLOW_ASYNC_UNSAFE=previous)
            if previous is not None
            else os.environ.pop("DJANGO_ALLOW_ASYNC_UNSAFE")
        )
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        try:
            cls.browser = getattr(playwright, cls.browser_name).launch()
        except Error as error:
            raise unittest.SkipTest(f"{cls.browser_name} is not installed") from error
        cls.addClassCleanup(cls.browser.close)
        super().setUpClass()

    def setUp(self):
        call_command("seed_catalogue", verbosity=0, stdout=open(os.devnull, "w"))
        self.problems = []

    def open(self, size="desktop", path="/", **options):
        width, height = SIZES[size]
        context = self.browser.new_context(viewport={"width": width, "height": height}, **options)
        self.addCleanup(context.close)
        page = context.new_page()
        page.on("pageerror", lambda error: self.problems.append(str(error)))
        page.on(
            "console",
            lambda message: message.type == "error" and self.problems.append(message.text),
        )
        page.goto(self.live_server_url + path)
        return page

    def test_pages_fit_every_screen_and_load_every_picture(self):
        plant = Plant.objects.first()
        paths = [
            "/", "/about/", "/services/", "/contact/", "/register/", "/accounts/login/",
            "/plants/plants/", "/plants/all/", "/plants/find/", f"/plants/{plant.pk}/detail/",
            f"/plants/countries/{plant.countries.first().pk}/",
        ]
        for size in SIZES:
            page = self.open(size)
            for path in paths:
                for language in ("en", "ar"):
                    with self.subTest(size=size, path=path, language=language):
                        page.context.add_cookies(
                            [{"name": "django_language", "value": language, "url": self.live_server_url}]
                        )
                        page.goto(self.live_server_url + path)
                        expect(page.locator("h1")).to_be_visible()
                        for image in page.locator("main img").all():
                            image.scroll_into_view_if_needed()
                            expect(image).to_have_js_property("complete", True)
                            self.assertGreater(image.evaluate("i => i.naturalWidth"), 0)
                            self.assertNotIn("placeholder", image.get_attribute("src"))
                        self.assertLessEqual(
                            page.evaluate("document.documentElement.scrollWidth - innerWidth"), 0
                        )
        self.assertEqual(self.problems, [])

    def test_missing_picture_is_replaced(self):
        plant = Plant.objects.first()
        Plant.objects.filter(pk=plant.pk).update(image="plants/gone.jpg")
        page = self.open(path=f"/plants/{plant.pk}/detail/")
        image = page.locator(".plant-photo img")
        expect(image).to_have_attribute("src", "/static/images/plant-placeholder.svg")
        page.wait_for_function("document.querySelector('.plant-photo img').naturalWidth > 0")

    def test_phone_visitor_sends_a_message_and_only_admin_reads_it(self):
        page = self.open("phone")
        page.get_by_role("button", name="Menu").click()
        page.get_by_role("navigation", name="Main").get_by_role("link", name="Contact Us").click()
        page.get_by_label("First Name").fill("Sara")
        page.get_by_label("Last Name").fill("Ali")
        page.get_by_label("Email").fill("sara@example.com")
        page.get_by_label("Message").fill("Which plant suits a dark room?")
        page.get_by_role("button", name="Send Message").click()
        expect(page.get_by_role("status")).to_contain_text("sent successfully")
        self.assertEqual(Contact.objects.count(), 1)

        page.goto(self.live_server_url + "/contact/messages/")
        expect(page.get_by_role("heading", level=1)).to_have_text("Welcome Back")
        expect(page.locator("body")).not_to_contain_text("sara@example.com")

        get_user_model().objects.create_superuser("root", "root@example.com", "leafy-Green-42")
        page.get_by_label("Email or username").fill("root@example.com")
        page.get_by_label("Password").fill("leafy-Green-42")
        page.get_by_role("button", name="Login").click()
        expect(page.locator(".message-card")).to_contain_text("Which plant suits a dark room?")

        page.get_by_role("button", name="Menu").click()
        page.get_by_role("button", name="Account").click()
        page.get_by_role("button", name="Logout").click()
        expect(page.get_by_role("status")).to_contain_text("logged out")
        self.assertEqual(self.problems, [])

    def test_theme_language_and_finder(self):
        page = self.open(path="/plants/find/")
        page.get_by_role("button", name="Dark theme").click()
        page.get_by_role("button", name="العربية").click()
        expect(page.locator("html")).to_have_attribute("dir", "rtl")
        expect(page.locator("html")).to_have_attribute("data-theme", "dark")
        page.get_by_role("button", name="داخلية + قليلة الري").click()
        expect(page.locator(".suggestion")).to_have_count(1)
        page.get_by_role("button", name="خيار آخر").click()
        expect(page.locator(".suggestion")).to_have_count(2)
        page.locator(".suggestion a").last.click()
        expect(page).to_have_url(f"{self.live_server_url}/plants/{Plant.objects.get(name='Cactus').pk}/detail/")
        self.assertEqual(self.problems, [])


class ChromiumTests(BrowserTests, StaticLiveServerTestCase):
    """Chrome, Edge and Android browsers."""

    browser_name = "chromium"


class FirefoxTests(BrowserTests, StaticLiveServerTestCase):
    browser_name = "firefox"


class WebKitTests(BrowserTests, StaticLiveServerTestCase):
    """Safari on Mac, iPhone and iPad."""

    browser_name = "webkit"
