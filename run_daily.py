"""Run the Student App QA pass and post a per-area summary to Slack. Built for a
daily scheduled run — the AltTester counterpart of the teacher-app daily report.

The report is grouped by area — **Connectivity, Login, Home** (grow as the suite
does) — each with its own PASS/FAIL, headed with the app version. Tests that can't
run because the AltServer/broker is down show as **skipped** (not failed), so a
license/broker outage reads clearly instead of as a wall of red.

Usage (with the venv python):
    python run_daily.py                 # full suite -> Slack
    python run_daily.py -m connectivity # a subset
    python run_daily.py tests/test_x.py # explicit scope

Config (.env or environment):
    SLACK_WEBHOOK_URL   Slack Incoming Webhook URL (required to post)
    APP_VERSION         override the version shown in the header (else auto)
"""
from __future__ import annotations

import datetime
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

PY = sys.executable
REPORTS = ROOT / "reports"
JUNIT = REPORTS / "junit.xml"

from utils.junit_summary import AREAS, parse_junit, area_line as _area_line  # noqa: E402


def area_line(area, records):
    return _area_line(area, records, icons=True)


def run_pytest(args):
    REPORTS.mkdir(parents=True, exist_ok=True)
    if JUNIT.exists():
        JUNIT.unlink()
    cmd = [PY, "-m", "pytest", *args, f"--junitxml={JUNIT}", "-p", "no:cacheprovider"]
    subprocess.run(cmd, cwd=str(ROOT))


def app_version_label():
    # Prefer the live value the connectivity test captured this run.
    captured = REPORTS / "app_version.txt"
    if captured.exists():
        v = captured.read_text(encoding="utf-8").strip()
        if v and v.lower() != "unknown":
            return f"V{v}"
    from utils import app_version
    return app_version.label()


def post_slack(text):
    url = os.getenv("SLACK_WEBHOOK_URL", "").strip()
    if not url:
        print("[run_daily] SLACK_WEBHOOK_URL not set — printing report instead:\n")
        print(text)
        return
    r = requests.post(url, json={"text": text}, timeout=30)
    r.raise_for_status()
    print("[run_daily] posted to Slack.")


def blocked_reason() -> str:
    """Why did every test skip?

    An all-skipped run has two very different causes - no instrumented build on
    the device, or the relay not reachable - and they need different fixes, so
    name the real one instead of always blaming the broker.
    """
    from config import settings
    from utils.adb_tools import adb_path
    pkg = settings.APP_PACKAGE
    try:
        out = subprocess.run(
            [adb_path(), "shell", "pm", "list", "packages", pkg],
            capture_output=True, text=True, timeout=30,
        ).stdout
    except Exception:
        return "AltServer/broker down"
    # `pm list packages <filter>` matches substrings, so ...student also hits
    # ...studentapp. Compare whole lines.
    installed = {ln.strip().removeprefix("package:") for ln in out.splitlines() if ln.strip()}
    if pkg not in installed:
        return f"instrumented build not installed ({pkg})"
    return "AltServer/broker down"


def main():
    args = sys.argv[1:] or []
    import time
    run_started = time.time()
    run_pytest(args)
    records = parse_junit(JUNIT)

    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    version = app_version_label()

    if not records:
        post_slack(
            f"*Student App QA — Daily* ({now})   ⚠️ could not run tests\n"
            f"App version: {version}"
        )
        sys.exit(1)

    total = len(records)
    passed = sum(1 for r in records if r["ok"])
    failed = sum(1 for r in records if r["failed"])
    skipped = sum(1 for r in records if r["skipped"])
    runtime = sum(r["time"] for r in records)

    if failed:
        status = "❌ FAIL"
    elif passed == 0 and skipped:
        status = f"⤼ BLOCKED ({blocked_reason()})"
    else:
        status = "✅ PASS"

    lines = [
        f"*Student App QA — Daily* ({now})   {status}",
        f"App version: *{version}*",
        f"Passed {passed}/{total}  •  Failed {failed}  •  Skipped {skipped}  •  {runtime:.0f}s",
        "",
    ]
    lines += [area_line(a, records) for a in AREAS]
    try:                                   # per-section details: what was checked, what passed
        from utils.section_details import build as section_details
        details = section_details(records, REPORTS, run_started)
        if details:
            lines.append(details)
    except Exception as exc:               # never lose the summary because of the details
        lines.append(f"_(details unavailable: {type(exc).__name__}: {exc})_")
    post_slack("\n".join(lines))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
