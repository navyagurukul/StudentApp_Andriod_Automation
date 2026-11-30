"""Video language check: while a lesson video plays, open Language, pick every
language one by one, Save, and confirm the video plays in each.

Object names are from "Video Screen.prefab" / UIVideoPlayer.cs / LanguageDialogueUIC.cs:

  controls (shown ~5 s after tapping the video)   Video Screen(Clone)/UI/bg/Language
  dialog                                          Video Screen(Clone)/LanguageDialogue/LanguageDialogue
    dropdown (TMP_Dropdown, current = Label)      .../Dropdown
    open list items                               .../Dropdown/Dropdown List/Viewport/Content/Item N: <name>
    Save                                          .../SaveButtonHolder/Button (1)
  player (UnityEngine.Video.VideoPlayer)          Video Screen(Clone)/Video Player

On Save the app reloads the video URL for that language, closes the dialog and
resumes from the same frame. "Plays" here means the player's time keeps moving.
The student's own language is selected last, so the profile ends as it started.
"""
from __future__ import annotations

import time

from screens.quiz_flow import find_all, first, press, text_of

VIDEO = "//ParentCanvas/Video Screen(Clone)"
LANGUAGE_BUTTON = VIDEO + "/UI/bg/Language"
DIALOG = VIDEO + "/LanguageDialogue/LanguageDialogue"
DROPDOWN = DIALOG + "/Dropdown"
ITEMS = DROPDOWN + "/Dropdown List/Viewport/Content/*"
SAVE = DIALOG + "/SaveButtonHolder/Button (1)"
PLAYER = VIDEO + "/Video Player"
VIDEO_ENDED = VIDEO + "/Last/Parent/NextButton"
TIMER = VIDEO + "/UI/bg/GameObject/currentTime"


class VideoLanguages:
    def __init__(self, alt):
        self.alt = alt

    # -- player ----------------------------------------------------------------------
    def _player(self, prop: str):
        player = first(self.alt, PLAYER)
        if player is None:
            return None
        try:
            return player.get_component_property("UnityEngine.Video.VideoPlayer", prop, "UnityEngine.VideoModule")
        except Exception:
            return None

    def _reveal_controls(self) -> None:
        width, height = self.alt.get_application_screensize()
        self.alt.tap([width / 2, height / 2])
        time.sleep(1)

    def _position(self):
        """Playback position: the player's time, else the on-screen timer text."""
        value = self._player("time")
        if value is not None:
            try:
                return float(value)
            except (TypeError, ValueError):
                pass
        if not find_all(self.alt, TIMER):
            self._reveal_controls()
        timer = first(self.alt, TIMER)
        return text_of(self.alt, timer) if timer is not None else None

    def is_playing(self, timeout: float = 15) -> tuple[bool, str]:
        """True when the playback position moves within the timeout."""
        start = self._position()
        end = time.time() + timeout
        while time.time() < end:
            time.sleep(1.5)
            now = self._position()
            if now is not None and start is not None and now != start:
                return True, f"{start} -> {now}"
            if start is None:
                start = now
        return False, f"stayed at {start}"

    def video_gone(self) -> bool:
        return not find_all(self.alt, VIDEO) or bool(find_all(self.alt, VIDEO_ENDED))

    # -- dialog ----------------------------------------------------------------------
    def _open_dialog(self) -> bool:
        for _ in range(4):
            if find_all(self.alt, DROPDOWN):
                return True
            button = first(self.alt, LANGUAGE_BUTTON)
            if button is None:
                self._reveal_controls()          # controls hide themselves after 5 s
                button = first(self.alt, LANGUAGE_BUTTON)
            if button is not None:
                press(button)
            time.sleep(2)                        # dialog loads its language list
        return bool(find_all(self.alt, DROPDOWN))

    def _open_list(self) -> list:
        """Open the dropdown; returns [(item object, language name)]."""
        dropdown = first(self.alt, DROPDOWN)
        if dropdown is None:
            return []
        if not find_all(self.alt, ITEMS):
            press(dropdown)
            time.sleep(1.2)
        out = []
        for item in find_all(self.alt, ITEMS):
            name = text_of(self.alt, item, "Item Label") or item.name.split(": ", 1)[-1]
            if name:
                out.append((item, name))
        return out

    def _choose(self, index: int, name: str) -> str:
        """Pick one language in the open list. Returns '' or a note."""
        items = self._open_list()
        note = ""
        if index < len(items):
            press(items[index][0])
            time.sleep(1)
        dropdown = first(self.alt, DROPDOWN)
        if dropdown is not None and text_of(self.alt, dropdown, "Label") != name:
            # item off-screen in a long list: set the dropdown directly
            dropdown.set_component_property("TMPro.TMP_Dropdown", "value", index, "Unity.TextMeshPro")
            note = "picked by setting the dropdown (tap did not select it)"
            time.sleep(0.5)
        return note

    # -- the check -------------------------------------------------------------------
    def check_all(self) -> list[dict]:
        """One result per language: {language, saved, plays, detail}."""
        results: list[dict] = []
        if not self._open_dialog():
            return [{"language": "(dialog)", "saved": False, "plays": False,
                     "detail": "Language button / dialog did not open"}]
        dropdown = first(self.alt, DROPDOWN)
        original = text_of(self.alt, dropdown, "Label")
        names = [name for _, name in self._open_list()]
        if not names:
            return [{"language": "(list)", "saved": False, "plays": False, "detail": "language list is empty"}]
        print(f"[languages] available: {', '.join(names)} (student's language: {original or '?'})")
        order = [n for n in names if n != original] + [n for n in names if n == original]

        for name in order:
            result = {"language": name, "saved": False, "plays": False, "detail": ""}
            results.append(result)
            if self.video_gone():
                result["detail"] = "video ended before this language could be checked"
                continue
            if not self._open_dialog():
                result["detail"] = "language dialog did not open"
                continue
            url_before = self._player("url")
            note = self._choose(names.index(name), name)
            save = first(self.alt, SAVE)
            if save is None:
                result["detail"] = "Save button not found"
                continue
            press(save)
            end = time.time() + 25                 # dialog closes when the new video URL is ready
            while time.time() < end and find_all(self.alt, DROPDOWN):
                time.sleep(1)
            result["saved"] = not find_all(self.alt, DROPDOWN)
            if not result["saved"]:
                result["detail"] = "dialog still open 25 s after Save (language not applied)"
                continue
            result["plays"], moved = self.is_playing()
            url_after = self._player("url")
            changed = "" if not (url_before and url_after) else (
                ", new video file" if url_after != url_before else ", same video file as before")
            result["detail"] = f"position {moved}{changed}" + (f"; {note}" if note else "")
            print(f"[languages] {name}: saved={result['saved']} plays={result['plays']} ({result['detail']})")
        return results
