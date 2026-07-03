"""Development settings — loose CORS, debug on, console email."""
from .base import *  # noqa: F401,F403
from .base import env

DEBUG = env("DEBUG", default=True)

# Allow Vite dev server (5173) to call the API in dev.
CORS_ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]
CORS_ALLOW_CREDENTIALS = True

EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# --- FORCE TEST DATABASE NAME (DO NOT OVERWRITE) ---
if "default" in DATABASES:
    DATABASES["default"]["TEST"] = {
        "NAME": "test_vapt_central",
    }