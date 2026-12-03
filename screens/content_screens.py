"""Content-area screen objects (reached from the Home hub): Stories, WordFun,
Tests (Quiz), Fun Learn, and the video player. Selectors confirmed live via
AltDriver exploration.
"""
from __future__ import annotations

import time

from alttester import By

from screens.base_screen import BaseScreen


class StoriesScreen(BaseScreen):
    def is_loaded(self, timeout: int = 15) -> bool:
        # Title 'Stories' on the stories screen.
        return self.has_name("Title", timeout=timeout) and self.has_text("Stories", timeout=3)


class WordFunScreen(BaseScreen):
    def is_loaded(self, timeout: int = 15) -> bool:
        # Title 'WordFun' + chapters (e.g. Phonics).
        return self.has_text("WordFun", timeout=timeout) or self.has_text("Phonics", timeout=3)


class QuizScreen(BaseScreen):
    """Tests == the Quiz/assessment area (Completed / Pending tabs)."""

    def is_loaded(self, timeout: int = 15) -> bool:
        return self.has_text("Pending", timeout=timeout) and self.has_text("Completed", timeout=3)


class FunLearnScreen(BaseScreen):
    """Fun Learn holds the video lessons (units of lessons)."""

    # Map items that are not video lessons (stories, trophies, practice games).
    NON_VIDEO_PREFIXES = ("HW Story", "Trophy", "Play", "Story Telling", "Help", "Unit ")

    def is_loaded(self, timeout: int = 15) -> bool:
        return self.has_text("Unit", timeout=timeout)

    def lesson_names(self) -> list[str]:
        """Lesson labels on this profile's Fun Learn map, in map order (no hardcoded names)."""
        names: list[str] = []
        for obj in self.alt.find_objects(By.PATH, "//*[@component=TextMeshProUGUI]"):
            if not obj.enabled or obj.name == "Title":
                continue
            try:
                text = " ".join((obj.get_text() or "").split())
            except Exception:
                continue
            if len(text) < 3 or text.isdigit() or text.startswith(self.NON_VIDEO_PREFIXES):
                continue
            if text not in names:
                names.append(text)
        return names

    def open_lesson(self, name: str):
        self.tap_text(name)
        time.sleep(7)  # video buffers/starts
        return VideoPlayer(self.alt)

    def open_first_video(self, max_tries: int = 4):
        """Open the first lesson on the map that plays a video. FUN_LEARN_LESSON
        (env) picks a specific lesson instead. Returns (player, lesson_name)."""
        import os
        wanted = os.getenv("FUN_LEARN_LESSON", "").strip()
        candidates = [wanted] if wanted else self.lesson_names()
        tried = []
        for name in candidates[:max_tries]:
            tried.append(name)
            player = self.open_lesson(name)
            if player.is_playing(timeout=12):
                print(f"[fun learn] playing lesson: {name}")
                return player, name
            try:  # not a video (or locked popup) -> back to the map and try the next one
                self.alt.find_object(By.NAME, "BackBtn").tap()
                time.sleep(3)
            except Exception:
                pass
        raise AssertionError(f"no Fun Learn lesson opened a video; tried {tried} of {candidates}")


class VideoPlayer(BaseScreen):
    SLIDER = "Slider"          # By.NAME — the timeline slider (UnityEngine.UI.Slider + SliderDrag)
    CURRENT_TIME = "currentTime"
    SCREEN = "//ParentCanvas/Video Screen(Clone)"
    TAP_BUTTON = SCREEN + "/TapBtn"            # full-screen button that shows the controls
    CONTROLS_SLIDER = SCREEN + "/UI/bg/Slider"  # only active while the controls are shown

    def controls_shown(self) -> bool:
        try:
            return bool(self.alt.find_objects(By.PATH, self.CONTROLS_SLIDER))
        except Exception:
            return False

    def reveal_controls(self, timeout: float = 4) -> bool:
        """Show the timeline / Language / Speed bar (it hides itself after ~5 s).
        A tap at screen coordinates does not open it on build 4.0.2.4; tapping the
        TapBtn object does. Only tap when hidden, so we never toggle it off."""
        if self.controls_shown():
            return True
        try:
            button = self.alt.find_object(By.PATH, self.TAP_BUTTON)
            try:
                button.tap()
            except Exception:
                button.call_component_method("UnityEngine.UI.Button", "onClick.Invoke", "UnityEngine.UI",
                                             parameters=[])
        except Exception:
            return False
        end = time.time() + timeout
        while time.time() < end:
            if self.controls_shown():
                return True
            time.sleep(0.3)
        return False

    def is_playing(self, timeout: int = 25) -> bool:
        # The video screen is open when the VideoPlayer object exists; the
        # timeline/controls stay hidden until the video is tapped.
        return self.has_name("Video Player", timeout=timeout) or \
            self.has_name("Video Screen(Clone)", timeout=3)

    def _video(self, prop: str):
        try:
            return self.alt.find_object(By.PATH, self.SCREEN + "/Video Player").get_component_property(
                "UnityEngine.Video.VideoPlayer", prop, "UnityEngine.VideoModule")
        except Exception:
            return None

    def _paused(self) -> bool:
        try:
            return float(self._video("playbackSpeed")) == 0.0
        except (TypeError, ValueError):
            return False

    def _ui_player(self, method: str, *parameters) -> None:
        """Call a method of the app's UIVideoPlayer (it sits on the Video Screen root)."""
        self.alt.find_object(By.PATH, self.SCREEN).call_component_method(
            "UIVideoPlayer", method, "Assembly-CSharp", parameters=list(parameters))

    def slider_value(self):
        try:
            slider = self.alt.find_objects(By.PATH, self.CONTROLS_SLIDER, enabled=False)[0]
            return float(slider.get_component_property("UnityEngine.UI.Slider", "value", "UnityEngine.UI"))
        except Exception:
            return None

    def seek_to_end(self, fraction: float = 0.97):
        """Per QA rule: don't watch the whole video - show the timeline and drag its handle
        to the end. Records the slider value reached in `self.last_value` (~1.0 = the end).

        The app pauses the video when a drag starts (UIVideoPlayer.OnPointerDown) and seeks +
        resumes when the finger lifts (SliderDrag.OnPointerUp). AltTester's drag moves the
        handle but its finger-up never reaches the slider, which leaves the video paused for
        good - so when that happens the drag is finished with the app's own OnPointerUp."""
        w, h = self.alt.get_application_screensize()
        self.reveal_controls()
        slider = self.alt.find_object(By.PATH, self.CONTROLS_SLIDER)
        handle = self.alt.find_object(By.PATH, self.CONTROLS_SLIDER + "/Handle Slide Area/Handle")
        was_paused = self._paused()
        self.alt.swipe([handle.x, handle.y], [w - 200, slider.y], duration=1.5)
        time.sleep(1)
        value = self.slider_value()
        self.last_value = value if value is not None else 1.0   # slider gone -> video already ended
        if value is not None and self._paused() and not was_paused:
            self._ui_player("OnPointerUp", min(value, fraction))
            time.sleep(1)
            if self._paused():                                    # still held: press play
                self._ui_player("ONClickedVideoPause")
        return self

    def resume_if_paused(self) -> bool:
        """Un-pause a video that was left paused (returns True when it had to)."""
        if not self._paused():
            return False
        self._ui_player("ONClickedVideoPause")
        time.sleep(1)
        return True

    def play(self):
        """Tap the play/pause button."""
        try:
            self.alt.find_object(By.NAME, "play and puase").tap()
        except Exception:
            pass
        time.sleep(2)
        return self

    def continue_to_quiz(self, timeout: int = 30) -> bool:
        """Per QA flow: after seeking to the end, click Play; if the Next/Retry
        popup appears, click Next so the quiz continues. Returns True if Next was
        taken (a quiz followed), False if the video just completed (no quiz)."""
        self.play()
        end = time.time() + timeout
        while time.time() < end:
            if self.has_text("Next", timeout=2):
                self.tap_text("Next")
                return True
            if not self.has_name("Video Player", timeout=1):
                return False  # video closed with no quiz
            time.sleep(2)
        return False

    def has_ended(self, timeout: int = 8) -> bool:
        """After seeking to the end the player closes -> the Slider is gone."""
        end = time.time() + timeout
        while time.time() < end:
            if not self.has_name(self.SLIDER, timeout=1):
                return True
            time.sleep(1)
        return False
