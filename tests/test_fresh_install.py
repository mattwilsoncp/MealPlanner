"""Setting the project up on an empty database, the way a new install does."""

import os
import subprocess
import sys

import pytest
from django.conf import settings


@pytest.mark.service
@pytest.mark.xfail(
    strict=True,
    reason="InventoryAssignCategoryView.VALID_CATEGORIES queries the database at import time, "
    "so 'manage.py migrate' fails on an empty database",
)
def test_migrate_works_on_an_empty_database(tmp_path):
    result = subprocess.run(
        [sys.executable, "manage.py", "migrate"],
        cwd=settings.BASE_DIR,
        env={
            **os.environ,
            "DJANGO_SETTINGS_MODULE": "meal_planner.settings_test",
            "TEST_DATABASE_URL": f"sqlite:///{tmp_path / 'fresh.sqlite3'}",
        },
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr[-1500:]
