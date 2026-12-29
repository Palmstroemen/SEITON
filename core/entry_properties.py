"""The facts of one file or folder that the properties dialog shows, without Qt.

What the file system says (type, size, times, owner, Linux rights), the drive it lies on
(some drives have no Linux rights at all) and the program that opens it by default.
ScopeApi.entry_properties adds what SEITON says (project, tags, ACLs).
"""

from __future__ import annotations

import configparser
import grp
import mimetypes
import os
import pwd
import stat
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional

Run = Callable[[List[str]], str]

# File systems that keep no Linux owner and rights (or only fake ones from mount options):
# a chmod there changes nothing or fails.
NO_LINUX_RIGHTS = frozenset({
    "vfat", "msdos", "fat", "exfat", "ntfs", "ntfs3", "fuseblk",
    "cifs", "smb3", "smbfs", "fuse.gvfsd-fuse",
})

MOUNTINFO = Path("/proc/self/mountinfo")


def run_quietly(args: List[str]) -> str:
    """stdout of a short helper program, "" when it is missing or fails."""
    try:
        done = subprocess.run(args, capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def _unescape(field: str) -> str:
    """mountinfo writes blanks and the like as \\040."""
    out, i = [], 0
    while i < len(field):
        if field[i] == "\\" and field[i + 1:i + 4].isdigit():
            out.append(chr(int(field[i + 1:i + 4], 8)))
            i += 4
        else:
            out.append(field[i])
            i += 1
    return "".join(out)


def mount_of(path: Path, mountinfo: Optional[str] = None) -> Dict[str, str]:
    """{point, type, source} of the mount path lies on (empty strings when unknown)."""
    if mountinfo is None:
        try:
            mountinfo = MOUNTINFO.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return {"point": "", "type": "", "source": ""}
    target = str(Path(path).resolve())
    best = {"point": "", "type": "", "source": ""}
    for line in mountinfo.splitlines():
        left, sep, right = line.partition(" - ")
        fields = left.split()
        tail = right.split()
        if not sep or len(fields) < 5 or not tail:
            continue
        point = _unescape(fields[4])
        inside = target == point or target.startswith(point.rstrip("/") + "/")
        if inside and len(point) >= len(best["point"]):
            best = {"point": point, "type": tail[0], "source": _unescape(tail[1]) if len(tail) > 1 else ""}
    return best


def mount_type(path: Path, mountinfo: Optional[str] = None) -> str:
    """The file system type of the mount path lies on ("" when unknown)."""
    return mount_of(path, mountinfo)["type"]


def has_linux_rights(fs_type: str) -> bool:
    return fs_type not in NO_LINUX_RIGHTS


def mode_text(mode: int) -> str:
    """rwxr-x--- for the nine permission bits."""
    return stat.filemode(mode)[1:10]


def _iso(stamp: float) -> str:
    return datetime.fromtimestamp(stamp, tz=timezone.utc).astimezone().isoformat(timespec="seconds")


def created(path: Path, run: Run = run_quietly) -> str:
    """When path was made (ISO), "" where the file system does not keep it."""
    found = run(["stat", "--format=%W", str(path)])
    try:
        stamp = int(found)
    except ValueError:
        return ""
    return _iso(stamp) if stamp > 0 else ""


def mime_type(path: Path, run: Run = run_quietly) -> str:
    if path.is_dir():
        return "inode/directory"
    found = run(["xdg-mime", "query", "filetype", str(path)])
    if found and "/" in found:
        return found.split(";")[0].strip()
    guessed, _ = mimetypes.guess_type(path.name)
    return guessed or "application/octet-stream"


def _data_dirs() -> List[Path]:
    home = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    rest = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    return [Path(d) for d in [home, *rest.split(":")] if d]


def desktop_name(desktop_id: str, data_dirs: Optional[Iterable[Path]] = None) -> str:
    """The Name= of a .desktop file (the id itself when it cannot be found)."""
    for folder in (data_dirs if data_dirs is not None else _data_dirs()):
        candidate = Path(folder) / "applications" / desktop_id
        if not candidate.is_file():
            continue
        parser = configparser.RawConfigParser(strict=False, interpolation=None)
        try:
            parser.read(candidate, encoding="utf-8")
            return parser.get("Desktop Entry", "Name", fallback=desktop_id)
        except (configparser.Error, OSError):
            continue
    return desktop_id.removesuffix(".desktop")


def default_app(mime: str, run: Run = run_quietly,
                data_dirs: Optional[Iterable[Path]] = None) -> Dict[str, str]:
    """{id, name} of the program that opens mime by default, empty strings for none."""
    found = run(["xdg-mime", "query", "default", mime]) if mime else ""
    desktop_id = found.split(";")[0].strip()
    if not desktop_id:
        return {"id": "", "name": ""}
    return {"id": desktop_id, "name": desktop_name(desktop_id, data_dirs)}


def _user_name(uid: int) -> str:
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return str(uid)


def _group_name(gid: int) -> str:
    try:
        return grp.getgrgid(gid).gr_name
    except KeyError:
        return str(gid)


def facts(path: Path, run: Run = run_quietly, mountinfo: Optional[str] = None) -> Dict[str, object]:
    """What the file system says about path (not following a link at path itself)."""
    info = os.lstat(path)
    is_link = stat.S_ISLNK(info.st_mode)
    is_dir = path.is_dir() and not is_link
    fs_type = mount_type(path.parent if is_link else path, mountinfo)
    mime = "inode/symlink" if is_link else mime_type(path, run)
    return {
        "name": path.name,
        "path": str(path),
        "location": str(path.parent),
        "isDir": is_dir,
        "isLink": is_link,
        "linkTarget": os.readlink(path) if is_link else "",
        "mime": mime,
        "size": 0 if is_dir else int(info.st_size),
        "created": created(path, run),
        "modified": _iso(info.st_mtime),
        "owner": _user_name(info.st_uid),
        "group": _group_name(info.st_gid),
        "isOwner": info.st_uid == os.getuid(),
        "mode": stat.S_IMODE(info.st_mode),
        "modeText": mode_text(info.st_mode),
        "fsType": fs_type,
        "linuxRights": has_linux_rights(fs_type),
        "defaultApp": default_app(mime, run) if not (is_dir or is_link) else {"id": "", "name": ""},
    }


def folder_contents(path: Path, should_continue: Callable[[], bool] = lambda: True) -> Dict[str, object]:
    """{bytes, files, folders, complete} below path. Links are not followed and other file
    systems below it are not entered (like du -x); should_continue can stop the walk."""
    try:
        device = os.lstat(path).st_dev
    except OSError:
        return {"bytes": 0, "files": 0, "folders": 0, "complete": True}
    total = files = folders = 0
    stack = [str(path)]
    seen = 0
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    seen += 1
                    if seen % 256 == 0 and not should_continue():
                        return {"bytes": total, "files": files, "folders": folders, "complete": False}
                    try:
                        info = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if stat.S_ISDIR(info.st_mode):
                        folders += 1
                        if info.st_dev == device:
                            stack.append(entry.path)
                    else:
                        files += 1
                        if stat.S_ISREG(info.st_mode):
                            total += int(info.st_size)
        except OSError:
            continue
    return {"bytes": total, "files": files, "folders": folders, "complete": True}
