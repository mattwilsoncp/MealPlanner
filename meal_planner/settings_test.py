"""Settings used by the test suite (see pytest.ini).

Same app, but nothing a test does can reach real data, real API keys or a
paid service, and password hashing is cheap enough to run in every setUp().
"""

import os
import tempfile
from pathlib import Path

import dj_database_url

# Set before importing the real settings: python-dotenv never overrides a
# variable that already exists, so values in a developer's .env are ignored.
os.environ["DEBUG"] = "False"
os.environ["DATABASE_URL"] = ""
os.environ["OPENROUTER_API_KEY"] = ""
os.environ["YOUTUBE_API_KEY"] = ""
os.environ["USDA_FDC_API_KEY"] = "DEMO_KEY"

from .settings import *  # noqa: E402,F401,F403

# In-memory SQLite by default. Set TEST_DATABASE_URL to run on PostgreSQL.
DATABASES = {
    "default": dj_database_url.parse(
        os.environ.get("TEST_DATABASE_URL") or "sqlite://:memory:"
    )
}

# The default PBKDF2 hasher is slow by design and took most of the suite's time.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Uploads made by tests must not land in the project's media/ folder.
MEDIA_ROOT = Path(tempfile.mkdtemp(prefix="mealplanner-test-media-"))

# The live server used by the Selenium tests speaks plain HTTP.
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SECURE_PROXY_SSL_HEADER = None
