"""Tests section (assessments): Pending -> attempt one -> it cannot be attempted again -> Completed.

Object names are from Test_Canva.prefab / TestHandler.cs:

  Home button      //ParentCanvas/HomeCorner(Clone)/CourseParent/Tests
  Tabs             //Test_Canva(Clone)/CompletedPendingTestScreen/Content/Pending | Completed
  Pending list     //Test_Canva(Clone)/PendingTestScreen/PendingParent/ScrollRect/Content/<test id>
                   row children: TestName, Lock          more rows: PendingTestScreen/MoreBtn
  Completed list   //Test_Canva(Clone)/CompletedTestScreen/CompletedParent/ScrollRect/Content/<test id>
                   row children: TestName, Tick
  Parts of a test  //Test_Canva(Clone)/LSR/ContentParent/reading | speaking | Listening  (children tick, lock)
                   the app makes you take them in the order Reading -> Speaking -> Listening
  Questions        //MCQCanvasNew  (screens/quiz_flow.py)
  Review of a part //Test_Canva(Clone)/QuizReview   shown after each part (Question, W/R, selected and
                   correct option); rows in QuestionReviewParent/Scroll View/Viewport/Content,
                   Header/BackBtn goes back to the parts
  Result           //Test_Canva(Clone)/TestResultScreen   (TextArea/TotalMarks/MarksTxt, TextArea/Grade/Grade)
                   its Review button opens
  Final review     //Test_Canva(Clone)/ReviewPage   every question with a Revise button; Revise opens
                   the matching Fun Learn path (//ParentCanvas/MyLearningContainer(Clone))
  Dialogs          //Test_Canva(Clone)/DialoguesContainer/NoPendingDialog | NoCompleted | TestCompletedByTeacher
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field

from config import settings
from screens.home_screen import HOME_ROOT
from screens.quiz_flow import QuizFlow, find_all, first, press, text_of
from utils import blank_screen, popup_tracker

CANVAS = "//Test_Canva(Clone)"
TABS = CANVAS + "/CompletedPendingTestScreen"
TAB_PENDING = TABS + "/Content/Pending"
TAB_COMPLETED = TABS + "/Content/Completed"
PENDING_SCREEN = CANVAS + "/PendingTestScreen"
PENDING_ROWS = PENDING_SCREEN + "/PendingParent/ScrollRect/Content/*"
COMPLETED_SCREEN = CANVAS + "/CompletedTestScreen"
COMPLETED_ROWS = COMPLETED_SCREEN + "/CompletedParent/ScrollRect/Content/*"
LSR = CANVAS + "/LSR"
LSR_PARTS = ("reading", "Reading", "speaking", "Speaking", "Listening", "listening")   # app order
RESULT = CANVAS + "/TestResultScreen"
PART_REVIEW = CANVAS + "/QuizReview"
PART_REVIEW_ROWS = PART_REVIEW + "/QuestionReviewParent/Scroll View/Viewport/Content/*"
FINAL_REVIEW = CANVAS + "/ReviewPage"
FUNLEARN_MAP = "//ParentCanvas/MyLearningContainer(Clone)"
DIALOGS = CANVAS + "/DialoguesContainer"
NO_PENDING = DIALOGS + "/NoPendingDialog"
NO_COMPLETED = DIALOGS + "/NoCompleted"
ALREADY_DONE = DIALOGS + "/TestCompletedByTeacher"

REPORT_MD = "tests_section_report.md"
REPORT_JSON = "tests_section_report.json"


@dataclass
class TestsResult:
    pending_before: list = field(default_factory=list)      # [{id, name, locked}]
    completed_before: list = field(default_factory=list)    # [{id, name, tick}]
    attempted: dict = field(default_factory=dict)           # the row that was attempted
    parts: list = field(default_factory=list)               # parts of the test taken, in order
    questions: list = field(default_factory=list)
    ended: str = ""                                         # "result shown" | "stuck: ..." | "no pending tests"
    marks: str = ""
    grade: str = ""
    part_reviews: list = field(default_factory=list)        # [{part, rows}] review page after each part
    final_review: bool | None = None                        # Review on the result opened the review page
    final_review_rows: int = 0
    revise: str = ""                                        # where a Revise button on that page led
    still_pending: bool | None = None                       # attempted test still listed as attemptable
    reattempt: str = ""                                     # what happened when it was tapped again
    in_completed: bool | None = None
    completed_tick: bool | None = None
    notes: list = field(default_factory=list)


class TestsFlow:
    __test__ = False        # not a pytest class

    def __init__(self, alt):
        self.alt = alt
        self.quiz = QuizFlow(alt)
        self.result = TestsResult()

    # -- helpers -------------------------------------------------------------------
    def _on(self, path: str) -> bool:
        return bool(find_all(self.alt, path))

    def _wait(self, *paths: str, timeout: int = 30) -> str:
        """First of these paths to become active ('' on timeout)."""
        end = time.time() + timeout
        while time.time() < end:
            for path in paths:
                if self._on(path):
                    return path
            time.sleep(1)
        return ""

    def _text(self, path: str) -> str:
        obj = first(self.alt, path)
        return text_of(self.alt, obj) if obj is not None else ""

    def _back(self, screen: str) -> None:
        button = first(self.alt, screen + "/Header/BackBtn")
        if button is not None:
            press(button)
            time.sleep(2)

    def _dismiss_dialog(self, dialog: str) -> None:
        button = first(self.alt, dialog + "/DialougeBox/TakeTest", dialog + "/DialougeBox/Back",
                       dialog + "/DialougeBox/Close")
        if button is not None:
            press(button)
            time.sleep(1.5)

    def _rows(self, rows_path: str, mark: str) -> list[dict]:
        out = []
        for row in find_all(self.alt, rows_path):
            out.append({"id": row.name, "name": text_of(self.alt, row, "TestName"),
                        mark.lower(): bool(find_all(self.alt, f"//*[@id={row.id}]/{mark}")), "obj": row})
        return out

    def visible_screens(self) -> list[str]:
        return [o.name for o in find_all(self.alt, CANVAS + "/*")] + \
               [f"dialog:{o.name}" for o in find_all(self.alt, DIALOGS + "/*")]

    # -- navigation ----------------------------------------------------------------
    def open(self) -> None:
        button = first(self.alt, HOME_ROOT + "/CourseParent/Tests")
        assert button is not None, "Tests button not found on Home"
        press(button)
        time.sleep(3)
        popup_tracker.handle_popups(self.alt, where="Tests")      # 'take a test' popup -> Later
        assert self._wait(TABS, timeout=30), \
            f"Tests screen with Pending / Completed did not open (showing: {self.visible_screens()})"

    def to_tabs(self) -> None:
        for _ in range(6):
            if self._on(TABS):
                return
            for dialog in (NO_PENDING, NO_COMPLETED, ALREADY_DONE):
                if self._on(dialog):
                    self._dismiss_dialog(dialog)
            for screen in (FINAL_REVIEW, PART_REVIEW, RESULT, LSR, PENDING_SCREEN, COMPLETED_SCREEN):
                if self._on(screen):
                    self._back(screen)
                    break
            time.sleep(1)

    def completed(self) -> list[dict]:
        self.to_tabs()
        press(first(self.alt, TAB_COMPLETED))
        shown = self._wait(COMPLETED_SCREEN, NO_COMPLETED, timeout=20)
        time.sleep(2)
        rows = self._rows(COMPLETED_ROWS, "Tick") if shown == COMPLETED_SCREEN else []
        if shown == NO_COMPLETED:
            self._dismiss_dialog(NO_COMPLETED)
        self.to_tabs()
        return rows

    def open_pending(self) -> list[dict]:
        """Open the Pending list and return its rows ([] when there are none). Stays on the list."""
        self.to_tabs()
        press(first(self.alt, TAB_PENDING))
        shown = self._wait(PENDING_SCREEN, NO_PENDING, timeout=20)
        time.sleep(2)
        if shown != PENDING_SCREEN or self._on(NO_PENDING):
            self._dismiss_dialog(NO_PENDING)
            return []
        return self._rows(PENDING_ROWS, "Lock")

    # -- taking the test -----------------------------------------------------------
    def _next_part(self):
        """The first part (Reading, Speaking, Listening) that has no tick yet."""
        for name in LSR_PARTS:
            part = first(self.alt, f"{LSR}/ContentParent/{name}")
            if part is None:
                continue
            if find_all(self.alt, f"//*[@id={part.id}]/tick"):
                continue
            return part
        return None

    def take(self, row: dict, timeout: int = 900) -> None:
        result = self.result
        result.attempted = {k: v for k, v in row.items() if k != "obj"}
        print(f"[tests] attempting: {row['name']} ({row['id']})")
        press(row["obj"])
        started, idle, same_question, last_signature, last_part_at = time.time(), 0, 0, None, 0.0
        while True:
            if time.time() - started > timeout:
                result.ended = f"stuck: test not finished within {timeout}s (showing: {self.visible_screens()})"
                break
            if self._on(RESULT):
                time.sleep(1.5)
                result.ended = "result shown"
                result.marks = self._text(RESULT + "/TextArea/TotalMarks/MarksTxt")
                result.grade = self._text(RESULT + "/TextArea/Grade/Grade")
                break
            if self._on(PART_REVIEW):
                # after each part: the review page with right / wrong answers, then back to the parts
                time.sleep(2)
                rows = len(find_all(self.alt, PART_REVIEW_ROWS))
                part = result.parts[len(result.part_reviews)] if len(result.part_reviews) < len(result.parts) else "?"
                result.part_reviews.append({"part": part, "rows": rows})
                print(f"[tests] review page after {part}: {rows} question row(s)")
                self._back(PART_REVIEW)
                idle = 0
                time.sleep(2)
                continue
            if self._on(ALREADY_DONE):
                result.ended = "stuck: app says the test is already completed"
                self._dismiss_dialog(ALREADY_DONE)
                break

            question = self.quiz.current_question()
            if question is not None:
                idle = 0
                signature = self.quiz._signature(question)
                same_question = same_question + 1 if signature == last_signature else 0
                last_signature = signature
                if same_question >= 3:
                    result.ended = f"stuck: question did not change ({question.label})"
                    break
                answer = self.quiz.answer(question, len(result.questions) + 1)
                result.questions.append(answer)
                if not answer.known:
                    result.ended = f"stuck: unknown question type {question.obj.name}"
                    break
                continue

            if self._on(LSR) and time.time() - last_part_at > 8:
                part = self._next_part()
                if part is not None:
                    idle = 0
                    result.parts.append(part.name)
                    print(f"[tests] starting part: {part.name}")
                    press(part)
                    last_part_at = time.time()
                    time.sleep(3)
                    continue

            idle += 1
            if idle >= 40:
                result.ended = f"stuck: nothing to do for 80s (showing: {self.visible_screens()})"
                break
            time.sleep(2)

        if result.ended.startswith("stuck"):
            blank_screen.report("tests_section", self.alt, result.ended)
        print(f"[tests] {result.ended}; parts {result.parts}; {len(result.questions)} question(s); "
              f"marks {result.marks!r} grade {result.grade!r}")

    def review_and_revise(self) -> None:
        """Result page -> Review -> the review page of the whole test -> Revise -> Fun Learn path."""
        result = self.result
        button = first(self.alt, RESULT + "/Review")
        if button is None:
            result.final_review, result.revise = False, "no Review button on the result page"
            return
        press(button)
        result.final_review = bool(self._wait(FINAL_REVIEW, timeout=30))
        if not result.final_review:
            result.revise = "review page did not open"
            return
        revise = []
        end = time.time() + 30                        # rows arrive from the server
        while time.time() < end and not revise:
            time.sleep(2)
            revise = find_all(self.alt, FINAL_REVIEW + "//Revise")
        result.final_review_rows = len(revise)
        print(f"[tests] final review page: {len(revise)} question(s) with a Revise button")
        if not revise:
            result.revise = "no Revise button on the review page"
            return
        press(revise[0])
        opened = self._wait(FUNLEARN_MAP, timeout=40)
        result.revise = "Fun Learn path opened" if opened else             f"Fun Learn path did not open (showing: {self.visible_screens()})"
        print(f"[tests] Revise -> {result.revise}")

    def _reopen(self) -> None:
        """Back to Home and into Tests again (Revise leaves the Tests section)."""
        from screens.home_screen import HomeScreen
        HomeScreen(self.alt).ensure_home()
        self.open()

    # -- the whole check -----------------------------------------------------------
    def run(self) -> TestsResult:
        result = self.result
        self.open()
        result.completed_before = [{k: v for k, v in r.items() if k != "obj"} for r in self.completed()]
        pending = self.open_pending()
        result.pending_before = [{k: v for k, v in r.items() if k != "obj"} for r in pending]
        print(f"[tests] pending: {[r['name'] for r in pending]}; "
              f"completed: {[r['name'] for r in result.completed_before]}")
        open_rows = [r for r in pending if not r["lock"]]
        if not open_rows:
            result.ended = "no pending tests"
            self.to_tabs()
            self.write_report()
            return result

        row = open_rows[0]
        self.take(row)
        if result.ended == "result shown":
            self.review_and_revise()
            self._reopen()
            after = self.open_pending()
            same = [r for r in after if r["id"] == row["id"]]
            if not same:
                result.still_pending, result.reattempt = False, "no longer in the Pending list"
            elif same[0]["lock"]:
                result.still_pending, result.reattempt = False, "still listed under Pending, but locked"
            else:
                press(same[0]["obj"])
                shown = self._wait(ALREADY_DONE, RESULT, LSR, timeout=15)
                time.sleep(2)
                if shown == LSR and self._next_part() is not None:
                    result.still_pending, result.reattempt = True, "the test opened again with parts left to take"
                else:
                    result.still_pending = False
                    result.reattempt = {ALREADY_DONE: "app says the test is already completed",
                                        RESULT: "opens its result, not the test",
                                        LSR: "opens with every part ticked"}.get(shown, "nothing opened")
            done = [r for r in self.completed() if r["id"] == row["id"]]
            result.in_completed = bool(done)
            result.completed_tick = done[0]["tick"] if done else None
        self.to_tabs()
        self.write_report()
        return result

    def write_report(self) -> str:
        r = self.result
        lines = ["# Tests section: pending, attempt, completed", "",
                 f"Pending before: {len(r.pending_before)}  |  Completed before: {len(r.completed_before)}",
                 f"Outcome: {r.ended}"]
        if r.attempted:
            lines += ["", f"## Attempted: {r.attempted.get('name')}  ({r.attempted.get('id')})",
                      f"- parts taken: {', '.join(r.parts) or 'none'}",
                      f"- questions: {len(r.questions)}",
                      f"- marks: {r.marks or '?'}  |  grade: {r.grade or '?'}",
                      "- review page after each part: " + (", ".join(
                          f"{p['part']} ({p['rows']} rows)" for p in r.part_reviews) or "none seen"),
                      f"- Review on the result page: {'opened' if r.final_review else 'NOT opened'}"
                      f" ({r.final_review_rows} question(s) with Revise)",
                      f"- Revise: {r.revise or 'not tried'}",
                      f"- can it be attempted again: {'YES' if r.still_pending else 'no'} ({r.reattempt})",
                      f"- listed under Completed: {'yes' if r.in_completed else 'NO'}"
                      f"  |  tick: {'yes' if r.completed_tick else 'NO'}"]
            for q in r.questions:
                lines.append(f"  - Q{q.number} {q.type}: {q.action} -> {q.outcome}")
        lines += [f"- note: {note}" for note in r.notes]
        text = "\n".join(lines) + "\n"
        settings.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        (settings.REPORTS_DIR / REPORT_MD).write_text(text, encoding="utf-8")
        (settings.REPORTS_DIR / REPORT_JSON).write_text(json.dumps(asdict(r), indent=2, default=str), encoding="utf-8")
        return text
