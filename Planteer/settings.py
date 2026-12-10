"""
Django settings for Planteer.

Everything that differs between environments, and every secret, is read from
environment variables. See `.env.example` for the full list. Defaults are the
safe ones: with nothing configured, DEBUG is off.
"""

import os
import sys
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from django.utils.csp import CSP
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


def env_bool(name, default=False):
    value = os.environ.get(name, "").strip().lower()
    return value in {"1", "true", "yes", "on"} if value else default


def env_list(name):
    return [item.strip() for item in os.environ.get(name, "").split(",") if item.strip()]


# ---------------------------------------------------------------- Environment

TESTING = "test" in sys.argv[1:2]
ON_VERCEL = os.environ.get("VERCEL") == "1"
DEBUG = env_bool("DEBUG") and not ON_VERCEL

SECRET_KEY = os.environ.get("SECRET_KEY", "")
if not SECRET_KEY:
    if not (DEBUG or TESTING):
        raise ImproperlyConfigured(
            "SECRET_KEY is not set. Copy .env.example to .env for local development, "
            "or set it in the hosting provider's environment variables."
        )
    SECRET_KEY = "insecure-key-for-local-development-and-tests-only"

ALLOWED_HOSTS = ["127.0.0.1", "localhost", *env_list("ALLOWED_HOSTS")]
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")
if ON_VERCEL:
    # Vercel only routes hostnames assigned to this project to the app, so the
    # wildcard covers its production, branch and preview addresses.
    ALLOWED_HOSTS.append(".vercel.app")
    if host := os.environ.get("VERCEL_PROJECT_PRODUCTION_URL"):
        ALLOWED_HOSTS.append(host)

# ---------------------------------------------------------------- Application

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "core",
    "plants",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "core.middleware.ReadOnlyModeMiddleware",
]

ROOT_URLCONF = "Planteer.urls"
WSGI_APPLICATION = "Planteer.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.site",
            ],
        },
    },
]

# ------------------------------------------------------------------- Database

CATALOGUE_DATABASE = BASE_DIR / "catalogue.sqlite3"

# Vercel's file system is read-only at run time, so SQLite cannot store anything
# there. Without DATABASE_URL the site still shows the plant catalogue that
# build.py prepared, and forms that need to save say they are unavailable.
READ_ONLY_MODE = ON_VERCEL and not os.environ.get("DATABASE_URL")

if READ_ONLY_MODE:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": CATALOGUE_DATABASE,
        }
    }
    SESSION_ENGINE = "django.contrib.sessions.backends.signed_cookies"
else:
    DATABASES = {
        "default": dj_database_url.config(
            default=f"sqlite:///{(BASE_DIR / 'db.sqlite3').as_posix()}",
            conn_max_age=0 if ON_VERCEL else 60,
            conn_health_checks=True,
        )
    }

# ------------------------------------------------------------- Authentication

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{name}"}
    for name in (
        "UserAttributeSimilarityValidator",
        "MinimumLengthValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
    )
]

if TESTING:  # The real hasher is slow on purpose.
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "core:home"
LOGOUT_REDIRECT_URL = "core:home"

# ---------------------------------------------------------------------- Email

EMAIL_HOST = os.environ.get("EMAIL_HOST", "")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", default=True)
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "Planteer <noreply@localhost>")
if not EMAIL_HOST:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# Password reset needs a way to deliver the link, so it is only offered when
# email works (or in development, where the link is printed to the console).
PASSWORD_RESET_ENABLED = bool(EMAIL_HOST) or DEBUG or TESTING

# ------------------------------------------------------- Internationalisation

LANGUAGE_CODE = "en"
LANGUAGES = [("en", "English"), ("ar", "العربية")]
LOCALE_PATHS = [BASE_DIR / "locale"]
USE_I18N = True
TIME_ZONE = "Asia/Riyadh"
USE_TZ = True

# ----------------------------------------------------------- Static and media

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# Uploads go to an S3-compatible bucket when one is configured. Hosts with a
# temporary or read-only disk (such as Vercel) need this to keep uploads.
MEDIA_BUCKET = os.environ.get("AWS_STORAGE_BUCKET_NAME", "")
MEDIA_CUSTOM_DOMAIN = os.environ.get("AWS_S3_CUSTOM_DOMAIN", "")
USE_BUCKET = bool(MEDIA_BUCKET) and not TESTING
UPLOADS_ENABLED = USE_BUCKET or not ON_VERCEL

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG or TESTING
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        )
    },
}

media_sources = []
if USE_BUCKET:
    endpoint = os.environ.get("AWS_S3_ENDPOINT_URL", "")
    STORAGES["default"] = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "bucket_name": MEDIA_BUCKET,
            "endpoint_url": endpoint or None,
            "region_name": os.environ.get("AWS_S3_REGION_NAME") or None,
            "custom_domain": MEDIA_CUSTOM_DOMAIN or None,
            "default_acl": None,
            "file_overwrite": False,
            "querystring_auth": not MEDIA_CUSTOM_DOMAIN,
            "object_parameters": {"CacheControl": "public, max-age=31536000, immutable"},
        },
    }
    if MEDIA_CUSTOM_DOMAIN:
        media_sources = [f"https://{MEDIA_CUSTOM_DOMAIN.split('/')[0]}"]
    elif endpoint:
        media_sources = [endpoint.rstrip("/")]
    else:
        media_sources = ["https://*.amazonaws.com"]

# ------------------------------------------------------------------- Security

SECURE_CSP = {
    "default-src": [CSP.SELF],
    "script-src": [CSP.SELF, "https://cdn.jsdelivr.net"],
    "style-src": [
        CSP.SELF,
        "https://cdn.jsdelivr.net",
        "https://cdnjs.cloudflare.com",
        "https://fonts.googleapis.com",
    ],
    "font-src": [CSP.SELF, "https://cdnjs.cloudflare.com", "https://fonts.gstatic.com"],
    "img-src": [CSP.SELF, "data:", *media_sources],
    "object-src": [CSP.NONE],
    "base-uri": [CSP.SELF],
    "form-action": [CSP.SELF],
    "frame-ancestors": [CSP.NONE],
}

SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
X_FRAME_OPTIONS = "DENY"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
LANGUAGE_COOKIE_SAMESITE = "Lax"

# HTTPS is on by default outside development. Set USE_HTTPS=False only to try
# the production settings on a local http:// address.
if not (DEBUG or TESTING) and env_bool("USE_HTTPS", default=True):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    LANGUAGE_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True

# -------------------------------------------------------------------- Logging

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "CRITICAL" if TESTING else "INFO"},
}
