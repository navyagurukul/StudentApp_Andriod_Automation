"""App problems the suite ran into and had to work around, kept for the dev team.

Each entry goes to reports/app_issues.md with a device screenshot beside it, and the
session summary lists them (conftest.py).
"""
from __future__ import annotations

import datetime as dt
import os
import subprocess

from config import settings
from utils.adb_tools import adb_path

FILE = settings.REPORTS_DIR / "app_issues.md"
seen: list[dict] = []


def reset() -> None:
    seen.clear()
    settings.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    FILE.write_text("# App issues found during the run\n\n", encoding="utf-8")


def report(title: str, details: str, alt=None) -> None:
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    shot = f"app_issue_{stamp}.png"
    try:
        command = [adb_path()] + (["-s", settings.UDID] if settings.UDID else []) + ["exec-out", "screencap", "-p"]
        (settings.REPORTS_DIR / shot).write_bytes(subprocess.run(command, capture_output=True, timeout=30).stdout)
    except Exception:
        shot = "(screenshot failed)"
    test = os.environ.get("PYTEST_CURRENT_TEST", "").split(" ")[0]
    seen.append({"title": title, "details": details, "test": test, "screenshot": shot})
    settings.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    with FILE.open("a", encoding="utf-8") as handle:
        handle.write(f"## {title}\n- when: {stamp}\n- during: `{test}`\n- screenshot: `{shot}`\n\n{details}\n\n")
    print(f"\n[APP ISSUE] {title} (reports/app_issues.md, {shot})")


def summary() -> str:
    if not seen:
        return "App issues: none recorded."
    lines = [f"App issues: {len(seen)} recorded (reports/app_issues.md)"]
    counts: dict[str, int] = {}
    for issue in seen:
        counts[issue["title"]] = counts.get(issue["title"], 0) + 1
    lines += [f"- {title} x{count}" for title, count in counts.items()]
    return "\n".join(lines)
