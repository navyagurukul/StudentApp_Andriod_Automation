"""pytest fixtures: one AltDriver connection per session + screenshot-on-failure.

If no AltServer is reachable (the license-gated broker isn't running), the `alt`
fixture SKIPS rather than fails every test — so an infra outage reads as
"skipped: AltServer unavailable", not a wall of red. Real assertion failures still
fail normally.
"""
from __future__ import annotations

import pytest

from config import settings
from utils.alt_connect import open_driver, close_driver

settings.SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)


def pytest_collection_modifyitems(session, config, items):
    """Session setup logs in first, so the login-SCREEN tests run last: they clear the
    app again (tests/test_login.py) to see a fresh login screen."""
    items.sort(key=lambda item: 1 if "test_login" in item.nodeid else 0)


def pytest_sessionstart(session):
    from utils import popup_tracker
    popup_tracker.reset()


def pytest_terminal_summary(terminalreporter):
    """Print how often each popup (Welcome Back / assessment) appeared and where."""
    from utils import popup_tracker
    terminalreporter.write_sep("-", "popups")
    terminalreporter.write_line(popup_tracker.write_summary())


@pytest.fixture(scope="session")
def alt():
    try:
        driver = open_driver()
    except ConnectionError as exc:
        pytest.skip(f"AltServer unavailable — {exc}")
        return
    from utils import alt_connect, popup_tracker
    for question in alt_connect.launch_permissions:
        popup_tracker.record_permission(None, "App launch", question)
    # Run order (user rule): permissions allowed -> log in with the mobile number
    # -> popup rules -> tests. login_to_home applies the popup rules on the way.
    if settings.CLEAR_APP_DATA:
        from screens.login_flow import login_to_home
        login_to_home(driver)
        print(f"\n[setup] logged in with {settings.LOGIN_MOBILE} as {settings.STUDENT_PROFILE!r}; Home reached")
    try:
        yield driver
    finally:
        close_driver(driver)


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    """Capture a screenshot when a test fails, saved under reports/screenshots/."""
    outcome = yield
    report = outcome.get_result()
    # Report on failures in setup (fixtures) or the call itself — a blank/
    # unresponsive screen often surfaces as a fixture command timeout.
    if report.when not in ("setup", "call") or not report.failed:
        return
    driver = item.funcargs.get("alt")
    safe = item.nodeid.replace("/", "_").replace("::", "__").replace(".py", "")
    path = settings.SCREENSHOTS_DIR / f"{safe}.png"
    try:
        if driver is not None:
            driver.get_png_screenshot(str(path))
            print(f"\n[screenshot] {path}")
    except Exception as exc:  # pragma: no cover - best effort
        print(f"\n[screenshot failed] {exc}")

    # Capture blank-screen evidence (adb screenshot + logcat + scene) for every
    # failure so app issues (e.g. blank screens) are reported with context.
    try:
        from utils import blank_screen
        blank_screen.report(safe, driver, reason=f"{report.when} failure: {item.nodeid}")
    except Exception as exc:  # pragma: no cover
        print(f"\n[diagnostics failed] {exc}")
