"""Find the one adb every part of the suite must use.

A PC often has several adb.exe (Android SDK, chocolatey, Unity's bundled copy) and
mixed versions kill each other's server, which drops `adb reverse`. Order:
  1. ADB_PATH env (build_check.py sets it for the whole run)
  2. tools/platform-tools/ inside this folder (downloaded by build_check.py)
  3. the Android SDK (ANDROID_HOME / ANDROID_SDK_ROOT / default install paths)
  4. whatever `adb` is on PATH
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def adb_path() -> str:
    name = "adb.exe" if os.name == "nt" else "adb"
    explicit = os.environ.get("ADB_PATH", "").strip()
    if explicit and Path(explicit).exists():
        return explicit
    candidates = [ROOT / "tools" / "platform-tools" / name]
    for base in (os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT"),
                 os.path.join(os.environ.get("LOCALAPPDATA", ""), "Android", "Sdk"),
                 os.path.expanduser("~/Library/Android/sdk"),
                 os.path.expanduser("~/Android/Sdk")):
        if base:
            candidates.append(Path(base) / "platform-tools" / name)
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return shutil.which("adb") or "adb"
