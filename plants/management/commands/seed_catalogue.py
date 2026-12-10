import json

from django.conf import settings
from django.core.files import File
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand
from django.db import transaction

from plants.models import Country, Plant

CATALOGUE = settings.BASE_DIR / "plants" / "data" / "catalogue.json"


class Command(BaseCommand):
    help = "Add the starting plants and countries to an empty database. Never changes existing data."

    def handle(self, *args, **options):
        if Plant.objects.exists() or Country.objects.exists():
            self.stdout.write("The catalogue already has data; nothing to do.")
            return

        catalogue = json.loads(CATALOGUE.read_text(encoding="utf-8"))
        for entry in catalogue["countries"]:
            self.store_picture(entry["flag"])
        for entry in catalogue["plants"]:
            self.store_picture(entry["image"])

        with transaction.atomic():
            countries = {
                entry["name"]: Country.objects.create(**entry) for entry in catalogue["countries"]
            }
            for entry in catalogue["plants"]:
                names = entry.pop("countries")
                plant = Plant.objects.create(**entry)
                plant.countries.set(countries[name] for name in names)

        self.stdout.write(
            self.style.SUCCESS(
                f"Added {len(catalogue['plants'])} plants and {len(countries)} countries."
            )
        )

    def store_picture(self, name):
        """Copy a picture that ships with the code to the storage in use, if it is not there."""
        if not default_storage.exists(name):
            with (settings.BASE_DIR / "media" / name).open("rb") as picture:
                default_storage.save(name, File(picture))
