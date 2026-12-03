"""Keep the app screen clear of the two test-build overlays, so navigation is visible.

1. AltTester green popup  - a real object: //AltTesterPrefab/AltDialog/Dialog, closed with
   its own CloseButton. AltTester shows it again whenever the connection status changes.
2. Unity development console - the red log lines on the left half of a Development build,
   shown whenever the app logs an error. It is drawn by the Unity engine itself: it is not a
   GameObject and the IL2CPP build has no API left to hide it, so this is the one place the
   suite looks at the picture (are its Clear / Close buttons there?) and taps Close.

Every console that had to be closed is kept as evidence: the first screenshot of each run is
saved to reports/log_console.png, because the lines in it are errors the app logged.
"""
from __future__ import annotations

import io
import subprocess
import time

from alttester import By

from config import settings
from utils.adb_tools import adb_path

GREEN_DIALOG = "//AltTesterPrefab/AltDialog/Dialog"
GREEN_CLOSE = GREEN_DIALOG + "/CloseButton"

# Console buttons as a fraction of the screen (landscape): Clear above Close, bottom centre.
CONSOLE_CLOSE = (0.515, 0.961)
CONSOLE_CLEAR = (0.515, 0.938)

closed = {"green_popup": 0, "log_console": 0}


def close_green_popup(alt) -> bool:
    try:
        if not alt.find_objects(By.PATH, GREEN_DIALOG):
            return False
        button = alt.find_object(By.PATH, GREEN_CLOSE)
        try:
            button.tap()
        except Exception:
            button.call_component_method("UnityEngine.UI.Button", "onClick.Invoke", "UnityEngine.UI", parameters=[])
        time.sleep(0.5)
        if alt.find_objects(By.PATH, GREEN_DIALOG):      # tap did not land: use the button's own click
            button.call_component_method("UnityEngine.UI.Button", "onClick.Invoke", "UnityEngine.UI", parameters=[])
        closed["green_popup"] += 1
        print("[clear view] AltTester green popup closed")
        return True
    except Exception as exc:
        print(f"[clear view] green popup not closed: {type(exc).__name__}")
        return False


def _screenshot():
    """Device screenshot as a PIL image (None when it cannot be taken)."""
    try:
        from PIL import Image
        command = [adb_path()] + (["-s", settings.UDID] if settings.UDID else []) + ["exec-out", "screencap", "-p"]
        raw = subprocess.run(command, capture_output=True, timeout=30).stdout
        return Image.open(io.BytesIO(raw)).convert("RGB")
    except Exception:
        return None


def _is_console_button(image, centre) -> bool:
    """A console button is a flat dark-grey box (with a little white text)."""
    width, height = image.size
    cx, cy = int(centre[0] * width), int(centre[1] * height)
    grey = total = 0
    for x in range(cx - int(0.012 * width), cx + int(0.012 * width), 3):
        for y in range(cy - int(0.006 * height), cy + int(0.006 * height), 2):
            r, g, b = image.getpixel((x, y))
            total += 1
            if max(r, g, b) - min(r, g, b) < 18 and max(r, g, b) < 120:
                grey += 1
    return total > 0 and grey / total > 0.6


def close_log_console() -> bool:
    image = _screenshot()
    if image is None or image.size[0] < image.size[1]:   # not landscape: not the app
        return False
    if not (_is_console_button(image, CONSOLE_CLOSE) and _is_console_button(image, CONSOLE_CLEAR)):
        return False
    if closed["log_console"] == 0:
        settings.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        image.save(settings.REPORTS_DIR / "log_console.png")
    width, height = image.size
    command = [adb_path()] + (["-s", settings.UDID] if settings.UDID else [])
    subprocess.run(command + ["shell", "input", "tap", str(int(CONSOLE_CLOSE[0] * width)),
                              str(int(CONSOLE_CLOSE[1] * height))], capture_output=True, timeout=30)
    closed["log_console"] += 1
    print("[clear view] development log console closed (errors kept in reports/log_console.png)")
    time.sleep(0.5)
    return True


def clear_view(alt) -> None:
    """Close whichever of the two overlays is showing."""
    close_log_console()
    close_green_popup(alt)
