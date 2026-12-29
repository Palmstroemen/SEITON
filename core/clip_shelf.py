"""
SEITON's Clipboard folder as a history ("apps/Scope/Designdocument File browser.md", step 1).

Every Ctrl+C in Scope puts a copy of the selection into the Clipboard folder (next to the
projects root), every Ctrl+X moves the selection there. One such put is a *batch*. Ctrl+V
takes the batches out newest first: a copied batch is copied out and stays, a cut batch is
moved out and is gone from the Clipboard.

The order lives in a small manifest in the folder (.seiton-clipboard.json). Things put there
by hand (drag and drop on the C tool) have no batch; each counts as a batch of its own, by
its modification time. Names that vanished from the folder drop out of their batch.
After a day a batch moves into Older/, after a week there into the trash (age()).
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List

from core.brand import COMMAND

MANIFEST = f".{COMMAND}-clipboard.json"


def _read(folder: Path) -> List[Dict]:
    try:
        data = json.loads((Path(folder) / MANIFEST).read_text(encoding="utf-8"))
        batches = data.get("batches", [])
        return [b for b in batches if isinstance(b, dict) and isinstance(b.get("names"), list)]
    except (OSError, ValueError, AttributeError):
        return []


def _write(folder: Path, batches: List[Dict]) -> None:
    path = Path(folder) / MANIFEST
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps({"batches": batches}, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def record(folder: Path, names: List[str], *, cut: bool) -> None:
    """Note a new batch (names inside folder), newest last in the manifest."""
    if not names:
        return
    batches = _read(folder)
    batches.append({"names": list(names), "cut": bool(cut), "at": datetime.now().isoformat(timespec="seconds")})
    _write(folder, batches)


def batches(folder: Path) -> List[Dict]:
    """
    The batches still in folder, newest first: {"paths": [...], "cut": bool, "at": iso}.
    Entries without a batch count one by one, by modification time.
    """
    folder = Path(folder)
    if not folder.is_dir():
        return []
    present = {p.name for p in folder.iterdir() if not p.name.startswith(".") and p.name != OLDER}
    listed: List[Dict] = []
    claimed = set()
    for batch in _read(folder):
        names = [n for n in batch["names"] if n in present and n not in claimed]
        if not names:
            continue
        claimed.update(names)
        listed.append({"names": names, "cut": bool(batch.get("cut")), "at": str(batch.get("at", ""))})
    for name in present - claimed:
        try:
            mtime = (folder / name).lstat().st_mtime
        except OSError:
            continue
        listed.append({"names": [name], "cut": False, "at": datetime.fromtimestamp(mtime).isoformat(timespec="seconds")})
    listed.sort(key=lambda b: b["at"])
    return [
        {"paths": [str(folder / n) for n in b["names"]], "cut": b["cut"], "at": b["at"]}
        for b in reversed(listed)
    ]


def tidy(folder: Path) -> None:
    """Drop batches whose names are all gone (after a cut batch was pasted)."""
    folder = Path(folder)
    if not (folder / MANIFEST).exists():
        return
    present = {p.name for p in folder.iterdir()} if folder.is_dir() else set()
    kept = []
    for batch in _read(folder):
        names = [n for n in batch["names"] if n in present]
        if names:
            kept.append({**batch, "names": names})
    _write(folder, kept)


# --- a gentle forgetting -----------------------------------------------------------------------
# What lay in the Clipboard longer than a day moves into Older/ (out of the Ctrl+V history,
# still there to fetch by hand); what lay in Older/ longer than a week goes into the trash
# (the desktop's, the Clipboard is in no project). Nothing is deleted for good here.

OLDER = "Older"
DAY = 24 * 60 * 60
KEEP_SECONDS = DAY
OLDER_SECONDS = 7 * DAY


def _age_of(batch_at: str, fallback: float) -> float:
    try:
        return datetime.fromisoformat(batch_at).timestamp()
    except (TypeError, ValueError):
        return fallback


def age(folder: Path, *, now: float, to_trash) -> Dict[str, List[str]]:
    """
    Move what is older than KEEP_SECONDS into Older/, and hand what lay in Older/ longer than
    OLDER_SECONDS to to_trash(path). Returns {"aged": [...], "trashed": [...]}.
    """
    import shutil
    from core.file_copy import free_name

    folder = Path(folder)
    report: Dict[str, List[str]] = {"aged": [], "trashed": []}
    if not folder.is_dir():
        return report
    older = folder / OLDER
    stamped = {}
    for batch in _read(folder):
        for name in batch["names"]:
            stamped[name] = batch.get("at", "")
    for entry in sorted(folder.iterdir()):
        if entry.name.startswith(".") or entry.name == OLDER:
            continue
        try:
            mtime = entry.lstat().st_mtime
        except OSError:
            continue
        put = _age_of(stamped.get(entry.name, ""), mtime)
        if now - put < KEEP_SECONDS:
            continue
        older.mkdir(exist_ok=True)
        target = older / free_name(older, entry.name, is_dir=entry.is_dir() and not entry.is_symlink())
        shutil.move(str(entry), str(target))
        os.utime(target, (now, now), follow_symlinks=False)  # the week in Older/ starts now
        report["aged"].append(str(target))
    if older.is_dir():
        for entry in sorted(older.iterdir()):
            try:
                since = entry.lstat().st_mtime
            except OSError:
                continue
            if now - since >= OLDER_SECONDS:
                try:
                    to_trash(entry)
                    report["trashed"].append(str(entry))
                except Exception:
                    continue
    if report["aged"]:
        tidy(folder)
    return report
