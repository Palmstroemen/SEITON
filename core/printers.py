# printers.py - the printers here, and a PDF sent to one
#
# CUPS' own programs: lpstat lists the printers, lp prints. PostFix and Scope print a note through
# it as the PDF Pandoc makes of it (core/render.py print_markdown), the same one "Print -> PDF"
# lays beside the note.

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Dict, List, Union

# How lpstat begins a printer's line and its place's line, in the languages seen so far.
PRINTER_WORDS = ("printer", "drucker")
PLACE_WORDS = ("Location:", "Ort:")


class PrintError(Exception):
    """The printer did not take it; the message is CUPS' own."""


def printers(run=subprocess.run) -> List[Dict[str, str]]:
    """The printers here: {name, label}, the label their place when they have one. [] without CUPS."""
    try:
        done = run(["lpstat", "-p"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                   check=False)
    except OSError:
        return []
    found, current = [], None
    for line in (done.stdout or "").splitlines():
        parts = line.split()
        if parts and parts[0].lower() in PRINTER_WORDS and len(parts) > 1:
            if current:
                found.append(current)
            current = {"name": parts[1], "label": parts[1]}
        elif current and line.strip().startswith(PLACE_WORDS):
            place = line.split(":", 1)[1].strip()
            if place:
                current["label"] = place
    if current:
        found.append(current)
    return found


def send(pdf: Union[str, Path], printer: str, title: str = "", run=subprocess.run) -> None:
    """Print `pdf` on `printer` (its name, as printers() gives it); the job is called `title`."""
    cmd = ["lp", "-d", printer]
    if title:
        cmd += ["-t", title]
    cmd.append(str(pdf))
    try:
        done = run(cmd, capture_output=True, text=True, check=False)
    except OSError as problem:
        raise PrintError(f"Printing needs CUPS (lp): {problem}") from problem
    if done.returncode != 0:
        raise PrintError((done.stderr or done.stdout or "").strip() or f"{printer} did not take it.")
