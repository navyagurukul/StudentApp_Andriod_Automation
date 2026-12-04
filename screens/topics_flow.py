"""Stories and Word Fun end to end: topic list -> topic -> lesson -> video -> quiz -> next lesson.

Both areas share one layout (paths from the earlier Stories / Word Fun page objects):

  Home button   //ParentCanvas/HomeCorner(Clone)/CourseParent/Stories   (or .../WordFun)
  Topics        //ParentCanvas/ModulesPrefab(Clone)/MyTrophiesParent/Mask/TopicParent/<topic id>
                more topics: ModulesPrefab(Clone)/MoreButton     back: ModulesPrefab(Clone)/Header/BackBtn
  Lessons       //ParentCanvas/SubModulesPrefab(Clone)/MyTrophiesParent/Mask/SubTopicParent/Subtopic(Clone)
                back: SubModulesPrefab(Clone)/Header/BackBtn

Once a lesson is open the content is the same as Fun Learn (video with languages, parts
popup, trophy quiz, questions, "next lesson" screen), so the lesson loop is FunLearnFlow's.

Env: STORIES_TOPIC / WORDFUN_TOPIC = which topic to open (1 = first, default 1).
"""
from __future__ import annotations

import os
import time

from alttester import By

from screens.funlearn_flow import FunLearnFlow
from screens.quiz_flow import find_all, first, press
from utils import popup_tracker

MODULES = "//ParentCanvas/ModulesPrefab(Clone)"
TOPICS = MODULES + "/MyTrophiesParent/Mask/TopicParent/*"
SUBMODULES = "//ParentCanvas/SubModulesPrefab(Clone)"
SUBTOPICS = SUBMODULES + "/MyTrophiesParent/Mask/SubTopicParent/*"


def label_of(alt, obj) -> str:
    """Visible label of a list tile: its ChapterText, else the first text up to three levels down."""
    for child in find_all(alt, f"//*[@id={obj.id}]/ChapterText"):
        try:
            text = " ".join((child.get_text() or "").split())
        except Exception:
            text = ""
        if text:
            return text
    for depth in ("/*", "/*/*", "/*/*/*"):
        for child in find_all(alt, f"//*[@id={obj.id}]{depth}"):
            try:
                text = " ".join((child.get_text() or "").split())
            except Exception:
                continue
            if len(text) >= 2 and not text.isdigit():
                return text
    return ""


class TopicsFlow(FunLearnFlow):
    HOME_BUTTONS: tuple = ()
    HOME_TEXT = ""
    TOPIC_ENV = ""
    LANGUAGE_MODE_DEFAULT = "first"
    STARS_PATHS = (SUBMODULES + "/Header/RightCorner/PointsBG/PointsText",)

    def __init__(self, alt, topic_number: int | None = None):
        super().__init__(alt)
        self.topic_number = topic_number
        self.topic = ""
        self.topics: list[str] = []

    # "On the map" for the lesson loop = the lesson list of the open topic.
    def unit_objects(self) -> list:
        return [s for s in find_all(self.alt, SUBTOPICS) if s.name.startswith("Subtopic")]

    def topic_objects(self) -> list:
        return find_all(self.alt, TOPICS)

    def open(self, timeout: int = 60) -> None:
        button = first(self.alt, *self.HOME_BUTTONS)
        if button is not None:
            press(button)
        else:
            from screens.base_screen import BaseScreen
            BaseScreen(self.alt).tap_text(self.HOME_TEXT)

        topics = self._wait_for(self.topic_objects, timeout, where=self.AREA)
        assert topics, f"{self.AREA}: topic list did not load (nothing under ModulesPrefab/.../TopicParent)"
        time.sleep(2)
        topics = self.topic_objects() or topics
        self.topics = [label_of(self.alt, t) or t.name for t in topics]
        print(f"[{self.AREA.lower()}] {len(topics)} topic(s): " + ", ".join(self.topics))

        wanted = self.topic_number or max(1, int(os.getenv(self.TOPIC_ENV, "1") or 1))
        index = min(wanted, len(topics)) - 1
        self.topic = self.topics[index]
        print(f"[{self.AREA.lower()}] opening topic {index + 1}: {self.topic}")
        press(topics[index])

        lessons = self._wait_for(self.unit_objects, timeout, where=f"{self.AREA} / {self.topic}")
        assert lessons, f"{self.AREA}: topic {self.topic!r} shows no lessons (no Subtopic under SubModulesPrefab)"
        time.sleep(2)

    def _wait_for(self, finder, timeout: int, where: str) -> list:
        end = time.time() + timeout
        while time.time() < end:
            popup_tracker.handle_popups(self.alt, where=where)
            self._dismiss_other_popups()
            found = finder()
            if found:
                return found
            time.sleep(1.5)
        return []

    def map_lessons(self, max_units: int = 3) -> list[dict]:   # max_units: unused, one list per topic
        out = []
        for number, item in enumerate(self.unit_objects(), 1):
            name = label_of(self.alt, item) or f"lesson {number}"
            done = bool(find_all(self.alt, f"//*[@id={item.id}]/TickMark"))
            out.append({"unit": self.topic, "name": name, "done": done, "obj": item})
        return out

    def back_home(self) -> None:
        """Lesson list -> topic list -> Home."""
        for path in (SUBMODULES + "/Header/BackBtn", MODULES + "/Header/BackBtn"):
            button = first(self.alt, path)
            if button is not None:
                press(button)
                time.sleep(2)


class StoriesFlow(TopicsFlow):
    # Stories keeps the original behaviour: screen taps, and Next tapped on the next-lesson screen.
    PRESS_BY_ONCLICK = False
    TAP_AUTOMOVE_NEXT = True
    AREA = "Stories"
    REPORT_MD = "stories_report.md"
    REPORT_JSON = "stories_report.json"
    HOME_BUTTONS = ("//ParentCanvas/HomeCorner(Clone)/CourseParent/Stories",)
    HOME_TEXT = "Stories"
    TOPIC_ENV = "STORIES_TOPIC"


class WordFunFlow(TopicsFlow):
    # Word Fun only (user rules 2026-12-03): press navigation buttons by their own onClick
    # (no screen taps), and never tap Next on the next-lesson screen - it moves on by itself
    # after 5 s, and a tap during that makes the app open the following trophy twice.
    PRESS_BY_ONCLICK = True
    TAP_AUTOMOVE_NEXT = False
    AREA = "Word Fun"
    REPORT_MD = "wordfun_report.md"
    REPORT_JSON = "wordfun_report.json"
    HOME_BUTTONS = ("//ParentCanvas/HomeCorner(Clone)/CourseParent/WordFun",)
    HOME_TEXT = "Word Fun"
    TOPIC_ENV = "WORDFUN_TOPIC"
