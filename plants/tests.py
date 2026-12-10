import json
import tempfile
from datetime import date
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from PIL import Image

from . import images
from .models import Comment, Country, Plant

User = get_user_model()

temporary_media = tempfile.TemporaryDirectory()


def tearDownModule():
    temporary_media.cleanup()


def make_plant(name="Basil", **changes):
    values = {
        "about": "A fragrant herb for cooking.", "used_for": "Cooking", "category": "edible",
        "is_edible": True, "light_requirement": "Bright Light", "watering": "Frequently",
    }
    return Plant.objects.create(name=name, **(values | changes))


def picture(format="PNG", size=(40, 30), name="photo.png", **options):
    data = BytesIO()
    Image.new("RGB", size, "green").save(data, format, **options)
    return SimpleUploadedFile(name, data.getvalue(), content_type="image/png")


class BrowsingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.egypt = Country.objects.create(name="Egypt", flag="countries/eg.png")
        cls.peru = Country.objects.create(name="Peru", flag="countries/pe.png")
        cls.basil = make_plant()
        cls.basil.countries.set([cls.egypt, cls.peru])
        cls.cactus = make_plant("Cactus", category="indoor", is_edible=False)
        cls.cactus.countries.set([cls.peru])

    def names(self, query, url="/plants/all/"):
        return [plant.name for plant in self.client.get(url + query).context["page_obj"]]

    def test_filters(self):
        for query, expected in {
            "": ["Basil", "Cactus"],
            "?search=BAS": ["Basil"],
            "?search=%20basil%20": ["Basil"],
            "?category=indoor": ["Cactus"],
            "?is_edible=true": ["Basil"],
            "?is_edible=false": ["Cactus"],
            f"?country={self.egypt.pk}": ["Basil"],
            f"?country={self.peru.pk}&is_edible=false": ["Cactus"],
            "?search=nothing": [],
            "?search=%25": [],
            "?search=' OR 1=1 --": [],
        }.items():
            with self.subTest(query=query):
                self.assertEqual(self.names(query), expected)

    def test_meaningless_filters_are_ignored(self):
        """Regression: ?country=abc used to be a server error."""
        for query in (
            "?country=abc", "?country=999999", "?country=-1", "?country=99999999999999999999999",
            "?category=unknown", "?is_edible=maybe", "?page=abc", "?page=999", "?search=%00",
            "?search=" + "x" * 5000,
        ):
            for url in ("/plants/all/", "/plants/plants/"):
                with self.subTest(url=url, query=query[:30]):
                    self.assertEqual(self.client.get(url + query).status_code, 200)

    def test_search_text_is_escaped(self):
        response = self.client.get('/plants/all/?search="><script>alert(1)</script>')
        self.assertNotContains(response, "<script>alert(1)")

    def test_preview_counts_all_results_and_keeps_filters(self):
        """Regression: the page showed the number of visible cards, and lost the filters."""
        for number in range(10):
            make_plant(f"Herb {number}")
        response = self.client.get("/plants/plants/?search=herb")
        self.assertEqual(response.context["total"], 10)
        self.assertContains(response, "/plants/all/?search=herb")

    def test_pages_keep_filters_and_show_each_plant_once(self):
        for number in range(12):
            make_plant(f"Herb {number}")
        self.assertContains(self.client.get("/plants/all/?search=herb"), "?search=herb&amp;page=2")
        seen = self.names("?search=herb&page=1") + self.names("?search=herb&page=2")
        self.assertEqual(len(set(seen)), 12)

    def test_old_search_address(self):
        response = self.client.get("/plants/search/?search=basil&country=abc")
        self.assertRedirects(response, "/plants/all/?search=basil")

    def test_country_page(self):
        response = self.client.get(f"/plants/countries/{self.egypt.pk}/")
        self.assertContains(response, "Basil")
        self.assertNotContains(response, "Cactus")
        self.assertEqual(self.client.get("/plants/countries/999/").status_code, 404)

    def test_detail_page(self):
        response = self.client.get(f"/plants/{self.basil.pk}/detail/")
        self.assertContains(response, "A fragrant herb for cooking.")
        self.assertContains(response, "Egypt")
        self.assertEqual(self.client.get("/plants/999/detail/").status_code, 404)

    def test_detail_queries_do_not_grow_with_comments(self):
        url = f"/plants/{self.basil.pk}/detail/"
        for number in range(5):
            user = User.objects.create_user(f"user{number}")
            Comment.objects.create(plant=self.basil, user=user, content="Nice")
        with self.assertNumQueries(4):  # Plant, countries, comments with users, related plants.
            self.client.get(url)

    def test_plant_of_the_day_changes_daily(self):
        chosen = set()
        for day in (1, 2):
            with patch("plants.models.timezone.localdate", return_value=date(2026, 1, day)):
                chosen.add(Plant.objects.of_the_day())
        self.assertEqual(chosen, {self.basil, self.cactus})


class CommentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.plant = make_plant()
        cls.url = f"/plants/{cls.plant.pk}/detail/"
        cls.user = User.objects.create_user("noura")

    def test_visitor_must_log_in(self):
        response = self.client.post(self.url, {"content": "Hello"})
        self.assertRedirects(response, f"/accounts/login/?next={self.url}")
        self.assertFalse(Comment.objects.exists())

    def test_user_comments_as_themselves(self):
        other = User.objects.create_user("other")
        self.client.force_login(self.user)
        self.client.post(self.url, {"content": "Grows well!", "user": other.pk, "plant": 999})
        comment = Comment.objects.get()
        self.assertEqual((comment.user, comment.plant), (self.user, self.plant))

    def test_length_limits(self):
        self.client.force_login(self.user)
        for content, valid in (("", False), ("   ", False), ("x" * 1000, True), ("x" * 1001, False)):
            with self.subTest(length=len(content)):
                Comment.objects.all().delete()
                self.client.post(self.url, {"content": content})
                self.assertEqual(Comment.objects.count(), int(valid))

    def test_comment_is_escaped(self):
        Comment.objects.create(plant=self.plant, user=self.user, content="<script>alert(1)</script>")
        self.assertNotContains(self.client.get(self.url), "<script>alert(1)")


@override_settings(MEDIA_ROOT=temporary_media.name)
class PlantManagementTests(TestCase):
    data = {
        "name": "Mint", "about": "A refreshing herb.", "used_for": "Tea and cooking",
        "light_requirement": "Medium", "watering": "Often", "category": "edible",
    }

    @classmethod
    def setUpTestData(cls):
        cls.plant = make_plant()
        cls.country = Country.objects.create(name="Egypt", flag="countries/eg.png")
        cls.admin = User.objects.create_superuser("root")

    def urls(self):
        return ["/plants/new/", f"/plants/{self.plant.pk}/update/", f"/plants/{self.plant.pk}/delete/"]

    def assertPlantsUnchanged(self):
        self.assertEqual([plant.name for plant in Plant.objects.all()], ["Basil"])

    def test_only_permitted_staff_can_manage_plants(self):
        regular = User.objects.create_user("regular")
        staff = User.objects.create_user("staff", is_staff=True)
        for user, status in ((None, 302), (regular, 403), (staff, 403)):
            if user:
                self.client.force_login(user)
            for url in self.urls():
                with self.subTest(user=user, url=url):
                    self.assertEqual(self.client.get(url).status_code, status)
                    self.assertEqual(self.client.post(url, self.data).status_code, status)
        self.assertPlantsUnchanged()

    def test_each_permission_opens_only_its_page(self):
        editor = User.objects.create_user("editor", is_staff=True)
        editor.user_permissions.add(Permission.objects.get(codename="change_plant"))
        self.client.force_login(editor)
        self.assertEqual([self.client.get(url).status_code for url in self.urls()], [403, 200, 403])
        page = self.client.get(f"/plants/{self.plant.pk}/detail/")
        self.assertContains(page, "/update/")
        self.assertNotContains(page, "/delete/")

    def test_create(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            "/plants/new/", self.data | {"countries": [self.country.pk], "image": picture()}
        )
        plant = Plant.objects.get(name="Mint")
        self.assertRedirects(response, f"/plants/{plant.pk}/detail/")
        self.assertEqual(list(plant.countries.all()), [self.country])
        response = self.client.get(plant.image.url)
        self.assertEqual(response.status_code, 200)
        response.close()

    def test_create_rejects_bad_input(self):
        self.client.force_login(self.admin)
        for field, value in (
            ("name", ""), ("name", " a "), ("name", "x" * 101), ("about", "short"),
            ("used_for", "abc"), ("light_requirement", "x"), ("watering", "x" * 101),
            ("category", "unknown"), ("countries", ["999"]),
        ):
            with self.subTest(field=field):
                response = self.client.post("/plants/new/", self.data | {field: value})
                self.assertIn(field, response.context["form"].errors)
        self.assertPlantsUnchanged()

    def test_update_without_new_picture_keeps_the_old_one(self):
        Plant.objects.filter(pk=self.plant.pk).update(image="plants/Basil.jpg")
        self.client.force_login(self.admin)
        self.client.post(f"/plants/{self.plant.pk}/update/", self.data)
        self.plant.refresh_from_db()
        self.assertEqual((self.plant.name, self.plant.image.name), ("Mint", "plants/Basil.jpg"))

    def test_delete_asks_first(self):
        """Regression: the confirmation page failed because its template name was misspelt."""
        self.client.force_login(self.admin)
        url = f"/plants/{self.plant.pk}/delete/"
        self.assertContains(self.client.get(url), "This cannot be undone")
        self.assertPlantsUnchanged()
        self.assertRedirects(self.client.post(url), "/plants/plants/")
        self.assertFalse(Plant.objects.exists())

    def upload(self, file, url="/plants/new/"):
        self.client.force_login(self.admin)
        return self.client.post(url, self.data | {"image": file})

    def test_upload_is_converted_and_stripped(self):
        exif = Image.Exif()
        exif[0x010E] = "secret location"
        self.upload(picture("JPEG", (3000, 1500), "../../photo.html", exif=exif))
        image = Plant.objects.get(name="Mint").image
        self.assertRegex(image.name, r"^plants/[0-9a-f]{32}\.webp$")
        with Image.open(image.path) as saved:
            self.assertEqual((saved.format, saved.size), ("WEBP", (1400, 700)))
            self.assertFalse(saved.getexif())

    def test_unsafe_uploads_are_refused(self):
        damaged = picture(size=(300, 300)).read()[:200]
        files = {
            "script": SimpleUploadedFile("x.png", b"<script>alert(1)</script>"),
            "svg": SimpleUploadedFile("x.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>"),
            "gif": picture("GIF", name="x.gif"),
            "damaged": SimpleUploadedFile("x.png", damaged),
            "empty": SimpleUploadedFile("x.png", b""),
            "too large": SimpleUploadedFile("x.png", b"0" * (images.MAX_UPLOAD_BYTES + 1)),
        }
        for label, file in files.items():
            for url in ("/plants/new/", "/admin/plants/plant/add/"):
                with self.subTest(file=label, url=url):
                    file.seek(0)
                    self.assertEqual(self.upload(file, url).status_code, 200)
        with patch.object(images, "MAX_PIXELS", 100):
            self.assertContains(self.upload(picture()), "dimensions are too large")
        self.assertPlantsUnchanged()

    @override_settings(UPLOADS_ENABLED=False)
    def test_upload_on_a_host_that_cannot_keep_files(self):
        self.assertContains(self.upload(picture()), "uploads are not available")
        self.assertRedirects(self.upload(""), f"/plants/{Plant.objects.get(name='Mint').pk}/detail/")


class PictureTests(TestCase):
    """Regression: production did not serve media files, so every plant picture was broken."""

    def test_pictures_are_served_with_debug_off(self):
        self.assertFalse(settings.DEBUG)
        response = self.client.get("/media/plants/Basil.jpg")
        self.assertEqual(response.headers["Content-Type"], "image/jpeg")
        self.assertIn("public", response.headers["Cache-Control"])
        self.assertTrue(b"".join(response.streaming_content))

    def test_only_media_files_are_served(self):
        for path in ("../db.sqlite3", "..%2Fmanage.py", "%2e%2e/manage.py", "plants/", "", "none.jpg"):
            with self.subTest(path=path):
                self.assertIn(self.client.get("/media/" + path).status_code, (400, 404))

    def test_plants_without_a_picture_show_the_placeholder(self):
        """Regression: the detail page failed for such a plant, and for its related plants."""
        plant = make_plant()
        make_plant("Mint")
        for url in ("/", "/plants/plants/", "/plants/all/", f"/plants/{plant.pk}/detail/"):
            with self.subTest(url=url):
                self.assertContains(self.client.get(url), 'src="/static/images/plant-placeholder.svg"')

    def test_missing_files_have_a_fallback(self):
        plant = make_plant(image="plants/gone.jpg")
        response = self.client.get(f"/plants/{plant.pk}/detail/")
        self.assertContains(response, 'data-fallback="/static/images/plant-placeholder.svg"')


class FinderTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.snake = make_plant(
            "Snake Plant", category="indoor", is_edible=False,
            light_requirement="Low Light", watering="Rarely",
        )
        cls.aloe = make_plant("Aloe Vera", category="indoor", is_edible=False, watering="Rarely")
        cls.basil = make_plant()

    def ask(self, message):
        """Send a message and return the last reply: a plant or a reply code."""
        response = self.client.post("/plants/find/", {"message": message}, follow=True)
        self.assertEqual(response.status_code, 200)
        reply = response.context["conversation"][-1]
        return reply.get("plant") or reply.get("reply")

    def test_requests_in_both_languages(self):
        for message, expected in {
            "I want an INDOOR plant with low light": self.snake,
            "نبتة داخلية إضاءة منخفضة": self.snake,
            "أبي نبتة داخلية قليلة الري": self.aloe,
            "أبي نبتة صالحة للأكل": self.basil,
            "something edible": self.basil,
            "tell me about aloe vera": self.aloe,
            "outdoor": "no_match",
            "hello": "unclear",
            "؟؟؟ (((": "unclear",
        }.items():
            with self.subTest(message=message):
                self.assertEqual(self.ask(message), expected)

    def test_another_option(self):
        """Regression: the wording the finder itself suggested was not understood."""
        for wording in ("another option", "خيار آخر", "خيار اخر", "أبي خيار ثاني"):
            with self.subTest(wording=wording):
                self.assertEqual(self.ask("indoor"), self.aloe)
                self.assertEqual(self.ask(wording), self.snake)
                self.assertEqual(self.ask(wording), "no_more")

    def test_shortcuts_are_understood_in_arabic(self):
        self.client.post("/i18n/setlang/", {"language": "ar"})
        self.ask("داخلية")
        page = self.client.get("/plants/find/").content.decode()
        suggestions = [part.split('"')[0] for part in page.split('data-suggestion="')[1:]]
        self.assertEqual(len(suggestions), 3)
        for suggestion, expected in zip(suggestions, (self.aloe, self.basil, "no_more")):
            with self.subTest(suggestion=suggestion):
                self.assertEqual(self.ask(suggestion), expected)

    def test_deleted_plants_are_skipped(self):
        """Regression: asking for another option after a plant was deleted was a server error."""
        self.ask("indoor")
        self.snake.delete()
        self.assertEqual(self.ask("another option"), "no_more")
        self.aloe.delete()
        self.assertContains(self.client.get("/plants/find/"), "no longer in the catalogue")

    def test_start_over_and_empty_message(self):
        self.ask("indoor")
        self.client.post("/plants/find/", {"message": "   "})
        self.assertEqual(len(self.client.get("/plants/find/").context["conversation"]), 2)
        self.client.post("/plants/find/", {"reset": "1"})
        self.assertEqual(self.client.get("/plants/find/").context["conversation"], [])

    @override_settings(SESSION_ENGINE="django.contrib.sessions.backends.signed_cookies")
    def test_long_conversation_fits_in_a_cookie(self):
        for number in range(30):
            self.ask(f"داخلية {number} " + "نص طويل " * 60)
        self.assertLess(len(self.client.cookies["sessionid"].value), 4000)

    def test_message_is_escaped(self):
        response = self.client.post("/plants/find/", {"message": "<b>indoor</b>"}, follow=True)
        self.assertContains(response, "&lt;b&gt;indoor&lt;/b&gt;")


class SeedCatalogueTests(TestCase):
    def seed(self):
        output = StringIO()
        call_command("seed_catalogue", stdout=output)
        return output.getvalue()

    def test_fills_an_empty_database_once(self):
        self.seed()
        count = Plant.objects.count()
        self.assertGreater(count, 10)
        Plant.objects.first().delete()
        self.assertIn("nothing to do", self.seed())
        self.assertEqual(Plant.objects.count(), count - 1)

    def test_every_picture_is_in_the_repository(self):
        catalogue = json.loads(Path(settings.BASE_DIR, "plants/data/catalogue.json").read_text("utf-8"))
        names = [p["image"] for p in catalogue["plants"]] + [c["flag"] for c in catalogue["countries"]]
        for name in names:
            with self.subTest(name=name), Image.open(Path(settings.BASE_DIR, "media", name)) as image:
                image.verify()

    def test_pictures_are_copied_to_other_storage(self):
        with tempfile.TemporaryDirectory() as folder, self.settings(MEDIA_ROOT=folder):
            self.seed()
            self.assertTrue(Path(folder, Plant.objects.first().image.name).is_file())
