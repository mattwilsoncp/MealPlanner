"""Suite-wide pytest hooks: test types and report headers."""

import os

import pytest

from tests.suite_types import TEST_TYPES, classify


def pytest_configure(config):
    for test_type in TEST_TYPES:
        config.addinivalue_line("markers", f"{test_type.marker}: {test_type.description}")


@pytest.hookimpl(tryfirst=True)  # before pytest applies -m
def pytest_collection_modifyitems(items):
    for item in items:
        marker = classify(
            item.path.as_posix(),
            item.cls.__name__ if item.cls else "",
            {mark.name for mark in item.iter_markers()},
        )
        item.add_marker(marker)


@pytest.hookimpl(optionalhook=True)
def pytest_html_report_title(report):
    report.title = os.environ.get("SUITE_REPORT_TITLE", "MealPlanner tests")


@pytest.hookimpl(optionalhook=True)
def pytest_html_results_summary(prefix):
    if "SUITE_REPORT_TITLE" in os.environ:
        prefix.append('<p><a href="../index.html">&larr; Back to the suite summary</a></p>')
