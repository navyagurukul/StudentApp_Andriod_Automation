"""Fresh-start login: login screen -> Home hub (ParentsScreen).

Flow seen on build 4.0.2.4 with the QA test login (no OTP):
  Enter your mobile number -> Confirm -> Select Profile (tap a name, NEXT >)
  -> Select your Avatar (Save) -> Begin scene (Skip) -> Home + popups.
Android permission prompts (record audio, notifications) are allowed whenever they show.
"""
from __future__ import annotations

import time

from alttester import By

from config import settings
from screens.base_screen import BaseScreen
from screens.login_screen import LoginScreen
from utils import popup_tracker
from utils.alt_connect import allow_permission_prompts

SELECT_PROFILE = "Select Profile"
SELECT_AVATAR = "Select your Avatar"


def _visible_text(alt, text: str) -> bool:
    return any(o.enabled for o in alt.find_objects_which_contain(By.TEXT, text))


def _allow_permissions(alt, where: str) -> None:
    for question in allow_permission_prompts(max_prompts=3, wait_s=0.3):
        popup_tracker.record_permission(alt, where, question)


def _wait_gone(alt, text: str, max_s: float) -> None:
    """Carry on as soon as the screen has moved on, instead of always waiting the full time."""
    end = time.time() + max_s
    time.sleep(1)
    while time.time() < end:
        try:
            if not _visible_text(alt, text):
                return
        except Exception:
            pass
        time.sleep(0.5)


def choose_profile(alt, profile: str) -> None:
    screen = BaseScreen(alt)
    if _visible_text(alt, profile):
        screen.tap_text(profile)
    else:
        print(f"[login] profile {profile!r} not listed; keeping the default selection")
    time.sleep(1)
    screen.tap_text("NEXT")
    _wait_gone(alt, SELECT_PROFILE, 4)


def login_to_home(alt, mobile: str | None = None, profile: str | None = None, max_steps: int = 12):
    """Drive whatever onboarding screen is showing until the Home hub is reached."""
    from screens.home_screen import HomeScreen

    mobile = mobile or settings.LOGIN_MOBILE
    profile = profile or settings.STUDENT_PROFILE
    screen = BaseScreen(alt)
    home = HomeScreen(alt)

    for _ in range(max_steps):
        _allow_permissions(alt, "Login flow")
        popup_tracker.handle_popups(alt, where="Login flow")
        if home.is_loaded(timeout=2):
            return home
        if _visible_text(alt, "Enter your mobile number"):
            LoginScreen(alt).enter_mobile(mobile).tap_confirm()
            print(f"[login] entered {mobile}")
            _wait_gone(alt, "Enter your mobile number", 6)
        elif _visible_text(alt, SELECT_PROFILE):
            choose_profile(alt, profile)
        elif _visible_text(alt, SELECT_AVATAR):
            screen.tap_text("Save")
            _wait_gone(alt, SELECT_AVATAR, 8)
        elif _visible_text(alt, "Skip"):
            screen.tap_text("Skip")
            _wait_gone(alt, "Skip", 8)
        else:
            time.sleep(4)  # loading / downloading theme
    assert home.is_loaded(), "login did not reach the Home hub"
    return home
