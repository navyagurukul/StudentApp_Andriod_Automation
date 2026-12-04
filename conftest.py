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


# Run order: connect, Home, then the four sections one after another, the Parent screen,
# and the login-SCREEN tests last (they clear the app again to see a fresh login screen).
RUN_ORDER = ["test_connectivity", "test_home", "test_content", "test_stories", "test_wordfun",
             "test_funlearn", "test_tests_section", "test_parent_screen", "test_login"]


def pytest_addoption(parser):
    group = parser.getgroup("student app")
    group.addoption("--lessons", type=int, default=6,
                    help="lessons to play in each of Stories / Word Fun / Fun Learn (default 6)")
    group.addoption("--all-lessons", action="store_true", default=False,
                    help="the full pass: every lesson of every section, plus the ten-attempt rule")
    group.addoption("--ten-attempts", action="store_true", default=False,
                    help="also replay one Stories lesson until stars stop being given (ten-attempt rule)")


def pytest_collection_modifyitems(session, config, items):
    def position(item):
        for index, name in enumerate(RUN_ORDER):
            if f"{name}.py" in item.nodeid:
                return index
        return RUN_ORDER.index("test_login") - 1      # anything new runs before the login tests
    items.sort(key=position)


def pytest_sessionstart(session):
    from utils import app_issues, popup_tracker
    popup_tracker.reset()
    app_issues.reset()


def pytest_terminal_summary(terminalreporter):
    """Print how often each popup (Welcome Back / assessment) appeared and where."""
    from utils import popup_tracker
    terminalreporter.write_sep("-", "popups")
    terminalreporter.write_line(popup_tracker.write_summary())
    from utils import app_issues
    terminalreporter.write_sep("-", "app issues")
    terminalreporter.write_line(app_issues.summary())
    from utils import clear_view
    terminalreporter.write_line(f"Overlays closed: AltTester green popup x{clear_view.closed['green_popup']}, "
                                f"development log console x{clear_view.closed['log_console']}")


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
    from utils import clear_view
    clear_view.clear_view(driver)          # green AltTester popup + development log console
    # Run order (user rule): permissions allowed -> log in with the mobile number
    # -> popup rules -> tests. login_to_home applies the popup rules on the way.
    if settings.CLEAR_APP_DATA:
        from screens.login_flow import login_to_home
        login_to_home(driver)
        print(f"\n[setup] logged in with {settings.LOGIN_MOBILE} as {settings.STUDENT_PROFILE!r}; Home reached")
    clear_view.clear_view(driver)
    try:
        yield driver
    finally:
        close_driver(driver)


@pytest.fixture(autouse=True)
def _clear_view(request):
    """Before every test: close the green popup / log console if they came back."""
    if "alt" in request.fixturenames:
        from utils import clear_view
        try:
            clear_view.clear_view(request.getfixturevalue("alt"))
        except Exception as exc:  # pragma: no cover - never block a test on this
            print(f"[clear view] skipped: {type(exc).__name__}")
    yield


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
