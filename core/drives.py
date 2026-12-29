"""The drives Scope shows (USB sticks, disks, network places): what the GIO helper reports
(core/drives_gio_helper.py, run with the system's Python), with free space and SEITON's own
drives left out ("apps/Scope/Designdocument File browser.md", step 3).

Scope only shows and asks: mounting, unmounting and passwords are the desktop's (GIO,
UDisks2, gvfs), so a stick mounted in Nemo is mounted in Scope and the other way round.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Callable, Dict, List, Optional

from core.entry_properties import mount_of

HELPER = Path(__file__).with_name("drives_gio_helper.py")
SYSTEM_PYTHONS = ("/usr/bin/python3", "/bin/python3")

# Mounts of SEITON itself, not drives (the "Perspektiven" FUSE drive, core/perspective_fuse.py).
OWN_SOURCES = frozenset({"PerspectiveDriveFuse"})

KIND_ORDER = {"removable": 0, "network": 1, "disk": 2, "other": 3}


def system_python(candidates=SYSTEM_PYTHONS,
                  probe: Callable[[str], bool] = None) -> str:
    """A Python that has GIO (python3-gi), "" when there is none (then no drives are shown)."""
    def has_gio(python: str) -> bool:
        try:
            return subprocess.run([python, "-c", "import gi; gi.require_version('Gio', '2.0')"],
                                  capture_output=True, timeout=10, check=False).returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False
    probe = probe or has_gio
    for python in candidates:
        if os.access(python, os.X_OK) and probe(python):
            return python
    return ""


def helper_command(python: str, *args: str) -> List[str]:
    # -I: the helper reads nothing from the current folder or the environment's paths.
    return [python, "-I", str(HELPER), *args]


def parse(line: str) -> Optional[List[Dict[str, object]]]:
    """The drives of one line of the helper's list/watch output, None when it is no such line."""
    try:
        data = json.loads(line)
    except ValueError:
        return None
    drives = data.get("drives") if isinstance(data, dict) else None
    return drives if isinstance(drives, list) else None


def _space(path: str, statvfs: Callable) -> Dict[str, int]:
    try:
        info = statvfs(path)
    except OSError:
        return {"free": -1, "total": -1}
    return {"free": int(info.f_bavail * info.f_frsize), "total": int(info.f_blocks * info.f_frsize)}


def shown(drives: List[Dict[str, object]], mountinfo: Optional[str] = None,
          statvfs: Callable = os.statvfs) -> List[Dict[str, object]]:
    """The drives to show, sorted (removable, network, disks, others; then by name), each with
    free and total bytes where mounted (-1 where unknown); SEITON's own mounts left out."""
    out = []
    for drive in drives:
        path = str(drive.get("path") or "")
        if path and mount_of(Path(path), mountinfo)["source"] in OWN_SOURCES:
            continue
        item = dict(drive)
        item.update(_space(path, statvfs) if path else {"free": -1, "total": -1})
        out.append(item)
    out.sort(key=lambda d: (KIND_ORDER.get(str(d.get("kind")), 9), str(d.get("name", "")).lower()))
    return out


def drive_holding(path: str, drives: List[Dict[str, object]]) -> Optional[Dict[str, object]]:
    """The mounted drive path lies on (the deepest), None when it lies on none of them."""
    best = None
    for drive in drives:
        root = str(drive.get("path") or "")
        if root and (path == root or path.startswith(root.rstrip("/") + "/")):
            if best is None or len(root) > len(str(best["path"])):
                best = drive
    return best
