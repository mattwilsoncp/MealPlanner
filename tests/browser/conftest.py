"""Fixtures for the Selenium tests: Chrome, a live server and a signed-in user."""

import base64
import os
import shlex

import pytest
from django.conf import settings
from django.contrib.sessions.backends.db import SessionStore
from django.contrib.auth import BACKEND_SESSION_KEY, HASH_SESSION_KEY, SESSION_KEY
from selenium import webdriver
from selenium.common.exceptions import NoAlertPresentException
from selenium.webdriver.support.ui import WebDriverWait

from accounts.models import CustomUser
from household.models import Household

from .steps import RecordedChrome

WAIT_SECONDS = 10

# The sticky header can cover a button that was scrolled into view, and icons have
# no size until Tailwind arrives from its CDN. Neither should decide a test, so
# clicks land on the same element with or without the CDN.
STEADY_LAYOUT = """
document.addEventListener('DOMContentLoaded', () => {
    const style = document.createElement('style');
    style.textContent = 'nav.nav { position: static !important } svg:not([width]) { max-width: 64px }';
    document.head.append(style);
});
"""


@pytest.fixture(scope="session")
def chrome():
    """One Chrome for the whole run.

    HEADED=1 shows the window. SELENIUM_CHROME_BINARY and SELENIUM_CHROME_ARGS
    pick another Chrome and add command-line switches.
    """
    options = webdriver.ChromeOptions()
    if os.environ.get("HEADED") != "1":
        options.add_argument("--headless=new")
    options.add_argument("--window-size=1400,1000")
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        # Chrome refuses to start as root (containers, CI) with its sandbox on.
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
    if binary := os.environ.get("SELENIUM_CHROME_BINARY"):
        options.binary_location = binary
    for argument in shlex.split(os.environ.get("SELENIUM_CHROME_ARGS", "")):
        options.add_argument(argument)
    # Confirm dialogs are answered by the tests, never by the driver.
    options.unhandled_prompt_behavior = "ignore"
    options.set_capability("goog:loggingPrefs", {"browser": "ALL"})
    driver = RecordedChrome(options=options)
    driver.set_page_load_timeout(30)
    driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": STEADY_LAYOUT})
    yield driver
    driver.quit()


@pytest.fixture
def user(transactional_db):
    return CustomUser.objects.create_user(
        username="casey",
        email="casey@example.com",
        password="browser-pass-123",
        household=Household.objects.create(name="Browser Home"),
    )


@pytest.fixture
def browser(chrome, live_server, request):
    """A signed-out browser. ``browser.open("/path/")`` loads a page of the app."""
    chrome.open = lambda path="/": chrome.get(live_server.url + path)
    chrome.wait = WebDriverWait(chrome, WAIT_SECONDS)
    chrome.open("/static/")  # cookies can only be cleared for the current site
    chrome.delete_all_cookies()
    chrome.get_log("browser")  # drop messages left by the previous test
    chrome.recorder.start(request.node.name)
    yield chrome
    try:
        # A dialog left open by a failed test would break the next one too.
        chrome.switch_to.alert.dismiss()
    except NoAlertPresentException:
        pass


@pytest.fixture
def signed_in(browser, user):
    """The browser with ``user`` signed in, without going through the login page."""
    session = SessionStore()
    session[SESSION_KEY] = str(user.pk)
    session[BACKEND_SESSION_KEY] = settings.AUTHENTICATION_BACKENDS[0]
    session[HASH_SESSION_KEY] = user.get_session_auth_hash()
    session.save()
    browser.add_cookie(
        {"name": settings.SESSION_COOKIE_NAME, "value": session.session_key, "path": "/"}
    )
    browser.recorder.note(
        f"Start signed in as {user.username}", no_image="Signed in before the first page opens."
    )
    return browser


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Save the steps of the test, and add a screenshot to the report if it failed."""
    outcome = yield
    report = outcome.get_result()
    driver = item.funcargs.get("browser")
    html = item.config.pluginmanager.getplugin("html")
    if report.when != "call" or driver is None:
        return
    # An expected failure (xfail) is reported by pytest as skipped.
    outcome = "known bug" if hasattr(report, "wasxfail") and report.skipped else report.outcome
    message = ""
    if report.failed:
        message = call.excinfo.exconly()
    elif report.skipped:
        message = getattr(report, "wasxfail", "") or str(call.excinfo.value)
    slug = driver.recorder.finish(item.nodeid, item.function.__doc__ or "", outcome, message)
    if html is None:
        return
    if slug:
        report.extras = [
            *getattr(report, "extras", []),
            html.extras.url(f"../steps/index.html#{slug}", name="Steps"),
        ]
    if not report.failed:
        return
    try:
        shot = base64.b64encode(driver.get_screenshot_as_png()).decode()
        report.extras = [
            *getattr(report, "extras", []),
            html.extras.png(shot),
            html.extras.text(driver.current_url, name="URL"),
        ]
    except Exception as error:  # a dead browser must not hide the real failure
        report.sections.append(("Screenshot", f"not available: {error}"))
