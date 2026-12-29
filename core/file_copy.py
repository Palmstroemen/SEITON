"""
Copying and moving files and folders for Scope ("apps/Scope/Designdocument File browser.md",
step 1).

No ACL or project logic beyond what belongs to the bytes: the caller (core.scope_api) decides
what may be read and where may be written, and passes may_read for the parts below a folder.

- Never overwrites: a destination that exists is an error; replacing is the caller's
  business (it moves the old one into the trash first).
- A file is written as a hidden ".<name>.part" next to its place and renamed when complete,
  so a cancel or a crash leaves no half file under the real name.
- Symlinks are copied as links, never followed.
- A copied project leaves behind what belongs to the original: its trash (.seiton/Trash) and
  its time log (0_Admin/Zeitaufwand). This holds for every project root inside the copy.
"""
from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, List, Optional, Tuple

from core.brand import META_DIR

Progress = Callable[[int, int], None]  # (files done, bytes done)

_CHUNK = 1024 * 1024
_COUNTED = re.compile(r"^(?P<stem>.*) \((?P<n>\d+)\)$")


class Cancelled(Exception):
    """The user cancelled; what was complete stays, nothing half."""


@dataclass
class Report:
    files: int = 0
    bytes: int = 0
    left_out: List[Path] = field(default_factory=list)


def _split(name: str, is_dir: bool) -> Tuple[str, str]:
    if is_dir or name.startswith(".") and name.count(".") == 1:
        return name, ""
    stem, dot, ext = name.rpartition(".")
    return (stem, "." + ext) if dot and stem else (name, "")


def free_name(folder: Path, name: str, *, is_dir: bool = False) -> str:
    """name, or "name (2)", "name (3)"… – the first that is free in folder."""
    if not os.path.lexists(folder / name):
        return name
    stem, ext = _split(name, is_dir)
    match = _COUNTED.match(stem)
    base, n = (match["stem"], int(match["n"])) if match else (stem, 1)
    while True:
        n += 1
        candidate = f"{base} ({n}){ext}"
        if not os.path.lexists(folder / candidate):
            return candidate


def copy_name(folder: Path, name: str, *, is_dir: bool = False) -> str:
    """The name of a duplicate in the same folder: "name (copy)", "name (copy 2)"…"""
    stem, ext = _split(name, is_dir)
    candidate = f"{stem} (copy){ext}"
    n = 1
    while os.path.lexists(folder / candidate):
        n += 1
        candidate = f"{stem} (copy {n}){ext}"
    return candidate


def _project_root(folder: Path) -> bool:
    return (folder / META_DIR / "Project.md").is_file()


def _left_behind(folder: Path) -> set:
    """What a project root keeps for itself when copied."""
    if not _project_root(folder):
        return set()
    return {folder / META_DIR / "Trash", folder / "0_Admin" / "Zeitaufwand"}


def _walk(source: Path, may_read, report: Optional[Report], skip: frozenset = frozenset()):
    """(path, is_dir) of everything a copy of source writes, parents first."""
    if source in skip:
        return
    if not may_read(source):
        if report is not None:
            report.left_out.append(source)
        return
    if source.is_dir() and not source.is_symlink():
        yield source, True
        below = skip | _left_behind(source)
        for child in sorted(source.iterdir(), key=lambda p: p.name):
            yield from _walk(child, may_read, report, below)
    else:
        yield source, False


def _size(path: Path) -> int:
    try:
        return 0 if path.is_symlink() else path.stat().st_size
    except OSError:
        return 0


def measure(sources: Iterable[Path], may_read: Callable[[Path], bool] = lambda p: True) -> Tuple[int, int]:
    """(files, bytes) a copy of sources will write: for the progress bar."""
    files = size = 0
    for source in sources:
        for path, is_dir in _walk(Path(source), may_read, None):
            if not is_dir:
                files += 1
                size += _size(path)
    return files, size


def _copy_file(src: Path, dst: Path, report: Report, progress, cancelled, chunk: int) -> None:
    if src.is_symlink():
        os.symlink(os.readlink(src), dst)
    else:
        part = dst.with_name(f".{dst.name}.part")
        try:
            with open(src, "rb") as reader, open(part, "xb") as writer:
                while True:
                    if cancelled():
                        raise Cancelled()
                    block = reader.read(chunk)
                    if not block:
                        break
                    writer.write(block)
                    report.bytes += len(block)
                    if progress:
                        progress(report.files, report.bytes)
            shutil.copystat(src, part)
            os.rename(part, dst)
        except BaseException:
            try:
                part.unlink()
            except OSError:
                pass
            raise
    report.files += 1
    if progress:
        progress(report.files, report.bytes)


def copy_entry(source: Path, destination: Path, *, may_read: Callable[[Path], bool] = lambda p: True,
               progress: Optional[Progress] = None, cancelled: Callable[[], bool] = lambda: False,
               chunk: int = _CHUNK, report: Optional[Report] = None) -> Report:
    """Copy source (file, link or folder) to destination, which must not exist."""
    source, destination = Path(source), Path(destination)
    report = report if report is not None else Report()
    if os.path.lexists(destination):
        raise FileExistsError(str(destination))
    if source.is_dir() and not source.is_symlink() and _inside(destination, source):
        raise ValueError("cannot copy a folder into itself")
    folders: List[Tuple[Path, Path]] = []
    for path, is_dir in _walk(source, may_read, report):
        target = destination / path.relative_to(source) if path != source else destination
        if cancelled():
            raise Cancelled()
        if is_dir:
            target.mkdir()
            folders.append((path, target))
        else:
            _copy_file(path, target, report, progress, cancelled, chunk)
    for path, target in reversed(folders):  # times last: writing inside changes them
        try:
            shutil.copystat(path, target)
        except OSError:
            pass
    return report


def _inside(path: Path, folder: Path) -> bool:
    """Whether path is folder or below it (both resolved)."""
    try:
        Path(path).resolve().relative_to(Path(folder).resolve())
        return True
    except ValueError:
        return False


def _same_device(a: Path, b: Path) -> bool:
    try:
        return a.stat().st_dev == b.stat().st_dev
    except OSError:
        return False


def move_entry(source: Path, destination: Path, *, progress: Optional[Progress] = None,
               cancelled: Callable[[], bool] = lambda: False, report: Optional[Report] = None) -> Report:
    """
    Move source to destination (must not exist). On the same file system a rename; across file
    systems a copy (with progress and cancel) and then the source removed. A cancelled move
    removes what it copied and keeps the source as it was.
    """
    source, destination = Path(source), Path(destination)
    report = report if report is not None else Report()
    if os.path.lexists(destination):
        raise FileExistsError(str(destination))
    if _same_device(source, destination.parent):
        os.rename(source, destination)
        report.files += 1
        if progress:
            progress(report.files, report.bytes)
        return report
    try:
        copy_entry(source, destination, progress=progress, cancelled=cancelled, report=report)
    except BaseException:
        if destination.is_dir() and not destination.is_symlink():
            shutil.rmtree(destination, ignore_errors=True)
        elif os.path.lexists(destination):
            destination.unlink()
        raise
    if source.is_dir() and not source.is_symlink():
        shutil.rmtree(source)
    else:
        source.unlink()
    return report
