"""Environment-driven settings. Nothing secret is hard-coded; every value
has a safe local-development default so the app runs with no setup."""
import logging
import os


def _env_bool(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name, default):
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


# Require sign-in before the app can be used. Off by default so existing
# single-user local behaviour is unchanged.
REQUIRE_LOGIN = _env_bool("RESUME_ANALYZER_REQUIRE_LOGIN", False)
# Largest accepted resume upload, in megabytes.
MAX_UPLOAD_MB = _env_int("RESUME_ANALYZER_MAX_UPLOAD_MB", 10)
LOG_LEVEL = os.environ.get("RESUME_ANALYZER_LOG_LEVEL", "INFO").upper()
# Optional override for where the SQLite file lives (e.g. a mounted volume).
DB_DIR_OVERRIDE = os.environ.get("RESUME_ANALYZER_DB_DIR")


def setup_logging():
    """Configure logging once. Callers must never log resume content."""
    logging.basicConfig(
        level=getattr(logging, LOG_LEVEL, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
