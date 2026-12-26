"""Fixtures for the Selenium tests: Chrome, a live server and a signed-in user."""

import base64
import os
import shlex

import pytest
from django.conf import settings
from django.contrib.sessions.backends.db import SessionStore
from django.contrib.auth import BACKEND_SESSION_KEY, HASH_SESSION_KEY, SESSION_KEY
from selenium import webdriver
from selenium.webdriver.support.ui import WebDriverWait

from accounts.models import CustomUser
from household.models import Household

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
    driver = webdriver.Chrome(options=options)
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
def browser(chrome, live_server):
    """A signed-out browser. ``browser.open("/path/")`` loads a page of the app."""
    chrome.open = lambda path="/": chrome.get(live_server.url + path)
    chrome.wait = WebDriverWait(chrome, WAIT_SECONDS)
    chrome.open("/static/")  # cookies can only be cleared for the current site
    chrome.delete_all_cookies()
    chrome.get_log("browser")  # drop messages left by the previous test
    return chrome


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
    return browser


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Put a screenshot and the address in the HTML report when a test fails."""
    outcome = yield
    report = outcome.get_result()
    driver = item.funcargs.get("browser")
    html = item.config.pluginmanager.getplugin("html")
    if report.when != "call" or not report.failed or driver is None or html is None:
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
