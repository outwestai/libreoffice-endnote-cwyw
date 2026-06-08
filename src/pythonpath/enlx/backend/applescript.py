"""macOS AppleScript bridge to the EndNote application (optional backend).

Used for "Open in EndNote" — launch EndNote on the document's library and,
when the cursor is in a citation, show exactly those records (EndNote's
`show records in {ids}` AppleScript command).

All functions are best-effort and degrade gracefully when EndNote isn't
installed or AppleScript fails; they raise EndNoteAppError with a readable
message for the caller to surface.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from enlx.log import get_logger

log = get_logger()


class EndNoteAppError(Exception):
    pass


def find_endnote_app() -> str | None:
    """Return the EndNote application name (e.g. 'EndNote 21') or None.

    The AppleScript target is the .app's name without extension; EndNote
    installs under /Applications/EndNote NN/EndNote NN.app.
    """
    candidates: list[Path] = []
    for base in (Path("/Applications"), Path("~/Applications").expanduser()):
        if base.is_dir():
            candidates += list(base.glob("EndNote*/EndNote*.app"))
            candidates += list(base.glob("EndNote*.app"))
    if not candidates:
        return None
    # prefer the highest version number
    def ver(p: Path) -> int:
        m = re.search(r"(\d+)", p.stem)
        return int(m.group(1)) if m else 0
    best = max(candidates, key=ver)
    return best.stem


def _osascript(script: str, timeout: float = 30.0) -> str:
    try:
        proc = subprocess.run(["osascript", "-e", script],
                              capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        raise EndNoteAppError("osascript not available (not macOS?)")
    except subprocess.TimeoutExpired:
        raise EndNoteAppError("EndNote did not respond in time")
    if proc.returncode != 0:
        raise EndNoteAppError(proc.stderr.strip() or "AppleScript error")
    return proc.stdout.strip()


def open_library(library_path: str) -> None:
    """Open the library file in its registered app (EndNote)."""
    p = Path(library_path)
    # macOS treats .enlp as a package; open the .enl inside if needed
    if p.suffix.lower() == ".enlp":
        enls = sorted(p.glob("*.enl"))
        if enls:
            p = enls[0]
    if not p.exists():
        raise EndNoteAppError(f"Library not found: {p}")
    subprocess.run(["open", str(p)], capture_output=True)


def activate(app_name: str | None = None) -> None:
    app = app_name or find_endnote_app()
    if not app:
        raise EndNoteAppError("EndNote application not found in /Applications")
    _osascript(f'tell application "{app}" to activate')


def show_records(record_ids: list[int], app_name: str | None = None) -> None:
    """Show only the given records in EndNote's front library window."""
    app = app_name or find_endnote_app()
    if not app:
        raise EndNoteAppError("EndNote application not found in /Applications")
    if not record_ids:
        _osascript(f'tell application "{app}" to activate')
        return
    ids = "{" + ", ".join(str(int(r)) for r in record_ids) + "}"
    # give EndNote a moment to finish opening the library before querying it
    script = f'''
        tell application "{app}"
            activate
            set tries to 0
            repeat until (count of documents) > 0 or tries > 20
                delay 0.25
                set tries to tries + 1
            end repeat
            try
                show records in {ids}
            on error
                show records in {ids} in document 1
            end try
        end tell
    '''
    _osascript(script, timeout=40.0)


def open_and_show(library_path: str, record_ids: list[int]) -> None:
    """Open the library and show the given records (if any)."""
    app = find_endnote_app()
    if not app:
        raise EndNoteAppError(
            "EndNote application not found. Install EndNote or open the "
            "library manually.")
    open_library(library_path)
    show_records(record_ids, app_name=app)
