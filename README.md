# Planteer

Planteer is a bilingual (English and Arabic) plant catalogue built with Django. Visitors browse real
plants, see what light and water each one needs, and describe what they want to get a suggestion.

**Live site:** https://planteerweb.vercel.app

![Home page](docs/screenshots/home.jpg)

| Plants | Plant details | Plant finder (phone, Arabic, dark) |
| --- | --- | --- |
| ![Plant list with filters](docs/screenshots/plants.jpg) | ![Plant details](docs/screenshots/detail.jpg) | ![Plant finder](docs/screenshots/finder-ar.jpg) |

## Features

- **Catalogue:** search by name; filter by category, country and edibility; pages for each plant and
  country; related plants; a plant of the day.
- **Plant finder:** understands short requests in English or Arabic, such as "indoor plant with low
  watering". It matches known words against the catalogue; it does not use AI.
- **Accounts:** register, log in with an email or username, change or reset a password, and comment
  on plants.
- **Administration:** staff add, edit and delete plants and read contact messages. Each action needs
  its own Django permission.
- **Interface:** right-to-left layout for Arabic, dark theme, and layouts for phones, tablets and
  desktops.

## Technology

Python 3.12+, Django 6, PostgreSQL or SQLite, Pillow, WhiteNoise, Bootstrap 5, and plain CSS and
JavaScript. Uploads can go to any S3-compatible storage through django-storages.

## Run it locally

```bash
git clone https://github.com/Reem-Almezeal/Planteer.git
cd Planteer
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # Windows: copy .env.example .env
python manage.py migrate
python manage.py seed_catalogue
python manage.py createsuperuser
python manage.py runserver
```

Open http://127.0.0.1:8000. `seed_catalogue` adds the starting plants and countries to an empty
database and never changes existing data.

## Configuration

Settings come from environment variables, or from a `.env` file that Git ignores.
[`.env.example`](.env.example) describes each one. With nothing set, debug mode is off and the site
refuses to start without a `SECRET_KEY`.

**Database:** SQLite by default. Set `DATABASE_URL` to use PostgreSQL.

**Uploaded pictures:** saved in `media/` by default. Set the `AWS_*` variables to use a bucket.

## Tests

```bash
python manage.py test core.tests plants.tests   # Fast: no browser needed
```

The browser tests run the main journeys in Chromium, Firefox and WebKit, at phone, tablet and desktop
sizes. They are skipped when Playwright is not installed.

```bash
pip install -r requirements-dev.txt
playwright install chromium firefox webkit
python manage.py test
```

## Deployment

The project is set up for Vercel. On each release, `build.py` applies the migrations and fills an
empty database with the starting catalogue, then Vercel collects the static files.
[LAUNCH.md](LAUNCH.md) lists the steps for going live.

Vercel's disk is read-only, so storing anything needs a database. Without `DATABASE_URL` the site runs
as a read-only catalogue: browsing and the plant finder work, and forms say they are unavailable.

On another host, run `python build.py` and `python manage.py collectstatic`, then serve
`Planteer.wsgi` with a WSGI server behind an HTTPS proxy that sets `X-Forwarded-Proto` itself.

## Security

- Contact messages are visible only to staff with the `core.view_contact` permission, checked on the
  server.
- Uploads must be JPG, PNG or WebP. They are re-encoded, which removes metadata and hidden content,
  and stored under a random name.
- A strict content security policy blocks inline scripts. HTTPS, HSTS and secure cookies are on
  outside development.

## Project structure

```
Planteer/   Settings and root addresses
core/       Home, about, contact, accounts, shared templates and styles
plants/     Catalogue, plant finder, uploads, starting data
locale/     Arabic translation
media/      Pictures of the starting catalogue
build.py    Release step
```

After changing translated text, run `python manage.py makemessages -l ar --ignore venv` and
`python manage.py compilemessages --ignore venv`, and commit the `.mo` file too.

## Known limitations

- The interface is translated, but plant names and descriptions are stored in one language.
- The plant finder knows a fixed list of words.
- There is no limit on login attempts or form submissions beyond a spam trap on the contact form.
- Comments can be removed only in the admin.
- "Compare plants" and "Upload and identify" are planned and marked as such on the site.
