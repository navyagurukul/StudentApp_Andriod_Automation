"""Quiz questions on //MCQCanvasNew: detect the question type and answer it.

Object names come from the Unity project (Resources/BaseThemes/EGBase/MCQQuestions,
MCQState.cs) and from the earlier Stories / Word Fun flows:

  type (question_type)                  prefab under //MCQCanvasNew     how we handle it
  Single Correct Answer                 TextBasedMCQ_UIC(Clone)         pick option, OK, Retry once, Next
  Audio Question with Text Choice       AudioText_UIC(Clone)            same
  Image Question with Text Choice       ImageQuestionUIC(Clone)         same
  MCQ with Image Answer                 ImageAnswer_UIC(Clone)          same
  Jumble ups                            JumbleUp_UIC(Clone)             tap the words, OK, Retry once, Next
  Speech                                SpeechQuestion_UIC(Clone)       Skip (needs a real voice)
  Guided Speech                         SpeechAssist_UIC(Clone)         Skip (needs a real voice)

Some programs get the "Mini_" version of every prefab (Mini_TextBasedMCQ_UIC, ...):
same flow, but the submit button is CheckButton instead of OKBtn / OkButton.

Any other *UIC prefab on the quiz canvas is reported as an UNKNOWN question type.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from alttester import By

CANVAS = "//MCQCanvasNew"

# prefab (without Mini_ / (Clone)) -> (label for the report, options container or None)
QUESTION_PREFABS = {
    "TextBasedMCQ_UIC": ("Text MCQ", "OptionParents"),
    "AudioText_UIC": ("Audio question, text choice", "OptionParent"),
    "ImageQuestionUIC": ("Image question, text choice", "OptionsParents"),
    "ImageAnswer_UIC": ("MCQ with image answers", "OptionParent"),
    "JumbleUp_UIC": ("Jumble up", None),
    "SpeechQuestion_UIC": ("Speech", None),
    "SpeechAssist_UIC": ("Guided speech", None),
}
SPEECH = {"SpeechQuestion_UIC", "SpeechAssist_UIC"}
NOT_QUESTIONS = {"HintUIC", "MCQHud"}          # also live on the quiz canvas
OK_BUTTONS = ("OKBtn", "OkButton", "CheckButton")
HINT_RETRY = (CANVAS + "/HintUIC(Clone)/RetryButton", CANVAS + "/Mini_HintUIC(Clone)/RetryButton")
MAX_ATTEMPTS = 2                               # the app allows two tries per question

# Stars (MCQHudUIC): the counter on the quiz header, and the stars that fly to it for
# ~1.6 s after a correct answer. Trophy quizzes and lessons past ten attempts show neither.
HUD_STARS = (CANVAS + "/MCQHud(Clone)/Headers/PointsBG/PointsText",
             CANVAS + "/Mini_MCQHud(Clone)/Headers/PointsBG/PointsText",
             CANVAS + "//Headers/PointsBG/PointsText")
STAR_ANIMATION = CANVAS + "//Stars(Clone)"
# Shown when a lesson's quiz has already been attempted ten times (GameFlowController /
# MCQState): a toast at the start, then a line before every question.
STAR_LIMIT_TEXTS = ("All stars have been collected", "en tries", "en attempts")


def number_in(text: str):
    digits = "".join(c for c in (text or "") if c.isdigit())
    return int(digits) if digits else None


def find_all(alt, path: str) -> list:
    """Active objects at this path ([] when there are none)."""
    try:
        return list(alt.find_objects(By.PATH, path))
    except Exception:
        return []


def first(alt, *paths: str):
    for path in paths:
        found = find_all(alt, path)
        if found:
            return found[0]
    return None


def press(obj) -> None:
    """Tap; if the tap cannot be sent, fire the Button's onClick directly."""
    try:
        obj.tap()
    except Exception:
        obj.call_component_method("UnityEngine.UI.Button", "onClick.Invoke", "UnityEngine.UI", parameters=[])


def click_button(obj, max_levels: int = 5) -> str:
    """Press a navigation button by firing ITS OWN Button.onClick, not by tapping the
    screen where it sits. A screen tap goes to whatever is on top at that spot: a button
    still sliding in, or one next to a lesson tile, sent taps to the neighbouring trophy
    tile and reopened a trophy that was already won (Word Fun, 2026-12-03).
    A label or image inside a button is pressed through the nearest Button above it. Only if the
    object has no Button at all does it fall back to a tap. Returns how it was pressed."""
    # Walk up to the nearest Button: e.g. a Fun Learn / Word Fun part tile's Button is on
    # the tile root VideoIcons(Clone), four levels above its "Thumbnail Image"
    # (ResumeQuizHandler.SetupHolderButton in the app).
    target, level = obj, 0
    while target is not None and level <= max_levels:
        try:
            target.call_component_method("UnityEngine.UI.Button", "onClick.Invoke", "UnityEngine.UI",
                                         parameters=[])
            return "onClick" if level == 0 else f"onClick on {target.name} ({level} up)"
        except Exception:
            pass
        try:
            target = target.get_parent()
        except Exception:
            target = None
        level += 1
    obj.tap()
    return "tap (no Button component)"


def text_of(alt, obj, child: str = "") -> str:
    try:
        target = alt.find_object(By.PATH, f"//*[@id={obj.id}]/{child}") if child else obj
        return " ".join((target.get_text() or "").split())
    except Exception:
        return ""


@dataclass
class Question:
    obj: object
    prefab: str          # e.g. TextBasedMCQ_UIC
    mini: bool
    known: bool = True

    @property
    def root(self) -> str:
        return f"{CANVAS}/{self.obj.name}"

    @property
    def label(self) -> str:
        if not self.known:
            return f"UNKNOWN ({self.obj.name})"
        return QUESTION_PREFABS[self.prefab][0] + (" (mini)" if self.mini else "")


@dataclass
class QuestionResult:
    number: int
    type: str
    prefab: str
    api_type: str = ""
    action: str = ""
    outcome: str = ""
    known: bool = True
    notes: list = field(default_factory=list)
    trophy: bool = False            # asked inside a trophy quiz
    stars_before: int | None = None  # quiz header star counter before / after this question
    stars_after: int | None = None
    star_animation: bool = False    # stars flew to the counter after the answer

    @property
    def stars_gained(self):
        if self.stars_before is None or self.stars_after is None:
            return None
        return self.stars_after - self.stars_before


class ApiPeek:
    """Best-effort read of APIManager.questionRoot (question type, correct answer).
    Everything works without it; it only makes the report and second attempts better."""

    def __init__(self, alt):
        self.alt = alt
        self.obj = None
        self.failures = 0

    def get(self, prop: str):
        if self.failures >= 2:
            return None
        try:
            if self.obj is None:
                # the object is named "[apimanager]"; brackets are not valid in a By.NAME query
                for path in ("//*[contains(@name,apimanager)]", "//*[contains(@name,API Manager)]"):
                    found = find_all(self.alt, path)
                    if found:
                        self.obj = found[0]
                        break
            if self.obj is None:
                self.failures = 2
                return None
            value = self.obj.get_component_property("APIManager", f"questionRoot.data.{prop}", "Assembly-CSharp")
            return value if isinstance(value, str) else None
        except Exception:
            self.failures += 1
            return None


class QuizFlow:
    def __init__(self, alt):
        self.alt = alt
        self.api = ApiPeek(alt)
        self._animation_seen = False

    # -- stars ---------------------------------------------------------------------
    def hud_stars(self):
        """Star total on the quiz header (None when the header is not on screen)."""
        counter = first(self.alt, *HUD_STARS)
        return number_in(text_of(self.alt, counter)) if counter is not None else None

    def _watch_star_animation(self) -> bool:
        if not self._animation_seen and find_all(self.alt, STAR_ANIMATION):
            self._animation_seen = True
        return self._animation_seen

    def star_limit_notice(self) -> str:
        """The 'no more stars after ten tries' message, if it is on screen."""
        for phrase in STAR_LIMIT_TEXTS:
            for obj in find_all(self.alt, f"//*[contains(@text,{phrase})]"):
                text = text_of(self.alt, obj)
                if text:
                    return text
        return ""

    def _settle_stars(self, result: "QuestionResult") -> None:
        """Read the counter once the answer is final (it moves while the stars fly)."""
        end = time.time() + (2.5 if self._animation_seen else 0.8)
        value = self.hud_stars()
        while time.time() < end:
            self._watch_star_animation()
            now = self.hud_stars()
            if now is not None:
                value = now
            if value is not None and result.stars_before is not None and value != result.stars_before:
                break
            time.sleep(0.3)
        if value is not None:
            result.stars_after = value
        result.star_animation = self._animation_seen

    # -- detection -----------------------------------------------------------------
    def current_question(self) -> Question | None:
        unknown = None
        for obj in find_all(self.alt, CANVAS + "/*"):
            base = obj.name[:-len("(Clone)")] if obj.name.endswith("(Clone)") else obj.name
            mini = base.startswith("Mini_")
            key = base[5:] if mini else base
            if key in QUESTION_PREFABS:
                return Question(obj, key, mini)
            if key not in NOT_QUESTIONS and key.endswith("UIC"):
                unknown = Question(obj, key, mini, known=False)
        return unknown

    def hint_retry(self):
        return first(self.alt, *HINT_RETRY)

    def _options(self, q: Question) -> list:
        container = QUESTION_PREFABS[q.prefab][1]
        options = find_all(self.alt, f"{q.root}/{container}/*")
        if not options:  # Mini_ImageAnswer: ImageBorder/OptionParent/OptionHolder(Clone)/<option id>
            nested = find_all(self.alt, f"{q.root}/ImageBorder/{container}/*/*")
            options = [o for o in nested if len(o.name) >= 8 and any(c.isdigit() for c in o.name)] or nested
        return options

    def _signature(self, q: Question | None) -> tuple:
        if q is None:
            return ()
        names = tuple(o.name for o in self._options(q)) if q.known and QUESTION_PREFABS[q.prefab][1] else ()
        return (q.obj.id, q.obj.name, names, self.api.get("id"))

    def _ok_button(self, q: Question):
        order = reversed(OK_BUTTONS) if q.mini else OK_BUTTONS
        return first(self.alt, *[f"{q.root}/{name}" for name in order])

    def _next_button(self, q: Question):
        return first(self.alt, f"{q.root}/NextBtn", f"{q.root}/NextButton")

    def _feedback(self, q: Question, before: tuple, timeout: float = 12) -> str:
        """After OK: 'wrong' (hint + Retry), 'next' (Next button shown),
        'advanced' (next question loaded by itself - trophy quizzes), or 'none'."""
        # The stars fly for only ~1.6 s, right after a correct answer: look for them (and
        # for the wrong-answer hint) in a tight loop first, before the slower checks.
        quick = time.time() + 2.0
        while time.time() < quick:
            if self._watch_star_animation():
                break
            if self.hint_retry() is not None:
                return "wrong"
            time.sleep(0.1)
        end = time.time() + timeout
        while time.time() < end:
            self._watch_star_animation()
            if self.hint_retry() is not None:
                return "wrong"
            if self._next_button(q) is not None:
                return "next"
            now = self.current_question()
            if now is None or self._signature(now) != before:
                return "advanced"
            time.sleep(0.5)
        return "none"

    # -- answering -----------------------------------------------------------------
    def answer(self, q: Question, number: int) -> QuestionResult:
        result = QuestionResult(number, q.label, q.obj.name, api_type=self.api.get("question_type") or "",
                                known=q.known)
        self._animation_seen = False
        result.stars_before = result.stars_after = self.hud_stars()
        if not q.known:
            result.action, result.outcome = "none", "unknown type"
            return result
        if q.prefab in SPEECH:
            self._skip(q, result)
        elif q.prefab == "JumbleUp_UIC":
            self._jumble(q, result)
        else:
            self._choice(q, result)
        time.sleep(1.5)
        gained = result.stars_gained
        stars = "" if gained is None else f", stars {result.stars_before} -> {result.stars_after}"
        stars += ", star animation" if result.star_animation else ""
        print(f"[quiz] Q{number} {result.type} [{result.api_type or '?'}] -> {result.action}: {result.outcome}{stars}")
        return result

    def _skip(self, q: Question, result: QuestionResult) -> None:
        # The label child is the reliable tap target; the Skip parent is the fallback.
        skip = first(self.alt, f"{q.root}/Skip/Text (TMP)", f"{q.root}/Skip")
        result.action = "Skip (voice needed)"
        if skip is None:
            result.outcome = "no Skip button"
            return
        press(skip)
        result.outcome = "skipped"

    def _finish(self, q: Question, feedback: str, result: QuestionResult, attempt: int) -> None:
        self._settle_stars(result)
        if feedback == "next":
            press(self._next_button(q))
            if not result.outcome:
                result.outcome = "answered" if attempt == 0 else "wrong twice, answer shown"
        elif feedback == "advanced":
            result.outcome = result.outcome or "answered (auto-advance)"
        else:
            result.outcome = "no response after OK"

    def _choice(self, q: Question, result: QuestionResult) -> None:
        options = self._options(q)
        if not options:
            result.action, result.outcome = "none", "no options found"
            return
        correct = self.api.get("answer")
        result.action = f"{len(options)} options"
        tried: list[str] = []
        for attempt in range(MAX_ATTEMPTS):
            # 1st try: the first option (so wrong-answer hint + Retry get exercised too);
            # 2nd try: the correct option when the app exposes it, else the next one.
            remaining = [o for o in options if o.name not in tried] or options
            pick = remaining[0]
            if attempt > 0 and correct:
                pick = next((o for o in remaining if o.name == correct), pick)
            tried.append(pick.name)
            before = self._signature(q)
            press(pick)
            time.sleep(0.6)
            ok = self._ok_button(q)
            if ok is None:
                result.outcome = "no OK button"
                return
            press(ok)
            feedback = self._feedback(q, before)
            if feedback == "wrong" and attempt < MAX_ATTEMPTS - 1:
                result.notes.append("1st answer wrong -> hint -> Retry")
                press(self.hint_retry())
                time.sleep(1)
                options = self._options(q) or options
                continue
            if feedback == "next" and correct:
                if pick.name == correct:
                    result.outcome = "correct" if attempt == 0 else "correct on 2nd try"
                else:
                    result.outcome = "wrong, answer shown"
            self._finish(q, feedback, result, attempt)
            return

    def _jumble_words(self, q: Question) -> list:
        return (find_all(self.alt, f"{q.root}/AnswerPanel/QuestionParent/JumbleWordBtn(Clone)/AnswerBlock")
                or find_all(self.alt, f"{q.root}/OptionHolders/QuestionParent/Mini_JumbleWordBtn(Clone)/AnswerBlock"))

    def _in_sentence_order(self, words: list) -> list | None:
        """Order the word buttons to spell APIManager's question text (the correct sentence)."""
        target = "".join((self.api.get("question") or "").split())
        if not target:
            return None
        pool = [(w, "".join(text_of(self.alt, w, "Demo").split())) for w in words]
        ordered = []
        while pool:
            match = next((p for p in pool if p[1] and target.startswith(p[1])), None)
            if match is None:
                return None
            ordered.append(match[0])
            target = target[len(match[1]):]
            pool.remove(match)
        return ordered

    def _jumble(self, q: Question, result: QuestionResult) -> None:
        for attempt in range(MAX_ATTEMPTS):
            words = self._jumble_words(q)
            end = time.time() + 8                  # after Retry the words take a moment to come back
            while not words and time.time() < end:
                time.sleep(0.5)
                words = self._jumble_words(q)
            if not words:
                result.action, result.outcome = "none", "no word buttons found"
                return
            ordered = self._in_sentence_order(words)
            result.action = f"{len(words)} words, " + ("sentence order" if ordered else "screen order")
            before = self._signature(q)
            for word in (ordered or (words if attempt == 0 else list(reversed(words)))):
                press(word)
                time.sleep(0.4)
            ok = self._ok_button(q)
            if ok is None:
                result.outcome = "no OK button"
                return
            press(ok)
            feedback = self._feedback(q, before)
            if feedback == "wrong" and attempt < MAX_ATTEMPTS - 1:
                result.notes.append("1st order wrong -> hint -> Retry")
                press(self.hint_retry())
                time.sleep(1)
                continue
            self._finish(q, feedback, result, attempt)
            return
