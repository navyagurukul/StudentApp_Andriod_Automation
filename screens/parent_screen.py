"""Parent screen (Parent's Corner), opened from the Home header. Holds the Logout option.

  Home button   //ParentCanvas/HomeCorner(Clone)/Header/Parent's Corner
  Screen        //ParentCornerUIC(Clone)        tabs: Header/Menu Details/*
  Logout        //ParentCornerUIC(Clone)/Header/LogOut
  Back          //ParentCornerUIC(Clone)/Header/BackBtn

Logout has no confirmation in the app (it signs out at once). The parent-screen test only
checks that the option is there; the login tests press it (logout()) to get to the login screen.
"""
from __future__ import annotations

import time

from screens.home_screen import HOME_ROOT
from screens.quiz_flow import find_all, first, press, text_of

SCREEN = "//ParentCornerUIC(Clone)"
LOGOUT = SCREEN + "/Header/LogOut"
BACK = SCREEN + "/Header/BackBtn"


class ParentScreen:
    def __init__(self, alt):
        self.alt = alt

    def open(self, timeout: int = 20) -> bool:
        button = next((o for o in find_all(self.alt, HOME_ROOT + "/Header/*") if "Parent" in o.name), None)
        assert button is not None, "Parent's Corner button not found on the Home header"
        press(button)
        end = time.time() + timeout
        while time.time() < end:
            if find_all(self.alt, SCREEN):
                time.sleep(1.5)
                return True
            time.sleep(1)
        return False

    def logout_option(self):
        return first(self.alt, LOGOUT)

    def logout_label(self) -> str:
        option = self.logout_option()
        if option is None:
            return ""
        for child in find_all(self.alt, f"//*[@id={option.id}]/*"):
            label = text_of(self.alt, child)
            if label:
                return label
        return text_of(self.alt, option)

    def logout(self, timeout: int = 40) -> bool:
        """Tap Logout; True once the login screen ("Enter your mobile number") is showing."""
        from alttester import By
        option = self.logout_option()
        assert option is not None, "Logout option is not shown on the Parent screen"
        press(option)
        end = time.time() + timeout
        while time.time() < end:
            try:
                if any(o.enabled for o in self.alt.find_objects_which_contain(
                        By.TEXT, "Enter your mobile number")):
                    return True
            except Exception:
                pass
            time.sleep(1)
        return False

    def tabs(self) -> list[str]:
        return [o.name for o in find_all(self.alt, SCREEN + "/Header/Menu Details/*")]

    def back(self) -> None:
        button = first(self.alt, BACK)
        if button is not None:
            press(button)
            time.sleep(2)
