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
                for name in ("[API Manager]", "[apimanager]"):
                    found = self.alt.find_objects(By.NAME, name)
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
        end = time.time() + timeout
        while time.time() < end:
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
        print(f"[quiz] Q{number} {result.type} [{result.api_type or '?'}] -> {result.action}: {result.outcome}")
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
