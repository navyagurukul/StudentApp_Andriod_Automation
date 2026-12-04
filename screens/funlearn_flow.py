"""Fun Learn end to end: map -> lesson -> video -> quiz -> continue to the next lesson.

Same content path the app uses for Stories / Word Fun, on Fun Learn's own map screen.
Object names are from the Unity project (MyLearningContainer.prefab, UIVideoPlayer,
GameFlowController) and an earlier live hierarchy dump:

  Home button     //ParentCanvas/HomeCorner(Clone)/MyLearningIcon          (label "Fun Learn")
  Map             //ParentCanvas/MyLearningContainer(Clone)/ScrollView/ViewPort/Content
    unit          Unit_<N>Point(Clone)   child Title = "Unit 1 - ..."
    lesson        Unit.../PlayAbleArea/SubItem, SubItem (1), ...   child Text (TMP) = lesson name,
                  TickObject = completed, MeObject = current lesson
  Word of the Day MyLearningContainer(Clone)/WordOfTheDay/BG/OkButton
  Multi-part      ResumeQuizPopUp(Clone)/BOX/Mask/Selection/VideoIcons(Clone)   close: BOX/Cross
  Video           //ParentCanvas/Video Screen(Clone)   end popup: Last/Parent/NextButton
                  languages: screens/video_languages.py (every language, then seek to the end)
  Trophy quiz     TrophyMCQPopup(Clone)/BOX/Start -> quiz -> TrophyResultUIC(Clone)/AssementReview/NextBtn
  Quiz            //MCQCanvasNew  (screens/quiz_flow.py)
  Next lesson     //ParentCanvas/AutoMovePrefab(Clone)/NextButton   (CancelButton = back to the map)
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import asdict, dataclass, field

from config import settings
from screens.content_screens import VideoPlayer
from screens.video_languages import VideoLanguages
from screens.quiz_flow import QuizFlow, QuestionResult, click_button, find_all, first, number_in, press, text_of
from utils import blank_screen, popup_tracker

MAP = "//ParentCanvas/MyLearningContainer(Clone)"
UNITS = MAP + "/ScrollView/ViewPort/Content/*"
VIDEO = "//ParentCanvas/Video Screen(Clone)"
VIDEO_NEXT = VIDEO + "/Last/Parent/NextButton"
AUTOMOVE = "//ParentCanvas/AutoMovePrefab(Clone)"
AUTOMOVE_WAIT = int(os.getenv("AUTOMOVE_WAIT", "20"))   # the screen slides for 5 s, then moves on itself
RESUME = "//ResumeQuizPopUp(Clone)"
RESUME_TILES = (RESUME + "/BOX/Mask/Selection/VideoIcons(Clone)/LayOutGoup/*/Border/Thumbnail Image",
                RESUME + "/BOX/Mask/Selection/VideoIcons(Clone)")
RESUME_CLOSE = (RESUME + "/BOX/Cross", RESUME + "/BOX/Cross x button")
TROPHY_START = ("//TrophyMCQPopup(Clone)/BOX/Start/Text (TMP)", "//TrophyMCQPopup(Clone)/BOX/Start")
TROPHY_START_BUTTON = "//TrophyMCQPopup(Clone)/BOX/Start"
TROPHY_GO_BACK = "//TrophyMCQPopup(Clone)/BOX/GoBack"
TROPHY_LOAD_WAIT = 40          # seconds Start may stay greyed out while the trophy quiz loads
TROPHY_RESULT = "//TrophyResultUIC(Clone)"
TROPHY_REVIEW = TROPHY_RESULT + "/AssementReview"          # "Question Review" page (spelling is the app's)
MAP_STARS = MAP + "/Header/PointsBG/PointsText"
OTHER_POPUPS = {  # label -> button that dismisses it
    "Word of the Day": (MAP + "/WordOfTheDay/BG/OkButton", MAP + "/WordOfTheDay/BG/Close"),
    "Rate the app": ("//RatingPopup(Clone)/EnjoymentPopup/Border/Prompt/LaterButton",
                     "//RatingPopup(Clone)/PlayStoreRedirectPopUp/Border/Prompt/Later"),
    "Network retry": ("//RetryPopupCanvas/RetryPopup/PopupPanel/RetryButton",),
}

REPORT_MD = "funlearn_report.md"
REPORT_JSON = "funlearn_report.json"


@dataclass
class LessonResult:
    name: str
    unit: str = ""
    videos: int = 0
    parts: int = 0
    trophy: bool = False
    ended: str = ""            # "next lesson offered" | "back on the map" | "stuck: ..."
    seconds: int = 0
    questions: list = field(default_factory=list)
    languages: list = field(default_factory=list)   # [{video, results:[{language, saved, plays, detail}]}]
    notes: list = field(default_factory=list)
    trophies: list = field(default_factory=list)    # [{title, correct, marks, earned, stars, review_shown}]
    star_limit_notice: str = ""                     # "no more stars after ten tries" message, if shown
    tick: bool | None = None                        # tick on the lesson tile after the run

    @property
    def ok(self) -> bool:
        return not self.ended.startswith("stuck") and (self.videos > 0 or bool(self.questions))


class FunLearnFlow:
    # Fun Learn and Word Fun (user rules 2026-12-03/04): navigation buttons fire their own onClick
    # (no screen taps), and Next on the next-lesson screen is never tapped - it moves on by itself
    # after 5 s, and a tap during that makes the app open the following trophy twice.
    # Stories keeps the original behaviour (StoriesFlow overrides these).
    PRESS_BY_ONCLICK = True      # True: navigation buttons fire their own onClick instead of a screen tap
    TAP_AUTOMOVE_NEXT = False    # False: never tap Next on the next-lesson screen, wait for it to move on
    # Stories / Word Fun reuse this flow (screens/topics_flow.py) and override these.
    AREA = "Fun Learn"
    REPORT_MD = REPORT_MD
    REPORT_JSON = REPORT_JSON
    LANGUAGE_MODE_DEFAULT = "all"
    max_units = 3              # map units whose lessons are read (raised for the full pass)

    def __init__(self, alt):
        self.alt = alt
        self.quiz = QuizFlow(alt)
        self.lessons: list[LessonResult] = []
        self.popups: list[str] = []
        self.in_trophy = False
        self._pressed: dict = {}
        self.stars_start: int | None = None     # star total on the lesson list before / after
        self.stars_end: int | None = None

    # -- stars on the lesson list / trophy result ----------------------------------
    STARS_PATHS = (MAP_STARS,)

    def list_stars(self):
        counter = first(self.alt, *self.STARS_PATHS)
        return number_in(text_of(self.alt, counter)) if counter is not None else None

    def _press_once(self, obj, gap: float = 6.0) -> bool:
        """Press a button that moves the app on (Next, Start ...) - but not the same one
        again while the app is still acting on the first press."""
        last = self._pressed.get(obj.id, 0.0)
        if time.time() - last < gap:
            return False
        self._pressed[obj.id] = time.time()
        self._click(obj)
        return True

    def _click(self, obj) -> None:
        """Navigation press by the button's own onClick (see quiz_flow.click_button)."""
        if self.PRESS_BY_ONCLICK:
            how = click_button(obj)
        else:                                   # original behaviour: press() taps the object
            press(obj)
            how = "tap"
        self.last_press = f"{obj.name} ({how}) at {time.strftime('%H:%M:%S')}"
        print(f"[{self.AREA.lower()}] pressed {self.last_press}")

    def _start_enabled(self) -> bool:
        """Is the trophy popup's Start button clickable (it greys out once pressed)?"""
        button = first(self.alt, TROPHY_START_BUTTON)
        if button is None:
            return False
        try:
            value = button.get_component_property("UnityEngine.UI.Button", "interactable", "UnityEngine.UI")
            return str(value).lower() == "true"
        except Exception:
            return True

    def _read_trophy_result(self) -> dict:
        def text(child):
            obj = first(self.alt, f"{TROPHY_RESULT}/{child}")
            return text_of(self.alt, obj) if obj is not None else ""
        return {"title": text("Assessment Completed"), "correct": text("TotalCorrect"),
                "marks": text("MarksObtained"), "earned": text("TotalEarnedtext"),
                "stars": number_in(text("Header/PointsBtn/PointsText")), "review_shown": False}

    # -- map -----------------------------------------------------------------------
    def open(self, timeout: int = 60) -> None:
        button = first(self.alt, "//ParentCanvas/HomeCorner(Clone)/MyLearningIcon")
        if button is not None:
            self._click(button)
        else:
            from screens.base_screen import BaseScreen
            BaseScreen(self.alt).tap_text("Fun Learn")
        end = time.time() + timeout
        while time.time() < end:
            popup_tracker.handle_popups(self.alt, where="Fun Learn")
            self._dismiss_other_popups()
            if self.unit_objects():
                time.sleep(2)  # units fill in as their data arrives
                self._dismiss_other_popups()
                return
            time.sleep(1.5)
        raise AssertionError("Fun Learn map did not load (no Unit_*Point objects under MyLearningContainer)")

    def unit_objects(self) -> list:
        return [u for u in find_all(self.alt, UNITS) if u.name.startswith("Unit_")]

    def map_lessons(self, max_units: int = 3) -> list[dict]:
        """Lessons in map order for the first units: [{unit, name, done, obj}]."""
        out = []
        for unit in self.unit_objects()[:max_units]:
            title = text_of(self.alt, unit, "Title")
            for item in find_all(self.alt, f"//*[@id={unit.id}]/PlayAbleArea/*"):
                if not item.name.startswith("SubItem"):
                    continue
                name = text_of(self.alt, item, "Text (TMP)")
                if not name:
                    continue
                done = bool(find_all(self.alt, f"//*[@id={item.id}]/TickObject")
                            or find_all(self.alt, f"//*[@id={item.id}]/TickMark"))
                out.append({"unit": title, "name": name, "done": done, "obj": item})
        return out

    def _open_lesson(self, item) -> None:
        width, height = self.alt.get_application_screensize()
        try:
            on_screen = 0 <= item.x <= width and 0 <= item.y <= height
        except Exception:
            on_screen = False
        if on_screen:
            self._click(item)
        else:  # further down the scroll view: a tap would miss it
            item.call_component_method("UnityEngine.UI.Button", "onClick.Invoke", "UnityEngine.UI", parameters=[])

    # -- popups --------------------------------------------------------------------
    def _dismiss_other_popups(self) -> bool:
        for label, paths in OTHER_POPUPS.items():
            button = first(self.alt, *paths)
            if button is not None:
                print(f"[{self.AREA.lower()}] popup: {label} -> dismissed")
                self.popups.append(label)
                self._click(button)
                time.sleep(1.5)
                return True
        return False

    # -- one lesson ----------------------------------------------------------------
    def _language_check_wanted(self, lesson: LessonResult) -> bool:
        """VIDEO_LANGUAGES = all (every video) | first (first video of each lesson) | off.
        Default: all on Fun Learn, first on Stories / Word Fun."""
        mode = os.getenv("VIDEO_LANGUAGES", self.LANGUAGE_MODE_DEFAULT).strip().lower()
        if mode == "off":
            return False
        return mode != "first" or not lesson.languages

    def _play_until_lesson_ends(self, lesson: LessonResult, timeout: int) -> None:
        """Drive whatever the lesson shows (parts, video, trophy popup, questions)
        until the app offers the next lesson or returns to the map."""
        started = time.time()
        last_progress, progress_at = None, time.time()
        video_id, seeks, last_seek = None, 0, 0.0
        part_index, idle_on_map, same_question, last_signature, ticks = 0, 0, 0, None, 0
        self.in_trophy = False
        trophy_seen = None      # the trophy quiz whose result page is on screen
        trophy_started_at = 0.0
        greyed_since = 0.0      # when the start popup was first seen greyed out with no quiz open
        after_trophy = False    # a trophy result was closed: what opens next is the next lesson
        while True:
            lesson.seconds = int(time.time() - started)
            progress = (lesson.videos, len(lesson.questions), part_index, len(lesson.languages))
            if progress != last_progress:
                last_progress, progress_at = progress, time.time()
            if time.time() - progress_at > timeout:      # long lessons are fine; standing still is not
                lesson.ended = f"stuck: nothing new happened for {timeout}s"
                blank_screen.report(f"funlearn_{lesson.name}", self.alt, lesson.ended)
                return
            ticks += 1
            if ticks % 4 == 0:
                popup_tracker.handle_popups(self.alt, where=f"{self.AREA} / {lesson.name}")
            if self._dismiss_other_popups():
                continue

            # trophy quiz finished
            if find_all(self.alt, TROPHY_RESULT):
                if trophy_seen is None:
                    time.sleep(1.5)                     # let the result texts fill in
                    trophy_seen = self._read_trophy_result()
                    lesson.trophies.append(trophy_seen)
                    print(f"[{self.AREA.lower()}] trophy result: {trophy_seen}")
                nxt = first(self.alt, TROPHY_REVIEW + "/NextBtn")
                if nxt is None:
                    review = first(self.alt, TROPHY_RESULT + "/ReviewBtn")
                    if review is not None:
                        self._press_once(review)
                        time.sleep(2)
                    nxt = first(self.alt, TROPHY_REVIEW + "/NextBtn")
                if find_all(self.alt, TROPHY_REVIEW):
                    trophy_seen["review_shown"] = True
                if nxt is not None and self._press_once(nxt):
                    self.in_trophy = False
                    trophy_seen = None
                    after_trophy = True
                time.sleep(2)
                continue

            # trophy quiz about to start
            # The start popup stays in the hierarchy behind the quiz it opens, so Start is
            # pressed only while no question is showing (and not twice within a few seconds).
            start = first(self.alt, *TROPHY_START)
            quiz_open = bool(find_all(self.alt, "//MCQCanvasNew/MCQHud(Clone)")
                             or find_all(self.alt, "//MCQCanvasNew/Mini_MCQHud(Clone)"))
            greyed = start is not None and not quiz_open and not self._start_enabled()
            if not greyed:
                greyed_since = 0.0
            elif not greyed_since:
                greyed_since = time.time()
            if greyed and time.time() - greyed_since > TROPHY_LOAD_WAIT:
                # Start was pressed, went grey, and the trophy quiz never opened. The only
                # way on is Go back (user rule), and the lesson is reported as not started.
                lesson.ended = (f"stuck: trophy did not open - Start stayed disabled for {TROPHY_LOAD_WAIT}s"
                                f" (last press before it: {getattr(self, 'last_press', 'none')})")
                blank_screen.report(f"trophy_{lesson.name}", self.alt, lesson.ended)
                go_back = first(self.alt, TROPHY_GO_BACK)
                if go_back is not None:
                    print(f"[{self.AREA.lower()}] trophy did not open -> Go back")
                    self._click(go_back)
                    time.sleep(3)
                return
            if start is not None and not quiz_open and time.time() - trophy_started_at > 8 \
                    and self._start_enabled():
                lesson.trophy = True
                self.in_trophy = True
                trophy_started_at = time.time()
                self._click(start)
                time.sleep(2)
                continue

            # lesson with several parts: play each tile once, then close
            if find_all(self.alt, RESUME):
                if after_trophy and part_index == 0 and (lesson.videos or lesson.questions):
                    # after a trophy the app goes straight on to the next lesson (no offer screen)
                    lesson.ended = "next lesson opened"
                    return
                tiles = find_all(self.alt, RESUME_TILES[0]) or find_all(self.alt, RESUME_TILES[1])
                if part_index < len(tiles):
                    print(f"[{self.AREA.lower()}] part {part_index + 1}/{len(tiles)}")
                    self._click(tiles[part_index])
                    part_index += 1
                    lesson.parts = len(tiles)
                    video_id = None
                else:
                    close = first(self.alt, *RESUME_CLOSE)
                    if close is not None:
                        self._click(close)
                    if part_index:
                        lesson.ended = "back on the map"
                        time.sleep(2)
                        return
                time.sleep(2)
                continue

            # the app offers the next lesson -> this one is complete
            if find_all(self.alt, AUTOMOVE):
                lesson.ended = "next lesson offered"
                return

            # a question
            question = self.quiz.current_question()
            if question is not None:
                idle_on_map = 0
                signature = self.quiz._signature(question)
                same_question = same_question + 1 if signature == last_signature else 0
                last_signature = signature
                if same_question >= 3:
                    lesson.ended = f"stuck: question did not change ({question.label})"
                    blank_screen.report(f"funlearn_{lesson.name}", self.alt, lesson.ended)
                    return
                if not lesson.star_limit_notice:
                    lesson.star_limit_notice = self.quiz.star_limit_notice()
                    if lesson.star_limit_notice:
                        print(f"[{self.AREA.lower()}] star limit message: {lesson.star_limit_notice}")
                # An item whose own title says "Trophy" (e.g. "Trophy - Bronze") is a trophy
                # quiz from its first question (user note, 2026-12-02); inside a lesson the
                # trophy is known from its "Win a Trophy !" popup.
                titled_trophy = "trophy" in lesson.name.lower() and lesson.videos == 0
                result = self.quiz.answer(question, len(lesson.questions) + 1)
                result.trophy = self.in_trophy or titled_trophy
                lesson.questions.append(result)
                if not result.known:
                    lesson.ended = f"stuck: unknown question type {question.obj.name}"
                    blank_screen.report(f"funlearn_{lesson.name}", self.alt, lesson.ended)
                    return
                continue

            # a video
            screens = find_all(self.alt, VIDEO)
            if screens:
                idle_on_map = 0
                if screens[0].id != video_id:
                    if after_trophy and part_index == 0 and lesson.questions:
                        lesson.ended = "next lesson opened"
                        return
                    video_id, seeks, last_seek = screens[0].id, 0, 0.0
                    self.in_trophy = False
                    lesson.videos += 1
                    print(f"[{self.AREA.lower()}] video {lesson.videos} of lesson {lesson.name!r}")
                    time.sleep(5)  # let it buffer and start
                    if self._language_check_wanted(lesson):
                        # before seeking: switch through every language and confirm playback
                        lesson.languages.append({"video": lesson.videos,
                                                 "results": VideoLanguages(self.alt).check_all()})
                        continue
                nxt = first(self.alt, VIDEO_NEXT)
                if nxt is not None:
                    self._press_once(nxt)           # end popup: Next -> quiz / next content
                    time.sleep(3)
                elif seeks < 3 and time.time() - last_seek > 20:
                    try:                            # do not watch it all: drag the timeline to the end
                        VideoPlayer(self.alt).seek_to_end()
                    except Exception as exc:
                        lesson.notes.append(f"seek failed: {type(exc).__name__}")
                    seeks, last_seek = seeks + 1, time.time()
                else:
                    time.sleep(2)
                continue

            # nothing on top of the map
            if self.unit_objects():
                idle_on_map += 1
                played = lesson.videos or lesson.questions
                if (played and idle_on_map >= 3) or idle_on_map >= 20:
                    lesson.ended = "back on the map" if played else "stuck: lesson did not open"
                    return
            time.sleep(2)

    # -- the whole flow ------------------------------------------------------------
    def play(self, max_lessons: int = 3, lesson_timeout: int = 600, start_lesson: str = "") -> list[LessonResult]:
        """Play lessons one after another, following the app's own 'next lesson' offer."""
        self.open()
        self.stars_start = self.list_stars()
        catalogue = self.map_lessons(self.max_units)
        assert catalogue, f"{self.AREA} shows no lessons"
        print(f"[{self.AREA.lower()}] lessons listed: " + ", ".join(f"{c['name']}{' (done)' if c['done'] else ''}"
                                                            for c in catalogue))
        index = next((i for i, c in enumerate(catalogue) if c["name"] == start_lesson), 0)
        self._open_lesson(catalogue[index]["obj"])

        while len(self.lessons) < max_lessons:
            known = catalogue[index] if index < len(catalogue) else None
            lesson = LessonResult(name=known["name"] if known else f"lesson {index + 1}",
                                  unit=known["unit"] if known else "")
            self.lessons.append(lesson)
            print(f"\n[{self.AREA.lower()}] === lesson {len(self.lessons)}/{max_lessons}: {lesson.name} ({lesson.unit}) ===")
            self._play_until_lesson_ends(lesson, lesson_timeout)
            print(f"[{self.AREA.lower()}] {lesson.name}: {lesson.videos} video(s), {len(lesson.questions)} question(s), "
                  f"{lesson.ended}")
            self.write_report()
            if lesson.ended.startswith("stuck") or len(self.lessons) >= max_lessons:
                break

            index += 1
            if lesson.ended == "next lesson opened":       # the app already moved on by itself
                pass
            elif lesson.ended == "next lesson offered" and self.TAP_AUTOMOVE_NEXT:
                # Original behaviour, kept for Stories (TAP_AUTOMOVE_NEXT = True there).
                # continue with the app's Next button.
                nxt = first(self.alt, AUTOMOVE + "/NextButton")
                assert nxt is not None, "AutoMove screen has no NextButton"
                self._press_once(nxt)
                end = time.time() + 20              # wait for the offer screen to go away
                while time.time() < end and find_all(self.alt, AUTOMOVE):
                    time.sleep(1)
            elif lesson.ended == "next lesson offered":
                # Next is NOT tapped: the offer screen moves on by itself after its 5 s slide
                # (AutoMoveUIC.SlideChildOut -> OnNextClicked). A tap during the slide makes the
                # app move on twice; when the next item is a trophy that registers a second
                # trophy popup ("Cannot Accept a registered handler TROPHY_MCQ_START_HANDLER"),
                # which then reappears greyed out on the lesson after it (user rule 2026-12-03).
                end = time.time() + AUTOMOVE_WAIT
                while time.time() < end and find_all(self.alt, AUTOMOVE):
                    time.sleep(1)
                if find_all(self.alt, AUTOMOVE):
                    lesson.notes.append(f"next-lesson screen did not move on by itself in {AUTOMOVE_WAIT}s")
                    print(f"[{self.AREA.lower()}] next-lesson screen still showing after {AUTOMOVE_WAIT}s (Next not tapped)")
                else:
                    print(f"[{self.AREA.lower()}] next-lesson screen moved on by itself (Next not tapped)")
            else:                                          # back on the map: open the next lesson ourselves
                catalogue = self.map_lessons(self.max_units) or catalogue
                if index >= len(catalogue):
                    break
                self._open_lesson(catalogue[index]["obj"])

        self._back_to_map()
        self._read_list_after()
        self.write_report()
        return self.lessons

    def _read_list_after(self, timeout: int = 30) -> None:
        """Back on the lesson list: read the star total and the tick of every played lesson."""
        end = time.time() + timeout
        while time.time() < end and not self.unit_objects():
            self._dismiss_other_popups()
            time.sleep(1.5)
        if not self.unit_objects():
            return
        time.sleep(3)                                   # the list reloads its statuses
        self.stars_end = self.list_stars()
        done = {}
        for entry in self.map_lessons(max_units=50):
            done.setdefault(entry["name"], entry["done"])
        for lesson in self.lessons:
            lesson.tick = done.get(lesson.name)

    def _back_to_map(self) -> None:
        cancel = first(self.alt, AUTOMOVE + "/CancelButton")
        if cancel is not None:
            self._click(cancel)
            time.sleep(3)

    # -- report --------------------------------------------------------------------
    def type_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for lesson in self.lessons:
            for q in lesson.questions:
                counts[q.type] = counts.get(q.type, 0) + 1
        return counts

    def write_report(self) -> str:
        lines = [f"# {self.AREA}: lessons, videos, quizzes", ""]
        lines.append(f"Lessons played: {len(self.lessons)}  |  videos: {sum(l.videos for l in self.lessons)}"
                     f"  |  questions: {sum(len(l.questions) for l in self.lessons)}")
        counts = self.type_counts()
        if counts:
            lines.append("Question types seen: " + ", ".join(f"{k} x{v}" for k, v in sorted(counts.items())))
        if self.popups:
            lines.append("Other popups dismissed: " + ", ".join(sorted(set(self.popups))))
        gained = sum(q.stars_gained or 0 for l in self.lessons for q in l.questions)
        lines.append(f"Stars on the lesson list: {self.stars_start} -> {self.stars_end}"
                     f"  |  stars counted up during quizzes: {gained}")
        for number, lesson in enumerate(self.lessons, 1):
            lines += ["", f"## {number}. {lesson.name}  ({lesson.unit or 'unit ?'})",
                      f"- videos: {lesson.videos}" + (f", parts: {lesson.parts}" if lesson.parts else "")
                      + (", trophy quiz" if lesson.trophy else "")
                      + f", questions: {len(lesson.questions)}, time: {lesson.seconds}s",
                      f"- ended: {lesson.ended}"]
            lines.append("- tick on the lesson tile afterwards: "
                         + {True: "yes", False: "NO", None: "not read"}[lesson.tick])
            if lesson.star_limit_notice:
                lines.append(f"- star limit message: {lesson.star_limit_notice}")
            for trophy in lesson.trophies:
                lines.append(f"- trophy result: {trophy['title']} | {trophy['correct']} | {trophy['marks']} | "
                             f"{trophy['earned']} | review page: {'shown' if trophy['review_shown'] else 'NOT shown'}")
            lines += [f"- note: {note}" for note in lesson.notes]
            for check in lesson.languages:
                lines.append(f"- video {check['video']} languages:")
                for r in check["results"]:
                    verdict = "plays" if r["plays"] else ("NOT PLAYING" if r["saved"] else "NOT CHECKED")
                    lines.append(f"  - {r['language']}: {verdict} ({r['detail']})")
            for q in lesson.questions:
                extra = f" ({'; '.join(q.notes)})" if q.notes else ""
                api = f" [{q.api_type}]" if q.api_type else ""
                stars = "" if q.stars_gained is None else f" | stars +{q.stars_gained}"
                stars += " (animation)" if q.star_animation else ""
                kind = " [trophy]" if q.trophy else ""
                lines.append(f"  - Q{q.number} {q.type}{api}{kind}: {q.action} -> {q.outcome}{stars}{extra}")
        text = "\n".join(lines) + "\n"
        settings.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        (settings.REPORTS_DIR / self.REPORT_MD).write_text(text, encoding="utf-8")
        (settings.REPORTS_DIR / self.REPORT_JSON).write_text(
            json.dumps([asdict(lesson) for lesson in self.lessons], indent=2), encoding="utf-8")
        return text
