"""Django settings for easlweb project.

Deployment-specific settings are read from a website/.env file (see
.env.example).  Missing settings fall back to the safe defaults below,
so a fresh checkout runs with no configuration at all.
"""

from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

# No-op if the file does not exist.
environ.Env.read_env(BASE_DIR / ".env")
env = environ.Env()

STATIC_ROOT = BASE_DIR / "staticfiles"

# Security: always set a real SECRET_KEY via .env outside development.
# DEBUG must never be True in production — set DEBUG=False in .env.
SECRET_KEY = env(
    "SECRET_KEY",
    default="django-insecure-el+fj75-1irmmt1^dr)+7#mj-i&6iy7o^z=$w5@b(c#kue8loy",
)
DEBUG = env.bool("DEBUG", default=False)

ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["easl.hauteluce.net", "localhost"])

# Django 4+ requires explicit origins for HTTPS POSTs.
# http://localhost:5173 is the vite dev server for the `spa` app.
CSRF_TRUSTED_ORIGINS = env.list(
    "CSRF_TRUSTED_ORIGINS",
    default=["https://easl.hauteluce.net", "http://localhost:5173"],
)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "auditlog",
    "django_sqids",
    "easlweb",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    # Resolve Azure Easy Auth headers to request.user *before* auditlog
    # captures the actor (see easlweb/middleware.py).
    "easlweb.middleware.EasyAuthMiddleware",
    "auditlog.middleware.AuditlogMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Stamp X-App-Version on API responses so stale SPA tabs can detect a
    # new deploy (issue #15; see easlweb/middleware.py).
    "easlweb.middleware.AppVersionMiddleware",
]

ROOT_URLCONF = "easlweb.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "easlweb.wsgi.application"

# Set DATABASE_URL in .env to use another backend (e.g. postgres://...).
DATABASES = {
    "default": env.db_url(
        "DATABASE_URL",
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
    )
}

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

LANGUAGE_CODE = "en-us"

TIME_ZONE = "UTC"

USE_I18N = True

USE_TZ = True

# Static files
STATIC_URL = "static/"

MEDIA_ROOT = BASE_DIR / "media"
MEDIA_URL = "media/"

# Include the built SPA dist folders so collectstatic picks up JS/CSS
STATICFILES_DIRS = [
    BASE_DIR.parent / "spa" / "dist" / "static",
]

# Whitenoise: gzip + immutable file caching in production
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

# The SPA's Vite build embeds its own 8-char content hash in asset names
# (e.g. "style-AI1qv1xo.css"), and Django's manifest storage adds a second
# 12-char hex hash ("style-AI1qv1xo.8f04384f48fc.css"). The SPA references
# the Vite names, which whitenoise's manifest-based check doesn't recognise
# as hashed, so give it an explicit test covering both styles. The lookahead
# requires an uppercase letter or digit in the Vite-style hash so that
# unhashed originals with 8-char names (e.g. admin/js/calendar.js) don't match.
WHITENOISE_IMMUTABLE_FILE_TEST = (
    r"(?:^|-)(?=[0-9A-Za-z_-]*[0-9A-Z])[0-9A-Za-z_-]{8}\.[a-z0-9]+$"
    r"|\.[0-9a-f]{12}\.[a-z0-9]+$"
)

# Sqids — short, non-sequential IDs for URLs/APIs
DJANGO_SQIDS_MIN_LENGTH = 4
DJANGO_SQIDS_ALPHABET = "abcdefghjkmnpqrstwxyz"

# Email
MAILERS = {
    "default": {
        "BACKEND": "django.core.mail.backends.console.EmailBackend",
    },
}

AUTH_USER_MODEL = "easlweb.User"

LOGIN_URL = "/login/"
LOGIN_REDIRECT_URL = "/"
