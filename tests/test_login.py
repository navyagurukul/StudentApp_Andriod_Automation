"""Login flow (Student app) — real tests, driven via AltDriver over the relay.

Covers the login screen, mobile-field input, and the transition to the School
Code screen (and Back). We don't complete registration (that hits the backend).

The number has to be an unregistered one (a registered number logs straight in and
never shows "Enter School Code"). A random 10-digit number is picked; if it turns out
to be registered, the app is logged out with the Logout button on the Parent screen and
another number is tried. (Only if Logout does not work is the app's data wiped instead.)
Every number tried is noted in reports/login_number.md.
"""
import time

import pytest

from config import settings
from data import test_data
from screens.home_screen import HomeScreen
from screens.login_flow import login_to_home
from screens.login_screen import LoginScreen, S
from screens.parent_screen import ParentScreen
from utils import alt_connect, popup_tracker

MAX_NUMBERS = 4
chosen = {"mobile": None}
logout_problems: list[str] = []


def _note(number: str, outcome: str) -> None:
    print(f"\n[login] number {number}: {outcome}")
    settings.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    with open(settings.REPORTS_DIR / "login_number.md", "a", encoding="utf-8") as note:
        note.write(f"- {time.strftime('%Y-%m-%d %H:%M:%S')} · {number} · {outcome}\n")


def _fresh_start():
    """Fallback only: wipe the app's saved login and connect to the reopened app."""
    alt_connect.clear_app_data()
    alt_connect.launch_app()
    alt_connect.launch_permissions.clear()
    driver = alt_connect.wait_for_driver()
    for question in alt_connect.launch_permissions:
        popup_tracker.record_permission(None, "Login tests (fresh start)", question)
    return driver


def _logout(driver, session_driver, who: str):
    """Log out with the Logout button on the Parent screen (user rule, 2026-12-02).
    Returns the driver to carry on with (a new one only if a fresh start was needed)."""
    try:
        HomeScreen(driver).ensure_home()
        parent = ParentScreen(driver)
        assert parent.open(), "Parent screen did not open"
        assert parent.logout(), "login screen did not show after tapping Logout"
        print(f"\n[login] logged out {who} with the Logout button on the Parent screen")
        return driver
    except Exception as exc:
        print(f"\n[login] Logout button did not work for {who} ({type(exc).__name__}: {exc}); "
              f"starting the app fresh instead")
        logout_problems.append(f"{who}: {type(exc).__name__}: {exc}")
        if driver is not session_driver:
            alt_connect.close_driver(driver)
        return _fresh_start()


@pytest.fixture(scope="module")
def alt(alt):
    """These tests need the login screen, but the session is already logged in: log out
    with the Logout button, then find a number that is not registered (see the module note)."""
    session_driver = alt
    driver = _logout(session_driver, session_driver, settings.LOGIN_MOBILE)
    number = test_data.TEST_MOBILE
    for attempt in range(1, MAX_NUMBERS + 1):
        login = LoginScreen(driver).ensure_loaded()
        login.enter_mobile(number).tap_confirm()
        if login.has_text("Enter School Code", timeout=15):
            _note(number, "not registered - used for the login/registration tests")
            login.tap_text("Back")
            chosen["mobile"] = number
            break
        _note(number, "already registered (it logged straight in) - logged out, trying another")
        try:
            login_to_home(driver, mobile=number)
        except Exception as exc:
            print(f"\n[login] could not reach Home with {number}: {type(exc).__name__}")
        driver = _logout(driver, session_driver, number)
        number = test_data._random_mobile()
    else:
        _note(number, f"no unregistered number found in {MAX_NUMBERS} tries")
    yield driver
    if driver is not session_driver:
        alt_connect.close_driver(driver)


def _mobile() -> str:
    assert chosen["mobile"], (f"no unregistered number was found in {MAX_NUMBERS} tries "
                              f"(see reports/login_number.md)")
    return chosen["mobile"]


@pytest.mark.smoke
@pytest.mark.login
def test_logout_button_returns_to_login_screen(alt):
    assert not logout_problems, ("Logout button on the Parent screen did not log out: "
                                 + "; ".join(logout_problems))


@pytest.mark.smoke
@pytest.mark.login
def test_login_screen_loads(alt):
    login = LoginScreen(alt).ensure_loaded()
    assert login.has_name(S.MOBILE_FIELD), "mobile input 'Type mobile' not found"
    assert login.has_text(S.CONFIRM_TEXT), "'Confirm' button not found"


@pytest.mark.smoke
@pytest.mark.login
def test_mobile_field_accepts_input(alt):
    mobile = _mobile()
    login = LoginScreen(alt).ensure_loaded()
    login.enter_mobile(mobile)
    value = login.mobile_value()
    assert mobile in value, f"mobile field did not hold the typed value (got {value!r})"


@pytest.mark.login
def test_login_advances_to_school_code(alt):
    mobile = _mobile()
    login = LoginScreen(alt).ensure_loaded()
    school = login.submit_mobile(mobile)
    assert school.is_loaded(), "did not reach the School Code screen after Confirm"


@pytest.mark.login
def test_back_from_school_code_returns_to_login(alt):
    mobile = _mobile()
    login = LoginScreen(alt).ensure_loaded()
    school = login.submit_mobile(mobile)
    assert school.is_loaded()
    back = school.go_back()
    assert back.is_loaded(), "Back did not return to the login screen"
