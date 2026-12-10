import importlib
import json
import re
from html.parser import HTMLParser
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.staticfiles import finders
from django.core import mail
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import path, reverse
from django.utils import translation
from django.utils.functional import Promise

from plants.models import Plant

from .models import Contact

User = get_user_model()

VALID_CONTACT = {
    "first_name": "Sara",
    "last_name": "Ali",
    "email": "Sara@Example.com",
    "message": "How often should I water basil?",
}


def make_staff(username, *permissions):
    user = User.objects.create_user(username, password="pass", is_staff=True)
    user.user_permissions.set(Permission.objects.filter(codename__in=permissions))
    return user


class ContactMessagesAccessTests(TestCase):
    """Regression: /contact/messages/ used to show every message to anybody."""

    url = "/contact/messages/"

    @classmethod
    def setUpTestData(cls):
        cls.contact = Contact.objects.create(
            first_name="Private", last_name="Person", email="private@example.com",
            message="This text is confidential.",
        )

    def assertNothingLeaked(self, response):
        for secret in (b"private@example.com", b"confidential", b"Private Person"):
            self.assertNotIn(secret, response.content)

    def test_anonymous_visitor_is_sent_to_login(self):
        response = self.client.get(self.url)
        self.assertRedirects(response, f"/accounts/login/?next={self.url}")
        self.assertNothingLeaked(response)

    def test_regular_user_is_refused(self):
        self.client.force_login(User.objects.create_user("regular"))
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 403)
        self.assertNothingLeaked(response)

    def test_staff_without_permission_is_refused(self):
        self.client.force_login(make_staff("editor", "change_plant"))
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 403)
        self.assertNothingLeaked(response)

    def test_permission_without_staff_status_is_refused(self):
        user = make_staff("former", "view_contact")
        User.objects.filter(pk=user.pk).update(is_staff=False)
        self.client.force_login(user)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_deactivated_admin_is_refused(self):
        user = make_staff("gone", "view_contact")
        self.client.force_login(user)
        User.objects.filter(pk=user.pk).update(is_active=False)
        self.assertNothingLeaked(self.client.get(self.url))

    def test_staff_with_permission_can_read(self):
        self.client.force_login(make_staff("support", "view_contact"))
        response = self.client.get(self.url)
        self.assertContains(response, "private@example.com")
        self.assertNotContains(response, reverse("admin:core_contact_delete", args=[self.contact.pk]))
        self.assertIn("no-store", response.headers["Cache-Control"])

    def test_superuser_can_read_and_delete(self):
        self.client.force_login(User.objects.create_superuser("root"))
        delete_url = reverse("admin:core_contact_delete", args=[self.contact.pk])
        self.assertContains(self.client.get(self.url), delete_url)
        self.client.post(delete_url, {"post": "yes"})
        self.assertFalse(Contact.objects.exists())

    def test_other_methods_do_not_bypass_the_check(self):
        for method in ("head", "post", "put", "patch", "delete", "options"):
            with self.subTest(method=method):
                response = getattr(self.client, method)(self.url)
                self.assertIn(response.status_code, (302, 405))
                self.assertNothingLeaked(response)
        self.assertTrue(Contact.objects.exists())

    def test_arabic_address_is_protected_too(self):
        response = self.client.get("/ar" + self.url, follow=True)
        self.assertEqual(response.redirect_chain[-1][0], f"/accounts/login/?next={self.url}")
        self.assertNothingLeaked(response)

    def test_admin_pages_are_closed_to_regular_users(self):
        self.client.force_login(User.objects.create_user("regular"))
        for name, args in (
            ("changelist", []), ("change", [self.contact.pk]), ("delete", [self.contact.pk]),
        ):
            url = reverse(f"admin:core_contact_{name}", args=args)
            for response in (self.client.get(url), self.client.post(url, {"post": "yes"})):
                self.assertEqual(response.status_code, 302)
                self.assertNothingLeaked(response)
        self.assertTrue(Contact.objects.exists())

    def test_link_is_shown_only_to_those_with_access(self):
        self.assertNotContains(self.client.get("/"), self.url)
        self.client.force_login(make_staff("support", "view_contact"))
        self.assertContains(self.client.get("/"), self.url)

    def test_messages_are_escaped_and_not_shown_as_notifications(self):
        Contact.objects.create(
            first_name="<script>alert(1)</script>", last_name="X", email="x@example.com",
            message="<img src=x onerror=alert(1)>",
        )
        self.client.force_login(make_staff("support", "view_contact"))
        response = self.client.get(self.url)
        self.assertNotContains(response, "<script>alert(1)")
        self.assertNotContains(response, "<img src=x")
        self.assertNotContains(response, "site-message")

    def test_many_messages_are_split_into_pages(self):
        Contact.objects.bulk_create(
            Contact(first_name="A", last_name="B", email=f"m{n}@example.com", message="m")
            for n in range(12)
        )
        self.client.force_login(make_staff("support", "view_contact"))
        self.assertEqual(len(self.client.get(self.url).context["page_obj"]), 12)
        self.assertEqual(len(self.client.get(self.url + "?page=2").context["page_obj"]), 1)


class ContactFormTests(TestCase):
    url = "/contact/"

    def test_visitor_can_send_a_message(self):
        response = self.client.post(self.url, VALID_CONTACT, follow=True)
        self.assertRedirects(response, self.url)
        self.assertContains(response, "Your message has been sent successfully")
        self.assertEqual(Contact.objects.get().email, "sara@example.com")

    def test_length_limits(self):
        cases = [
            ("first_name", "A", False), ("first_name", "Al", True),
            ("first_name", "a" * 100, True), ("first_name", "a" * 101, False),
            ("last_name", " B ", False), ("last_name", "", False),
            ("email", "not-an-email", False), ("email", "", False),
            ("email", "a" * 140 + "@example.com", False),
            ("message", "x" * 9, False), ("message", "x" * 10, True),
            ("message", "x" * 1000, True), ("message", "x" * 1001, False),
            ("message", " " * 20, False), ("message", "null\x00 character", False),
        ]
        for field, value, valid in cases:
            with self.subTest(field=field, length=len(value)):
                Contact.objects.all().delete()
                response = self.client.post(self.url, VALID_CONTACT | {field: value})
                self.assertEqual(Contact.objects.count(), int(valid))
                if not valid:
                    self.assertIn(field, response.context["form"].errors)

    def test_entered_text_is_kept_after_an_error(self):
        response = self.client.post(self.url, VALID_CONTACT | {"email": "wrong"})
        self.assertContains(response, VALID_CONTACT["message"])

    def test_spam_is_dropped_without_telling_the_bot(self):
        response = self.client.post(self.url, VALID_CONTACT | {"website": "http://spam"})
        self.assertRedirects(response, self.url)
        self.assertFalse(Contact.objects.exists())

    def test_csrf_token_is_required(self):
        response = Client(enforce_csrf_checks=True).post(self.url, VALID_CONTACT)
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Contact.objects.exists())


class AccountTests(TestCase):
    password = "leafy-Green-42"

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("noura", "noura@example.com", cls.password)

    def login(self, username, password=None, **extra):
        return self.client.post(
            "/accounts/login/", {"username": username, "password": password or self.password, **extra}
        )

    def test_login_with_username_or_email(self):
        for name in ("noura", "noura@example.com", "NOURA@Example.com", "  noura "):
            with self.subTest(name=name):
                self.assertRedirects(self.login(name), "/")
                self.client.logout()

    def test_wrong_details_give_the_same_error(self):
        first = self.login("noura@example.com", "wrong")
        second = self.login("nobody@example.com", "wrong")
        self.assertEqual(
            first.context["form"].non_field_errors(), second.context["form"].non_field_errors()
        )
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_shared_email_does_not_break_login(self):
        User.objects.create_user("other", "noura@example.com", "another-Pass-1")
        self.assertEqual(self.login("noura@example.com").status_code, 200)
        self.assertRedirects(self.login("noura"), "/")

    def test_login_returns_only_to_this_site(self):
        self.assertRedirects(self.login("noura", next="/about/"), "/about/")
        self.client.logout()
        self.assertRedirects(self.login("noura", next="https://evil.example/"), "/")

    def test_logout_needs_post(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get("/accounts/logout/").status_code, 405)
        self.assertIn("_auth_user_id", self.client.session)
        response = self.client.post("/accounts/logout/", follow=True)
        self.assertContains(response, "You have been logged out successfully")
        self.assertNotIn("_auth_user_id", self.client.session)

    def register(self, **changes):
        data = {
            "username": "huda", "email": "huda@example.com",
            "password1": self.password, "password2": self.password,
        }
        return self.client.post("/register/", data | changes)

    def test_register_creates_an_ordinary_user(self):
        self.assertRedirects(self.register(is_staff="on", is_superuser="on"), "/")
        user = User.objects.get(username="huda")
        self.assertFalse(user.is_staff or user.is_superuser)
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_register_rejects_bad_input(self):
        for changes in (
            {"username": "noura"}, {"email": "NOURA@example.com"}, {"email": "x"},
            {"password2": "different"}, {"password1": "12345678", "password2": "12345678"},
        ):
            with self.subTest(changes=changes):
                self.assertEqual(self.register(**changes).status_code, 200)
                self.assertFalse(User.objects.filter(username="huda").exists())

    def test_password_reset(self):
        self.assertRedirects(
            self.client.post("/accounts/password_reset/", {"email": "noura@example.com"}),
            "/accounts/password_reset/done/",
        )
        link = re.search(r"http://testserver(\S+)", mail.outbox[0].body)[1]
        response = self.client.get(link, follow=True)
        new = {"new_password1": "brand-New-77", "new_password2": "brand-New-77"}
        self.assertRedirects(
            self.client.post(response.redirect_chain[-1][0], new), "/accounts/reset/done/"
        )
        self.assertRedirects(self.login("noura", "brand-New-77"), "/")
        self.client.logout()
        self.assertContains(self.client.get(link), "already been used or has expired")

    def test_password_reset_does_not_reveal_accounts(self):
        response = self.client.post("/accounts/password_reset/", {"email": "nobody@example.com"})
        self.assertRedirects(response, "/accounts/password_reset/done/")
        self.assertEqual(mail.outbox, [])

    def test_password_change(self):
        self.client.force_login(self.user)
        response = self.client.post("/accounts/password_change/", {
            "old_password": self.password,
            "new_password1": "brand-New-77", "new_password2": "brand-New-77",
        }, follow=True)
        self.assertContains(response, "Password changed")


class PageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.plant = Plant.objects.create(
            name="Basil", about="A fragrant herb.", used_for="Cooking", category="edible",
            is_edible=True, light_requirement="Bright Light", watering="Frequently",
        )

    def test_public_pages_open_in_both_languages(self):
        for language in ("en", "ar"):
            self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = language
            for url in (
                "/", "/about/", "/services/", "/contact/", "/register/", "/accounts/login/",
                "/accounts/password_reset/", "/plants/plants/", "/plants/all/", "/plants/find/",
                f"/plants/{self.plant.pk}/detail/",
            ):
                with self.subTest(language=language, url=url):
                    self.assertContains(self.client.get(url), f'lang="{language}"')

    def test_home_works_without_plants(self):
        Plant.objects.all().delete()
        response = self.client.get("/")
        self.assertNotContains(response, "Plant of the Day")

    def test_statistics_are_real(self):
        self.assertEqual(self.client.get("/about/").context["stats"]["plants"], 1)

    def test_language_switch(self):
        self.client.post("/i18n/setlang/", {"language": "ar", "next": "/about/"})
        self.assertContains(self.client.get("/about/"), 'dir="rtl"')

    def test_arabic_links(self):
        self.assertRedirects(self.client.get("/ar/plants/all/?search=b"), "/plants/all/?search=b")
        self.assertContains(self.client.get("/"), "نبتة اليوم")

    def test_arabic_links_stay_on_this_site(self):
        for address in ("/ar//evil.example/", "/ar/%5Cevil.example/", "/ar///evil.example"):
            with self.subTest(address=address):
                self.assertEqual(self.client.get(address).headers["Location"], "/")

    def test_unknown_page(self):
        self.assertContains(self.client.get("/nothing-here/"), "Page not found", status_code=404)

    def test_server_error_page_needs_no_context(self):
        with self.settings(ROOT_URLCONF="core.tests"):
            response = Client(raise_request_exception=False).get("/boom/")
        self.assertContains(response, "Something went wrong", status_code=500)

    def test_security_headers(self):
        headers = self.client.get("/").headers
        self.assertEqual(headers["X-Frame-Options"], "DENY")
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertNotIn("unsafe", headers["Content-Security-Policy"])


@override_settings(
    READ_ONLY_MODE=True, SESSION_ENGINE="django.contrib.sessions.backends.signed_cookies"
)
class ReadOnlyModeTests(TestCase):
    """The site on a host without a database: browsing works, saving says why it cannot."""

    def test_forms_explain_that_nothing_was_saved(self):
        for url, data in (
            ("/contact/", VALID_CONTACT), ("/register/", {}), ("/accounts/login/", {}),
            ("/admin/login/", {}),
        ):
            with self.subTest(url=url):
                response = self.client.post(url, data)
                self.assertContains(response, "nothing was sent", status_code=503)
        self.assertFalse(Contact.objects.exists())

    def test_browsing_language_and_finder_make_no_writes(self):
        with self.assertNumQueries(0):
            self.client.post("/i18n/setlang/", {"language": "en"})
        response = self.client.post("/plants/find/", {"message": "indoor"}, follow=True)
        self.assertContains(response, "No plant matches")
        self.assertContains(self.client.get("/contact/"), "not available right now")


def boom(request):
    raise RuntimeError("Expected by test_server_error_page_needs_no_context")


urlpatterns = [path("boom/", boom)]


class SourceTests(SimpleTestCase):
    """Checks on the files themselves, for mistakes that once reached production."""

    templates = [
        file for app in ("core", "plants") for file in (settings.BASE_DIR / app).rglob("*.html")
    ]

    def test_every_static_file_in_templates_exists(self):
        for file in self.templates:
            for name in re.findall(r"{% static '([^']+)'", file.read_text(encoding="utf-8")):
                with self.subTest(template=file.name, static=name):
                    self.assertIsNotNone(finders.find(name))

    def test_settings_hold_only_plain_values(self):
        """Vercel's builder reads the settings before Django starts, so lazy text breaks it."""
        module = importlib.import_module(settings.SETTINGS_MODULE)
        values = {name: getattr(module, name) for name in dir(module) if name.isupper()}

        def check(value):
            self.assertNotIsInstance(value, Promise)
            return str(value)

        json.dumps(values, default=check)

    def test_no_inline_scripts_or_styles(self):
        """The content security policy blocks them, so they would silently not work."""

        class Checker(HTMLParser):
            def handle_starttag(checker, tag, attrs):
                names = {name for name, _ in attrs}
                self.assertFalse({n for n in names if n.startswith("on")} | (names & {"style"}))
                self.assertFalse(tag == "style" or (tag == "script" and "src" not in names))

        for file in self.templates:
            with self.subTest(template=file.name):
                Checker().feed(re.sub(r"{%.*?%}", "", file.read_text(encoding="utf-8")))

    def test_arabic_translation_is_compiled_and_complete(self):
        source = Path(settings.LOCALE_PATHS[0], "ar/LC_MESSAGES/django.po")
        entries = re.findall(r'^msgid "(.+)"\nmsgstr "(.*)"$', source.read_text("utf-8"), re.M)
        self.assertGreater(len(entries), 150)
        with translation.override("ar"):
            for english, arabic in entries:
                with self.subTest(text=english):
                    self.assertTrue(arabic)
                    self.assertEqual(translation.gettext(english), arabic)
