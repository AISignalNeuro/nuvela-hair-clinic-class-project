"""
Django settings for the Nuvela Hair Clinic project.

Every value that differs between machines comes from environment variables
(see .env.example). PostgreSQL is the only supported database.
"""
from datetime import timedelta
from pathlib import Path
from urllib.parse import unquote, urlparse
import os

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env(name, default=None):
    return os.environ.get(name, default)


def env_bool(name, default=False):
    value = os.environ.get(name)
    return default if value is None else value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name, default=""):
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


def database_from_url(url):
    parts = urlparse(url)
    if parts.scheme not in {"postgres", "postgresql"}:
        raise ValueError("DATABASE_URL must be a postgresql:// URL")
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": parts.path.lstrip("/"),
        "USER": unquote(parts.username or ""),
        "PASSWORD": unquote(parts.password or ""),
        "HOST": parts.hostname or "localhost",
        "PORT": str(parts.port or 5432),
        "CONN_MAX_AGE": 60,
    }


# --- Core -------------------------------------------------------------------------
DEBUG = env_bool("DJANGO_DEBUG", False)
SECRET_KEY = env("DJANGO_SECRET_KEY", "dev-only-insecure-key" if DEBUG else None)
if not SECRET_KEY:
    raise RuntimeError("DJANGO_SECRET_KEY must be set when DJANGO_DEBUG is false")

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", "")
PUBLIC_URL = env("PUBLIC_URL", "http://localhost:8000").rstrip("/")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "corsheaders",
    # Project apps (see docs/ARCHITECTURE.md)
    "apps.core",
    "apps.accounts",
    "apps.clinic",
    "apps.doctors",
    "apps.appointments",
    "apps.journal",
    "apps.dashboard",
    "apps.api",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.core.middleware.ContentLanguageMiddleware",
    "apps.core.middleware.RequestLogMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.core.context_processors.site",
            ],
        },
    },
]

# --- Database -----------------------------------------------------------------------
DATABASES = {"default": database_from_url(env("DATABASE_URL", "postgresql://nuvela:nuvela@localhost:5432/nuvela"))}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Auth ---------------------------------------------------------------------------
AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = ["apps.accounts.backends.EmailOrPhoneBackend"]
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "dashboard:home"
LOGOUT_REDIRECT_URL = "core:home"
PASSWORD_RESET_TIMEOUT = 60 * 60 * 24 * 3  # e-mail verification links stay valid for 3 days

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Sessions & cookies ---------------------------------------------------------------
SESSION_ENGINE = "django.contrib.sessions.backends.db"  # stored in PostgreSQL (django_session)
SESSION_COOKIE_NAME = "nuvela_sid"
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14  # "remember me" keeps the session for 14 days
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = not DEBUG
SESSION_SAVE_EVERY_REQUEST = False
CSRF_COOKIE_SECURE = not DEBUG
LANGUAGE_COOKIE_NAME = "nuvela_lang"  # content language chosen with the switcher
LANGUAGE_COOKIE_AGE = 60 * 60 * 24 * 365

# --- I18n / time ----------------------------------------------------------------------
LANGUAGE_CODE = "en"
CONTENT_LOCALES = ["en", "tr", "ar"]
TIME_ZONE = "Europe/Istanbul"
USE_I18N = True
USE_TZ = True

# --- Static & media ---------------------------------------------------------------------
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
        if not DEBUG
        else "django.contrib.staticfiles.storage.StaticFilesStorage"
    },
}
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
UPLOAD_MAX_MB = int(env("UPLOAD_MAX_MB", "5"))
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024

# --- CORS (React frontend → /api/v1) ----------------------------------------------------
CORS_ALLOWED_ORIGINS = env_list("CORS_ORIGINS", "http://localhost:5173,http://localhost:4173")
CORS_URLS_REGEX = r"^/api/.*$"
CORS_ALLOW_HEADERS = ["accept", "accept-language", "authorization", "content-type"]

# --- E-mail & SMS ---------------------------------------------------------------------------
EMAIL_BACKEND = env("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", "localhost")
EMAIL_PORT = int(env("EMAIL_PORT", "25"))
EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", False)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "Nuvela Hair Clinic <no-reply@nuvela-clinic.example>")
SMS_BACKEND = env("SMS_BACKEND", "apps.core.sms.ConsoleSmsBackend")

# --- Tokens, OTP, booking rules ----------------------------------------------------------
JWT = {
    "ALGORITHM": "HS256",
    "ACCESS_TTL": timedelta(minutes=int(env("JWT_ACCESS_MINUTES", "15"))),
    "REFRESH_TTL": timedelta(days=int(env("JWT_REFRESH_DAYS", "30"))),
}
OTP = {
    "TTL_MINUTES": int(env("OTP_TTL_MINUTES", "5")),
    "MAX_ATTEMPTS": int(env("OTP_MAX_ATTEMPTS", "5")),
    "MAX_PER_WINDOW": 3,
    "WINDOW_MINUTES": 10,
    "DEV_ECHO": env_bool("OTP_DEV_ECHO", DEBUG),
}
BOOKING = {
    "MIN_LEAD_MINUTES": 60,  # earliest slot that can still be booked
    "MAX_DAYS_AHEAD": 60,
    "CANCEL_UNTIL_HOURS": 12,  # patients can cancel until 12 hours before the visit
    "REMINDER_HOURS": 24,
}
GOOGLE_CLIENT_ID = env("GOOGLE_CLIENT_ID", "")

# --- Cache (rate limiting) -----------------------------------------------------------------
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "nuvela"}}

# --- Security headers in production ---------------------------------------------------------
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
    SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", False)

# --- Logging: every app logs under "nuvela.<app>" -----------------------------------------
LOG_DIR = Path(env("LOG_DIR", BASE_DIR / "logs"))
LOG_DIR.mkdir(parents=True, exist_ok=True)


def _file_handler(name, level="INFO"):
    return {
        "class": "logging.handlers.RotatingFileHandler",
        "filename": LOG_DIR / name,
        "maxBytes": 2 * 1024 * 1024,
        "backupCount": 5,
        "encoding": "utf-8",
        "formatter": "verbose",
        "level": level,
    }


LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {"format": "{asctime} {levelname:<7} {name}: {message}", "style": "{"},
        "simple": {"format": "{levelname:<7} {name}: {message}", "style": "{"},
    },
    "filters": {"require_debug_true": {"()": "django.utils.log.RequireDebugTrue"}},
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "simple", "level": "INFO"},
        "app_file": _file_handler("nuvela.log"),
        "error_file": _file_handler("errors.log", "ERROR"),
        "security_file": _file_handler("security.log"),
        "requests_file": _file_handler("requests.log"),
        "sms_file": _file_handler("sms.log"),
    },
    "loggers": {
        "django": {"handlers": ["console", "error_file"], "level": "INFO"},
        "django.request": {"handlers": ["error_file"], "level": "ERROR", "propagate": True},
        "django.server": {"handlers": ["console"], "level": "INFO", "propagate": False},
        "nuvela": {"handlers": ["console", "app_file", "error_file"], "level": "INFO", "propagate": False},
        "nuvela.security": {"handlers": ["security_file", "console"], "level": "INFO", "propagate": False},
        "nuvela.requests": {"handlers": ["requests_file"], "level": "INFO", "propagate": False},
        "nuvela.sms": {"handlers": ["sms_file", "console"], "level": "INFO", "propagate": False},
    },
}
