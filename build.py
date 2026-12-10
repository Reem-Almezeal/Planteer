"""Build step for Vercel (see vercel.json): prepares the database before each release."""

import os

import django
from django.conf import settings
from django.core.management import call_command

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "Planteer.settings")


def main():
    django.setup()
    if settings.READ_ONLY_MODE:
        print("DATABASE_URL is not set: building a read-only plant catalogue.")
        settings.CATALOGUE_DATABASE.unlink(missing_ok=True)
    call_command("migrate", interactive=False)
    call_command("seed_catalogue")


if __name__ == "__main__":
    main()
