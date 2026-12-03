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


HOME_ROOT = "//ParentCanvas/HomeCorner(Clone)"
TROPHY_POPUP = "//TrophyMCQPopup(Clone)"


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
        self.reopen_if_closed()
        onboarding = ("Enter your mobile number", "Enter School Code", SELECT_PROFILE, SELECT_AVATAR)
        if any(self.has_text(t, timeout=1) for t in onboarding):
            if self.has_text("Enter School Code", timeout=1):
                self.tap_text("Back")
                time.sleep(2)
            return login_to_home(self.alt)

        from utils import clear_view
        clear_view.clear_view(self.alt)
        for _ in range(tries):
            try:
                self.reopen_if_closed()
                self.dismiss_assessment_popup()
                quiz_open = self.alt.find_objects(By.PATH, "//MCQCanvasNew/MCQHud(Clone)")
                if not quiz_open and self.alt.find_objects(By.PATH, TROPHY_POPUP):
                    self._leave_content()          # Go back; restarts the app if it is stuck
                    time.sleep(2)
                    continue
                if self.alt.find_objects(By.PATH, HOME_ROOT + "/CourseParent/Stories"):
                    return self
                if blank_screen.looks_blank(self.alt):
                    blank_screen.report("ensure_home", self.alt, "blank while navigating to Home")
                if self._leave_content():
                    time.sleep(2)
                    continue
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

    def _leave_content(self) -> bool:
        """Step out of a screen that has no BackBtn of its own: the 'next lesson' offer,
        a trophy result, or a video (its back button sits inside the hidden controls, so
        its own click is invoked rather than tapping it)."""
        # Leaving a trophy quiz with Back (trophies only) asks "Do you want to submit your
        # answers ?" - user rule (2026-12-01): answer NO (leave without submitting).
        submit_no = self.alt.find_objects(By.PATH, "//SubmitAssessmentPopup(Clone)//NO")
        if submit_no:
            print("[popup] 'Do you want to submit your answers ?' -> NO")
            popup_tracker.record_simple("Submit answers", self.alt, "leaving a quiz", action="NO")
            submit_no[0].tap()
            return True
        # Inside a quiz: its own Back (the X on the quiz header).
        quiz_back = (self.alt.find_objects(By.PATH, "//MCQCanvasNew/MCQHud(Clone)/Headers/BackBtn")
                     or self.alt.find_objects(By.PATH, "//MCQCanvasNew/Mini_MCQHud(Clone)/Headers/BackBtn"))
        if quiz_back:
            quiz_back[0].tap()
            return True
        # Second popup when leaving a trophy: "Win a trophy !" with Go back / Start.
        # User rule (2026-12-01): Go back returns to the list, Start would begin the trophy again.
        go_back = self.alt.find_objects(By.PATH, TROPHY_POPUP + "/BOX/GoBack")
        if go_back:
            print("[popup] trophy 'Win a trophy !' -> Go back")
            popup_tracker.record_simple("Trophy start", self.alt, "leaving a trophy", action="Go back")
            go_back[0].tap()
            time.sleep(3)
            if self.alt.find_objects(By.PATH, TROPHY_POPUP):
                self.recover_from_stuck_trophy_popup()
            return True
        for path in ("//ParentCanvas/AutoMovePrefab(Clone)/CancelButton",
                     "//TrophyResultUIC(Clone)/AssementReview/NextBtn",
                     "//TrophyResultUIC(Clone)/ReviewBtn",
                     "//ResumeQuizPopUp(Clone)/BOX/Cross",
                     "//ResumeQuizPopUp(Clone)/BOX/Cross x button"):
            found = self.alt.find_objects(By.PATH, path)
            if found:
                found[0].tap()
                return True
        if self.alt.find_objects(By.PATH, "//ParentCanvas/Video Screen(Clone)"):
            back = self.alt.find_objects(By.PATH, "//ParentCanvas/Video Screen(Clone)/UI/back", enabled=False)
            if back:
                back[0].call_component_method("UnityEngine.UI.Button", "onClick.Invoke", "UnityEngine.UI",
                                              parameters=[])
                return True
        return False

    def reopen_if_closed(self) -> bool:
        """The app is no longer on screen (it closed or crashed): log it and open it again."""
        from utils import alt_connect, app_issues
        if alt_connect.app_in_front():
            return False
        app_issues.report("App was no longer on screen",
                          "The Student app had closed (or dropped to the background) in the middle "
                          "of the run; the phone was showing another screen. It was opened again.",
                          self.alt)
        assert alt_connect.restart_app(self.alt), "app did not come back after reopening it"
        return True

    def recover_from_stuck_trophy_popup(self) -> None:
        """The "Win a Trophy !" popup can get stuck on top of the app: Start greyed out, and
        Go back changes the screen underneath but the popup stays. Nothing in the app closes
        it, so it is logged as an app issue and the app is reopened."""
        from utils import alt_connect, app_issues
        app_issues.report(
            "'Win a Trophy !' popup stuck on screen",
            "The trophy start popup stayed on top of the app. Its Start button is greyed out and "
            "tapping Go back changes the screen underneath but does not close the popup, so the "
            "student cannot use the app until it is restarted.\n\n"
            "When it happens (noted by QA, 2026-12-02): the lesson is at 50% - its video was "
            "already played and its quiz was half attempted and left. Opening such a lesson "
            "again brings up this popup.\n\n"
            "Likely cause in the code: PopUpHandler.ShowTrophyStartDialog() replaces its "
            "trophyMcqStartHandler reference before HandlersManager.RegisterHandler() can refuse a "
            "second popup, so TrophyMCQStartDialogCompleted() unregisters the wrong handler and the "
            "first popup is never destroyed (logcat: 'Cannot unregister , handler no registered"
            "TROPHY_MCQ_START_HANDLER'). After that no trophy popup can open again in that session.",
            self.alt)
        assert alt_connect.restart_app(self.alt), "app did not come back after restarting it"

    def stars(self):
        """Star total shown on the Home header (None if it cannot be read)."""
        found = self.alt.find_objects(By.PATH, HOME_ROOT + "/Header/RightCorner/PointsBG/PointsText")
        digits = "".join(c for c in (found[0].get_text() or "") if c.isdigit()) if found else ""
        return int(digits) if digits else None

    def open(self, area: str, take_test: bool = False):
        self.tap_text(area)
        time.sleep(4)
        self.dismiss_assessment_popup(where=area, take_test=take_test)
        return self

    def back(self):
        self.alt.find_object(By.NAME, S.BACK_BTN).tap()
        time.sleep(2)
        return self
