"""Popup rules for the Student app + a log of every popup seen during a run.

QA rules (user, 2026-11-26):
- "Welcome Back !" popup: note the name shown, tap the dropdown arrow and note every
  name in the list (and how many), close the list, then tap Continue.
- Assessment popup ("Your teacher has asked you to take a test"): note it, then tap
  Later while testing other areas, or Take Test only when testing assessments.
- For both: record how many times it appears and on which screen / test.

Every appearance is appended to reports/popups.json; the session summary is written
to reports/popups_summary.md (see conftest.py).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import time

from alttester import By

from config import settings

EVENTS_FILE = settings.REPORTS_DIR / "popups.json"
SUMMARY_FILE = settings.REPORTS_DIR / "popups_summary.md"

WELCOME_TEXT = "Welcome Back"
ASSESSMENT_TEXT = "Your teacher has asked you"


def reset() -> None:
    EVENTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    EVENTS_FILE.write_text("[]", encoding="utf-8")


def _events() -> list:
    try:
        return json.loads(EVENTS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def _record(kind: str, alt, where: str, **details) -> dict:
    try:
        scene = alt.get_current_scene() if alt is not None else "App start"
    except Exception:
        scene = "?"
    event = {
        "time": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "popup": kind,
        "scene": scene,
        "where": where,
        "test": os.environ.get("PYTEST_CURRENT_TEST", "").split(" ")[0],
        **details,
    }
    events = _events()
    events.append(event)
    EVENTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    EVENTS_FILE.write_text(json.dumps(events, indent=2), encoding="utf-8")
    print(f"\n[popup] {kind} #{sum(1 for e in events if e['popup'] == kind)} on {scene} ({where}): {details}")
    return event


def record_permission(alt, where: str, question: str) -> None:
    """Android permission prompt that was allowed (user rule: always allow)."""
    _record("Permission", alt, where, question=question, action="Allow")


def record_simple(kind: str, alt, where: str, **details) -> None:
    """Log any other popup the suite answered (kind is the heading in the summary)."""
    _record(kind, alt, where, **details)


def _visible(alt, text: str):
    found = alt.find_objects_which_contain(By.TEXT, text)
    for obj in found:
        if obj.enabled:
            return obj
    return None


def _tap_text(alt, text: str) -> bool:
    for obj in alt.find_objects(By.TEXT, text):
        if obj.enabled:
            obj.tap()
            return True
    return False


def handle_welcome_back(alt, where: str) -> bool:
    """If 'Welcome Back !' is showing: note shown name + all dropdown names, then Continue."""
    if _visible(alt, WELCOME_TEXT) is None:
        return False

    dropdown = None
    for candidate in alt.find_objects(By.COMPONENT, "TMP_Dropdown"):
        if candidate.enabled:
            dropdown = candidate
            break

    shown_name = ""
    other_names: list[str] = []
    if dropdown is not None:
        try:
            shown_name = alt.find_object(By.PATH, f"//*[@id={dropdown.id}]/Label").get_text().strip()
        except Exception:
            shown_name = ""
        try:
            alt.find_object(By.PATH, f"//*[@id={dropdown.id}]/Arrow").tap()
            time.sleep(1.5)
            for item in alt.find_objects(By.PATH, "//Dropdown List//Item Label"):
                name = (item.get_text() or "").strip()
                if name and name not in other_names:
                    other_names.append(name)
        finally:
            # Close the list without choosing another profile (tap outside it).
            try:
                alt.find_object(By.PATH, "//Blocker").tap()
                time.sleep(1)
            except Exception:
                pass

    all_names = [shown_name] + [n for n in other_names if n != shown_name] if shown_name else other_names
    _record(
        "Welcome Back",
        alt,
        where,
        shown_name=shown_name,
        dropdown_names=all_names,
        name_count=len(all_names),
    )
    _tap_text(alt, "Continue")
    time.sleep(2)
    return True


def handle_assessment(alt, where: str, take_test: bool = False) -> bool:
    """If the assessment popup is showing: note it, then Later (default) or Take Test."""
    message_obj = _visible(alt, ASSESSMENT_TEXT)
    if message_obj is None:
        return False
    if not any(o.enabled for o in alt.find_objects(By.TEXT, "Later")):
        return False

    message = " ".join((message_obj.get_text() or "").split())
    action = "Take Test" if take_test else "Later"
    _record("Assessment", alt, where, message=message, action=action)
    _tap_text(alt, action)
    time.sleep(2)
    return True


def handle_popups(alt, where: str, take_test: bool = False) -> None:
    """Deal with any stacked popups (Welcome Back sits on top of the assessment one)."""
    for _ in range(3):
        handled = False
        try:
            handled = handle_welcome_back(alt, where) or handled
            handled = handle_assessment(alt, where, take_test=take_test) or handled
        except Exception as exc:  # popup vanished mid-check / transient timeout
            print(f"[popup] check skipped on {where}: {exc.__class__.__name__}")
        if not handled:
            return


def write_summary() -> str:
    events = _events()
    lines = ["# Popups seen during the run", ""]
    if not events:
        lines.append("No popups appeared.")
    for kind in ("Permission", "Welcome Back", "Assessment", "Submit answers", "Trophy start"):
        mine = [e for e in events if e["popup"] == kind]
        if not mine:
            continue
        lines.append(f"## {kind}: {len(mine)} time(s)")
        lines.append("")
        by_screen: dict[str, int] = {}
        for e in mine:
            key = f"{e['scene']} / {e['where']}"
            by_screen[key] = by_screen.get(key, 0) + 1
        for key, count in by_screen.items():
            lines.append(f"- {key}: {count}")
        lines.append("")
        for e in mine:
            if kind == "Permission":
                info = f"\"{e.get('question')}\" → **Allow**"
            elif kind == "Welcome Back":
                info = (f"shown **{e.get('shown_name')}**; dropdown {e.get('name_count')} name(s): "
                        f"{', '.join(e.get('dropdown_names', []))}")
            elif kind == "Trophy start":
                info = f"\"Win a trophy !\" → tapped **{e.get('action')}**"
            elif kind == "Submit answers":
                info = f"\"Do you want to submit your answers ?\" → tapped **{e.get('action')}**"
            else:
                info = f"\"{e.get('message')}\" → tapped **{e.get('action')}**"
            lines.append(f"- {e['time']} · {e['scene']} / {e['where']} · `{e['test']}` · {info}")
        lines.append("")
    text = "\n".join(lines)
    SUMMARY_FILE.write_text(text, encoding="utf-8")
    return text
