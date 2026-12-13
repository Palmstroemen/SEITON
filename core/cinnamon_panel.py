# cinnamon_panel.py - SEITON's button in Cinnamon's panel (apps/Headline/cinnamon/)
#
# Where the Headline lives is set in its settings (Headline/place): the top edge, the taskbar or
# both. In the taskbar it needs its button, the applet, always right after the start menu
# (2026-12-13). The installer puts it in when the place asks for it, and the Headline puts it in
# or takes it out when the place is switched. Cinnamon keeps its applets in gsettings
# (org.cinnamon enabled-applets: "panel1:left:0:menu@cinnamon.org:77", ...).

from __future__ import annotations

import os
import shutil
import subprocess
from typing import Callable, List, Optional, Tuple

from core.brand import getenv

APPLET = "seiton-headline@seiton"
Get = Callable[[str, str], Optional[str]]
Set = Callable[[str, str, str], bool]


def _off() -> bool:
    """Tests set SEITON_PANEL_BUTTON=none (conftest.py): no test may change the real panel."""
    return getenv("PANEL_BUTTON") == "none"


PANEL_SCHEMA = "org.cinnamon"
START_MENU = "menu@cinnamon.org"


def gsettings_get(schema: str, key: str) -> Optional[str]:
    if _off():
        return None
    try:
        done = subprocess.run(["gsettings", "get", schema, key], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def gsettings_set(schema: str, key: str, value: str) -> bool:
    if _off():
        return False
    try:
        return subprocess.run(["gsettings", "set", schema, key, value], capture_output=True,
                              timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def applet_list(text: Optional[str]) -> Optional[List[str]]:
    """Cinnamon's enabled-applets as a list ("@as []" when empty); None when unreadable."""
    import ast  # noqa: PLC0415
    if text is None:
        return None
    text = text.strip()
    if text.startswith("@as "):
        text = text[4:]
    try:
        value = ast.literal_eval(text)
    except (ValueError, SyntaxError):
        return None
    return [str(v) for v in value] if isinstance(value, list) else None


def with_applet(applets: List[str], uuid: str, next_id: int) -> Optional[Tuple[List[str], int]]:
    """The applets with uuid right after the start menu (its panel and side; first on the first
    panel's left without one), those after it moved on by one; None when it is there already
    (it stays where the person put it)."""
    if any(entry.split(":")[3:4] == [uuid] for entry in applets):
        return None
    panel, side, position = "panel1", "left", 0
    for entry in applets:
        parts = entry.split(":")
        if len(parts) >= 4 and parts[3] == START_MENU and parts[2].isdigit():
            panel, side, position = parts[0], parts[1], int(parts[2]) + 1
            break
    placed = []
    for entry in applets:
        parts = entry.split(":")
        if len(parts) >= 4 and parts[0] == panel and parts[1] == side and parts[2].isdigit() \
                and int(parts[2]) >= position:
            parts[2] = str(int(parts[2]) + 1)
            entry = ":".join(parts)
        placed.append(entry)
    new = f"{panel}:{side}:{position}:{uuid}:{next_id}"
    index = next((i for i, e in enumerate(placed) if e.split(":")[:2] == [panel, side]
                  and e.split(":")[2].isdigit() and int(e.split(":")[2]) > position), len(placed))
    placed.insert(index, new)
    return placed, next_id + 1


def without_applet(applets: List[str], uuid: str) -> Optional[List[str]]:
    """The applets without uuid, those after it on its panel and side moved back; None when absent."""
    found = next((e.split(":") for e in applets if e.split(":")[3:4] == [uuid]), None)
    if found is None:
        return None
    panel, side, position = found[0], found[1], int(found[2]) if found[2].isdigit() else -1
    kept = []
    for entry in applets:
        parts = entry.split(":")
        if parts[3:4] == [uuid]:
            continue
        if parts[0] == panel and parts[1] == side and parts[2].isdigit() and int(parts[2]) > position >= 0:
            parts[2] = str(int(parts[2]) - 1)
        kept.append(":".join(parts))
    return kept




def on_cinnamon() -> bool:
    return "cinnamon" in os.environ.get("XDG_CURRENT_DESKTOP", "").lower() or bool(shutil.which("cinnamon"))


def put_in(get: Get = None, set_: Set = None) -> Optional[bool]:
    """The button into the panel, right after the start menu; True when put in, False when it
    was there already (it stays where the person put it), None when the panel cannot be read."""
    get = get or gsettings_get
    set_ = set_ or gsettings_set
    applets = applet_list(get(PANEL_SCHEMA, "enabled-applets"))
    next_text = (get(PANEL_SCHEMA, "next-applet-id") or "").split()[-1:]
    if applets is None or not next_text or not next_text[0].isdigit():
        return None
    placed = with_applet(applets, APPLET, int(next_text[0]))
    if placed is None:
        return False
    applets, next_id = placed
    return set_(PANEL_SCHEMA, "next-applet-id", str(next_id)) and set_(PANEL_SCHEMA, "enabled-applets", repr(applets))


def take_out(get: Get = None, set_: Set = None) -> bool:
    """The button out of the panel; True when it was there and is gone."""
    get = get or gsettings_get
    set_ = set_ or gsettings_set
    applets = applet_list(get(PANEL_SCHEMA, "enabled-applets"))
    kept = without_applet(applets, APPLET) if applets is not None else None
    return kept is not None and set_(PANEL_SCHEMA, "enabled-applets", repr(kept))


def follow_place(place: str, get: Get = None, set_: Set = None) -> Optional[bool]:
    """The button as the place asks: in for the taskbar and both, out for the top edge alone."""
    if not on_cinnamon():
        return None
    if place in ("taskbar", "both"):
        return put_in(get, set_)
    return take_out(get, set_)
