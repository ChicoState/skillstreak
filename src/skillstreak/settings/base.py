"""Shared Django settings for every SkillStreak environment."""

import os
import re
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parents[3]
INSTALLED_APPS = [
    "accounts.apps.AccountsConfig",
    "coins.apps.CoinsConfig",
    "wagers.apps.WagersConfig",
    "cosmetics.apps.CosmeticsConfig",
    "skills.apps.SkillsConfig",
    "dashboard.apps.DashboardConfig",
    "profiles.apps.ProfilesConfig",
    "social",
    "tracking.apps.TrackingConfig",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "skillstreak.urls"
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
                "cosmetics.context_processors.active_theme",
            ],
        },
    }
]
WSGI_APPLICATION = "skillstreak.wsgi.application"
ASGI_APPLICATION = "skillstreak.asgi.application"
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
WAGER_MIN_STAKE = 5
WAGER_MAX_STAKE = 100

AUTH_USER_MODEL = "accounts.User"
LOGIN_URL = "account-sign-in"
SESSION_ENGINE = "django.contrib.sessions.backends.db"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


def database_configuration(database_url: str) -> dict[str, dict[str, str | int]]:
    """Convert a PostgreSQL URL into Django's database configuration."""
    try:
        parsed_url = urlparse(database_url)
        query = parse_qs(parsed_url.query)
    except ValueError as error:
        raise ImproperlyConfigured("DATABASE_URL is not a valid PostgreSQL URL.") from error
    if (
        parsed_url.scheme not in {"postgres", "postgresql"}
        or not parsed_url.path
        or parsed_url.fragment
    ):
        raise ImproperlyConfigured("DATABASE_URL must be a PostgreSQL connection URL.")
    socket_path = query.get("host", [None])[0]
    host = parsed_url.hostname or ""
    if socket_path:
        if host or not socket_path.startswith("/"):
            raise ImproperlyConfigured("DATABASE_URL has an invalid Unix socket host.")
        host = socket_path
    if not host and not socket_path:
        raise ImproperlyConfigured("DATABASE_URL must include a database host.")
    return {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": unquote(parsed_url.path.lstrip("/")),
            "USER": unquote(parsed_url.username or ""),
            "PASSWORD": unquote(parsed_url.password or ""),
            "HOST": host,
            "PORT": parsed_url.port or "",
        }
    }


def cloud_sql_database_configuration(
    connection_name: str, database_name: str, username: str, password: str
) -> dict[str, dict[str, str | int]]:
    """Build PostgreSQL settings for a Cloud SQL Auth Proxy Unix socket."""
    if not re.fullmatch(r"[^/:]+:[^/:]+:[^/:]+", connection_name):
        raise ImproperlyConfigured(
            "CLOUD_SQL_CONNECTION_NAME must be in project:region:instance format."
        )
    if not database_name or not username or not password:
        raise ImproperlyConfigured(
            "CLOUD_SQL_DATABASE, CLOUD_SQL_USER, and CLOUD_SQL_PASSWORD must be set."
        )
    return {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": database_name,
            "USER": username,
            "PASSWORD": password,
            "HOST": f"/cloudsql/{connection_name}",
            "PORT": "5432",
        }
    }


def required_environment_value(name: str) -> str:
    """Return a required deployment setting without exposing its value."""
    value = os.getenv(name)
    if value:
        return value
    raise ImproperlyConfigured(f"{name} must be set.")
