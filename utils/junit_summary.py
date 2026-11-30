"""Read pytest's junit.xml and group the results by app area.

Shared by run_daily.py (Slack report) and build_check.py (dev-team build check).
Standard library only.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

AREAS = ["Connectivity", "Login", "Home", "Stories", "Word Fun", "Quiz", "Videos", "Fun Learn"]


def classify(classname: str, name: str) -> str:
    c = (classname or "").replace(".", "/").lower()
    n = (name or "").lower()
    if "test_connectivity" in c:
        return "Connectivity"
    if "test_login" in c:
        return "Login"
    if "test_home" in c:
        return "Home"
    if "test_funlearn" in c:
        return "Fun Learn"
    if "test_content" in c:
        # check video before quiz - every test name contains "test_"
        if "video" in n:
            return "Videos"
        if "stories" in n:
            return "Stories"
        if "wordfun" in n or "word_fun" in n:
            return "Word Fun"
        if "quiz" in n:
            return "Quiz"
    return "Connectivity"


def parse_junit(path: Path) -> list[dict]:
    if not Path(path).exists():
        return []
    root = ET.parse(path).getroot()
    suites = root.findall("testsuite") or [root]
    out = []
    for suite in suites:
        for case in suite.findall("testcase"):
            problem = case.find("failure")
            if problem is None:
                problem = case.find("error")
            skip = case.find("skipped")
            failed = problem is not None
            skipped = skip is not None
            detail = problem if failed else skip
            message = " ".join((detail.get("message") or "").split()) if detail is not None else ""
            out.append({
                "area": classify(case.get("classname"), case.get("name")),
                "name": case.get("name"),
                "failed": failed,
                "skipped": skipped,
                "ok": not failed and not skipped,
                "time": float(case.get("time", 0) or 0),
                "message": message,
            })
    return out


def area_line(area: str, records: list[dict], icons: bool = False) -> str:
    """One line per area. icons=True uses emoji (Slack); False is plain ASCII (cmd.exe)."""
    ok_mark, fail_mark, skip_mark = ("✅", "❌", "⤼") if icons else ("PASS", "FAIL", "--  ")
    bullet = "• " if icons else ""
    recs = [r for r in records if r["area"] == area]
    if not recs:
        return f"{bullet}{area:<13} {skip_mark} not run"
    total = len(recs)
    passed = sum(1 for r in recs if r["ok"])
    failed = [r["name"] for r in recs if r["failed"]]
    skipped = sum(1 for r in recs if r["skipped"])
    if failed:
        line = f"{bullet}{area:<13} {fail_mark} {passed}/{total}  - " + ", ".join(failed[:3])
        if len(failed) > 3:
            line += f" +{len(failed) - 3} more"
        return line
    if passed == 0 and skipped:
        return f"{bullet}{area:<13} {skip_mark} skipped ({skipped})"
    return f"{bullet}{area:<13} {ok_mark} {passed}/{total}"
