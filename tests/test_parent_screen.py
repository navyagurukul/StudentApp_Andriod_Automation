"""Parent screen: the Logout option is there.

Logout signs the student out at once (the app has no confirmation), so it is checked, not
pressed - the login-screen tests that run last start from a cleared app instead.
"""
import pytest

from screens.home_screen import HomeScreen
from screens.parent_screen import ParentScreen


@pytest.mark.profile
def test_parent_screen_shows_logout(alt):
    HomeScreen(alt).ensure_home()
    parent = ParentScreen(alt)
    try:
        assert parent.open(), "Parent screen did not open from the Home header"
        print(f"[parent screen] tabs: {parent.tabs()}; logout label: {parent.logout_label()!r}")
        assert parent.logout_option() is not None, "Logout option is not shown on the Parent screen"
    finally:
        parent.back()
        HomeScreen(alt).ensure_home()
