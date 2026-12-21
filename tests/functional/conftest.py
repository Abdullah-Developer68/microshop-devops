"""Selenium WebDriver fixtures + screenshot-on-failure hook for the functional tests."""
import os
import time

import pytest
from selenium import webdriver

APP_URL = os.getenv("APP_URL", "http://localhost:5000")
SELENIUM_URL = os.getenv("SELENIUM_URL", "http://localhost:4444/wd/hub")
SCREENSHOT_DIR = os.path.join(os.path.dirname(__file__), "..", "reports", "screenshots")


@pytest.fixture(scope="session")
def app_url():
    return APP_URL


@pytest.fixture
def driver():
    options = webdriver.ChromeOptions()
    options.add_argument("--headless=new")
    options.add_argument("--window-size=1366,900")
    options.add_argument("--no-sandbox")
    last_error = None
    for _ in range(20):  # the grid may still be starting
        try:
            drv = webdriver.Remote(command_executor=SELENIUM_URL, options=options)
            break
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            time.sleep(3)
    else:
        raise RuntimeError(f"Selenium grid not reachable: {last_error}")
    drv.implicitly_wait(5)
    yield drv
    drv.quit()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """On a failed test, save a PNG screenshot and embed it into the HTML report."""
    outcome = yield
    report = outcome.get_result()
    if report.when != "call" or not report.failed:
        return
    drv = item.funcargs.get("driver")
    if drv is None:
        return
    os.makedirs(SCREENSHOT_DIR, exist_ok=True)
    path = os.path.join(SCREENSHOT_DIR, f"{item.name}.png")
    drv.save_screenshot(path)
    print(f"Screenshot of failed test saved to {path}")
    html = item.config.pluginmanager.getplugin("html")
    if html is not None:
        extras = getattr(report, "extras", [])
        extras.append(html.extras.image(drv.get_screenshot_as_base64(), "Failure screenshot"))
        extras.append(html.extras.url(drv.current_url, "Page URL"))
        report.extras = extras


def wait_for_app(url, timeout=90):
    import urllib.request
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{url}/health", timeout=3) as r:
                if r.status == 200:
                    return
        except Exception:  # noqa: BLE001
            time.sleep(2)
    raise RuntimeError(f"{url} did not become healthy")


def pytest_sessionstart(session):
    wait_for_app(APP_URL)
