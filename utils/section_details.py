"""Per-section details for the daily Slack report: what was checked in each area and
what passed, built from the reports the tests write (reports/*_report.json / .md,
reports/popups.json) and from the junit results.

Only report files written during THIS run are used (modified after `run_started`),
so a section that did not run never shows stale details from an earlier run.
"""
from __future__ import annotations

import datetime
import json
import re
from pathlib import Path

LESSON_SECTIONS = [("Stories", "stories_report"), ("Word Fun", "wordfun_report"), ("Fun Learn", "funlearn_report")]

# One line per test: what it checks (shown next to its result).
TEST_CHECKS = {
    "test_connected_and_scene_loaded": "app connects, first scene loads, app version read",
    "test_screenshot_and_screensize": "screenshot + screen size",
    "test_home_hub_loads": "Home hub loads after login",
    "test_open_stories": "Stories opens from Home",
    "test_open_wordfun": "Word Fun opens from Home",
    "test_open_quiz_tests": "Tests opens from Home (Pending / Completed tabs)",
    "test_stories_stars_stop_after_ten_attempts": "no stars after 10 attempts + toast",
    "test_tests_pending_and_completed_lists_open": "Pending and Completed lists open",
    "test_tests_attempt_a_pending_assessment": "attempt a pending assessment",
    "test_tests_review_pages_and_revise_opens_funlearn": "review pages + Revise opens Fun Learn",
    "test_tests_attempted_assessment_cannot_be_taken_again": "attempted assessment cannot be taken again",
    "test_tests_attempted_assessment_is_under_completed_with_tick": "attempted assessment under Completed with a tick",
    "test_parent_screen_shows_logout": "Logout option on the parent screen",
    "test_logout_button_returns_to_login_screen": "Logout returns to the login screen",
    "test_login_screen_loads": "login screen loads",
    "test_mobile_field_accepts_input": "mobile number field accepts input",
    "test_login_advances_to_school_code": "unregistered number goes to School Code",
    "test_back_from_school_code_returns_to_login": "Back from School Code returns to login",
}


def _fresh(path: Path, run_started: float) -> bool:
    return path.exists() and path.stat().st_mtime >= run_started


def _icon(record: dict) -> str:
    if record["failed"]:
        return "❌"
    if record["skipped"]:
        return "⤼"
    return "✅"


def _test_lines(records: list[dict], area: str) -> list[str]:
    lines = []
    for r in records:
        if r["area"] != area:
            continue
        what = TEST_CHECKS.get(r["name"])
        if what is None:
            continue                     # the big section tests are described by their report
        line = f"   {_icon(r)} {what}"
        if (r["skipped"] or r["failed"]) and r.get("message"):
            line += f"  _({r['message'][:140]})_"
        lines.append(line)
    return lines


def _stars_range(md: Path):
    if not md.exists():
        return None
    match = re.search(r"Stars on the lesson list: (\S+) -> (\S+)", md.read_text(encoding="utf-8"))
    return (match.group(1), match.group(2)) if match else None


def _lesson_line(lesson: dict) -> str:
    questions = lesson.get("questions") or []
    correct = sum(1 for q in questions if str(q.get("outcome", "")).startswith("correct"))
    wrong = sum(1 for q in questions if str(q.get("outcome", "")).startswith("wrong"))
    skipped = sum(1 for q in questions if "skip" in str(q.get("outcome", "")).lower())
    answered = len(questions) - correct - wrong - skipped     # e.g. jumble-up: "answered"
    gained = 0
    animations = 0
    for q in questions:
        before, after = q.get("stars_before"), q.get("stars_after")
        if isinstance(before, (int, float)) and isinstance(after, (int, float)):
            gained += after - before
        if q.get("star_animation"):
            animations += 1

    ended = str(lesson.get("ended", ""))
    ok = not ended.startswith("stuck")
    parts = []
    if lesson.get("videos"):
        langs = []
        for block in lesson.get("languages") or []:
            for res in block.get("results") or []:
                langs.append(f"{res.get('language')} {'✅' if res.get('plays') else '❌'}")
        parts.append(f"{lesson['videos']} video(s)" + (f" [{', '.join(langs)}]" if langs else ""))
    if questions:
        q_text = f"{len(questions)} questions ({correct} correct"
        if answered:
            q_text += f", {answered} answered"
        if wrong:
            q_text += f", {wrong} wrong"
        if skipped:
            q_text += f", {skipped} speech skipped"
        parts.append(q_text + ")")
    for trophy in lesson.get("trophies") or []:
        parts.append(f"trophy: \"{trophy.get('title', '')}\" {trophy.get('correct', '')}"
                     f", review page {'✅' if trophy.get('review_shown') else '❌'}")
    is_trophy = bool(lesson.get("trophies")) or "trophy" in str(lesson.get("name", "")).lower()
    if is_trophy:
        parts.append("no star animation ✅" if animations == 0 else f"star animation shown {animations}x ❌")
    elif questions:
        parts.append(f"stars +{gained:g}, star animation {animations}x")
    if lesson.get("star_limit_notice"):
        parts.append(f"toast: \"{lesson['star_limit_notice']}\"")
    tick = lesson.get("tick")
    parts.append("tick ✅" if tick is True else ("tick ❌" if tick is False else "tick not read"))
    if ok:
        parts.append("next lesson ✅" if ended.startswith("next lesson") else ended)
    line = f"   {'✅' if ok else '❌'} *{lesson.get('name', '?')}*: " + " • ".join(parts)
    if not ok:
        line += f"\n        ❌ {ended}"
    for note in lesson.get("notes") or []:
        line += f"\n        ⚠️ {note}"
    return line


def _lesson_section(area: str, stem: str, reports: Path, run_started: float) -> list[str]:
    js = reports / f"{stem}.json"
    if not _fresh(js, run_started):
        return []
    try:
        lessons = json.loads(js.read_text(encoding="utf-8"))
    except Exception:
        return []
    if not lessons:
        return []
    videos = sum(l.get("videos", 0) for l in lessons)
    questions = sum(len(l.get("questions") or []) for l in lessons)
    header = f"*{area}*: {len(lessons)} lessons • {videos} videos • {questions} questions"
    stars = _stars_range(reports / f"{stem}.md")
    if stars:
        header += f" • stars on the list {stars[0]} → {stars[1]}"
    types = {}
    for l in lessons:
        for q in l.get("questions") or []:
            types[q.get("type", "?")] = types.get(q.get("type", "?"), 0) + 1
    lines = [header]
    lines += [_lesson_line(l) for l in lessons]
    if types:
        lines.append("   question types: " + ", ".join(f"{k} x{v}" for k, v in sorted(types.items())))
    return lines


def _tests_section(reports: Path, run_started: float) -> list[str]:
    js = reports / "tests_section_report.json"
    if not _fresh(js, run_started):
        return []
    try:
        t = json.loads(js.read_text(encoding="utf-8"))
    except Exception:
        return []
    lines = []
    pending = t.get("pending_before") or []
    completed = t.get("completed_before") or []
    lines.append(f"   Pending: {len(pending)}" + (f" ({', '.join(p.get('name', '?') for p in pending)})" if pending else ""))
    lines.append("   Completed: " + (", ".join(f"{c.get('name', '?')} {'✅ tick' if c.get('tick') else '❌ no tick'}"
                                             for c in completed) or "none"))
    attempted = t.get("attempted") or {}
    if attempted:
        lines.append(f"   Attempted: {attempted.get('name', '?')} • {len(t.get('questions') or [])} questions"
                     f" • marks {t.get('marks') or '?'} • grade {t.get('grade') or '?'}")
        if t.get("reattempt"):
            lines.append(f"   Re-attempt: {t['reattempt']}")
        if t.get("in_completed") is not None:
            lines.append(f"   Under Completed afterwards: {'✅' if t['in_completed'] else '❌'}"
                         f"{' with tick ✅' if t.get('completed_tick') else ''}")
    lines.append(f"   Outcome: {t.get('ended', '')}")
    return lines


def _popups(reports: Path, run_started: float) -> list[str]:
    js = reports / "popups.json"
    if not _fresh(js, run_started):
        return []
    try:
        rows = json.loads(js.read_text(encoding="utf-8"))
    except Exception:
        return []
    started = datetime.datetime.fromtimestamp(run_started).strftime("%Y-%m-%d %H:%M:%S")
    counts = {}
    for row in rows:
        if str(row.get("time", "")) < started:
            continue
        key = f"{row.get('popup', '?')} → {row.get('action', '?')}" if row.get("action") else row.get("popup", "?")
        counts[key] = counts.get(key, 0) + 1
    if not counts:
        return []
    return ["*Popups handled:* " + " • ".join(f"{k} x{v}" for k, v in counts.items())]


def build(records: list[dict], reports: Path, run_started: float) -> str:
    """The detailed part of the Slack report (empty if there is nothing to add)."""
    out = ["", "*What was checked*"]
    for area in ("Connectivity", "Home"):
        tests = _test_lines(records, area)
        if tests:
            out += [f"*{area}*"] + tests
    for area, stem in LESSON_SECTIONS:
        out += _lesson_section(area, stem, reports, run_started)
        out += _test_lines(records, area)
    tests_lines = _tests_section(reports, run_started)
    test_results = _test_lines(records, "Tests")
    if tests_lines or test_results:
        out += ["*Tests*"] + tests_lines + test_results
    for area in ("Parent screen", "Login"):
        tests = _test_lines(records, area)
        if tests:
            out += [f"*{area}*"] + tests
    out += _popups(reports, run_started)
    issues = reports / "app_issues.md"
    if _fresh(issues, run_started):
        titles = re.findall(r"^## (.+)$", issues.read_text(encoding="utf-8"), flags=re.M)
        if titles:
            seen = {}
            for t in titles:
                seen[t] = seen.get(t, 0) + 1
            out.append("*App issues found:* " + " • ".join(f"{t} x{n}" for t, n in seen.items()))
    return "\n".join(out) if len(out) > 2 else ""
