"""Home / dashboard (Unity scene 'ParentsScreen') — the hub after login.

Content areas are text buttons: Fun Learn, Stories, Games, Word Fun, Tests.
Back to home from any area is the 'BackBtn' GameObject (a back-arrow icon).

Per QA rule: if the "take a test" assessment popup appears, tap **Later**
(never Take Test) and continue with the intended navigation.
"""
from __future__ import annotations

import time

from alttester import By

from screens.base_screen import BaseScreen
from utils import popup_tracker


class S:
    STORIES = "Stories"
    WORD_FUN = "Word Fun"
    TESTS = "Tests"
    FUN_LEARN = "Fun Learn"
    GAMES = "Games"
    BACK_BTN = "BackBtn"          # By.NAME — back-arrow icon
    ASSESSMENT_LATER = "Later"    # dismiss the assessment/take-a-test popup


class HomeScreen(BaseScreen):
    def is_loaded(self, timeout: int = 20) -> bool:
        return self.has_text(S.WORD_FUN, timeout=timeout) and self.has_text(S.STORIES, timeout=3)

    def dismiss_assessment_popup(self, where: str = "Home", take_test: bool = False):
        """Handle the Welcome Back + assessment popups per the QA rules (logged in
        utils/popup_tracker): Welcome Back -> note names, Continue; assessment ->
        Later, or Take Test only when testing assessments."""
        popup_tracker.handle_popups(self.alt, where=where, take_test=take_test)
        return self

    def ensure_home(self, tries: int = 8):
        """Get to the home hub from wherever we are (sub-screen, Begin scene,
        or a popup), dismissing the assessment popup along the way. If a blank/
        unresponsive screen is hit, capture evidence and keep trying."""
        from utils import blank_screen
        from screens.login_flow import login_to_home, SELECT_AVATAR, SELECT_PROFILE

        # Fresh start / logged out / profile chooser: log in instead of tapping Back
        # (tapping Back + Continue on the profile chooser once switched the profile).
        onboarding = ("Enter your mobile number", "Enter School Code", SELECT_PROFILE, SELECT_AVATAR)
        if any(self.has_text(t, timeout=1) for t in onboarding):
            if self.has_text("Enter School Code", timeout=1):
                self.tap_text("Back")
                time.sleep(2)
            return login_to_home(self.alt)

        for _ in range(tries):
            try:
                self.dismiss_assessment_popup()
                if self.has_text(S.WORD_FUN, timeout=2) and self.has_text(S.STORIES, timeout=1):
                    return self
                if blank_screen.looks_blank(self.alt):
                    blank_screen.report("ensure_home", self.alt, "blank while navigating to Home")
                try:
                    self.alt.find_object(By.NAME, S.BACK_BTN).tap()
                except Exception:
                    for t in ("Enter", "Skip", "Continue", "Close"):
                        if self.has_text(t, timeout=1):
                            self.tap_text(t)
                            break
            except Exception:
                # command timeout / transient — likely a stuck screen; note and retry
                blank_screen.report("ensure_home", self.alt, "command timeout during navigation")
            time.sleep(2)
        assert self.is_loaded(), "could not reach the Home hub"
        return self

    def open(self, area: str, take_test: bool = False):
        self.tap_text(area)
        time.sleep(4)
        self.dismiss_assessment_popup(where=area, take_test=take_test)
        return self

    def back(self):
        self.alt.find_object(By.NAME, S.BACK_BTN).tap()
        time.sleep(2)
        return self
