"""Which programs open a kind of file, and which of them by default: the freedesktop lists every
file browser shares (Nemo, Nautilus, Dolphin, xdg-open), read and written the same way.

- Programs: the .desktop files in $XDG_DATA_HOME/applications and $XDG_DATA_DIRS/applications
  (the first one of an id wins), with the kinds they open in MimeType=.
- Associations: mimeapps.list in $XDG_CONFIG_HOME, $XDG_CONFIG_DIRS and the applications
  folders (Added Associations add a program, Removed Associations take it away).
- The default: what `xdg-mime query default` says; set with `xdg-mime default`, which writes
  ~/.config/mimeapps.list as the file browsers do.
- Related kinds: text/markdown is also text/plain (the mime database's subclasses), so text
  editors are offered too, after the programs made for the kind itself.
"""

from __future__ import annotations

import configparser
import os
import shlex
import shutil
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from core.entry_properties import Run, run_quietly

SECTION = "Desktop Entry"


def data_dirs() -> List[Path]:
    home = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    rest = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    return [Path(d) for d in [home, *rest.split(":")] if d]


def config_dirs() -> List[Path]:
    home = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    rest = os.environ.get("XDG_CONFIG_DIRS") or "/etc/xdg"
    return [Path(d) for d in [home, *rest.split(":")] if d]


def _languages() -> List[str]:
    lang = (os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or "")
    lang = lang.split(".")[0].split("@")[0]
    return [lang, lang.split("_")[0]] if lang and lang not in ("C", "POSIX") else []


def _read(path: Path) -> Optional[configparser.RawConfigParser]:
    parser = configparser.RawConfigParser(strict=False, interpolation=None, delimiters=("=",))
    parser.optionxform = str  # keys are case-sensitive (Name[de])
    try:
        parser.read(path, encoding="utf-8")
    except (configparser.Error, OSError, UnicodeDecodeError):
        return None
    return parser


def _list(value: str) -> List[str]:
    return [part.strip() for part in value.split(";") if part.strip()]


def desktop_entries(dirs: Optional[Iterable[Path]] = None) -> Dict[str, Dict[str, object]]:
    """id -> {id, name, icon, exec, mimes, file, noDisplay, terminal}; hidden entries and those without Exec left out."""
    found: Dict[str, Dict[str, object]] = {}
    seen = set()
    for base in (dirs if dirs is not None else data_dirs()):
        folder = Path(base) / "applications"
        if not folder.is_dir():
            continue
        for file in sorted(folder.rglob("*.desktop")):
            desktop_id = str(file.relative_to(folder)).replace("/", "-")
            if desktop_id in seen:
                continue
            seen.add(desktop_id)  # an earlier folder's entry wins, also a hidden one
            parser = _read(file)
            if parser is None or not parser.has_section(SECTION):
                continue
            entry = parser[SECTION]
            if entry.get("Type", "Application") != "Application" or entry.get("Hidden", "") == "true":
                continue
            if not entry.get("Exec"):
                continue
            name = next((entry[f"Name[{lang}]"] for lang in _languages() if f"Name[{lang}]" in entry),
                        entry.get("Name", desktop_id))
            found[desktop_id] = {
                "id": desktop_id, "name": name, "icon": entry.get("Icon", ""),
                "exec": entry.get("Exec", ""), "mimes": _list(entry.get("MimeType", "")),
                "file": str(file),
                "noDisplay": entry.get("NoDisplay", "") == "true",
                "terminal": entry.get("Terminal", "") == "true",
            }
    return found


def _mimeapps_files(configs: Iterable[Path], datas: Iterable[Path]) -> List[Path]:
    return ([Path(c) / "mimeapps.list" for c in configs]
            + [Path(d) / "applications" / "mimeapps.list" for d in datas])


def associations(configs: Optional[Iterable[Path]] = None,
                 datas: Optional[Iterable[Path]] = None) -> Dict[str, Dict[str, List[str]]]:
    """{"added": {mime: [ids]}, "removed": {mime: [ids]}} from all mimeapps.list."""
    added: Dict[str, List[str]] = {}
    removed: Dict[str, List[str]] = {}
    files = _mimeapps_files(configs if configs is not None else config_dirs(),
                            datas if datas is not None else data_dirs())
    for file in files:
        if not file.is_file():
            continue
        parser = _read(file)
        if parser is None:
            continue
        for section, into in (("Added Associations", added), ("Removed Associations", removed)):
            if parser.has_section(section):
                for mime, value in parser[section].items():
                    for app in _list(value):
                        if app not in into.setdefault(mime, []):
                            into[mime].append(app)
    return {"added": added, "removed": removed}


def parents(mime: str, dirs: Optional[Iterable[Path]] = None) -> List[str]:
    """The kinds mime is a subclass of, nearest first (text/markdown -> text/plain)."""
    links: Dict[str, List[str]] = {}
    for base in (dirs if dirs is not None else data_dirs()):
        try:
            text = (Path(base) / "mime" / "subclasses").read_text(encoding="utf-8")
        except OSError:
            continue
        for line in text.splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1] not in links.setdefault(parts[0], []):
                links[parts[0]].append(parts[1])
    out: List[str] = []
    todo = list(links.get(mime, []))
    if mime.startswith("text/") and mime != "text/plain":
        todo.append("text/plain")
    while todo:
        kind = todo.pop(0)
        if kind in out or kind == mime or kind == "application/octet-stream":
            continue
        out.append(kind)
        todo.extend(links.get(kind, []))
    return out


def apps_for(mime: str, run: Run = run_quietly, dirs: Optional[Iterable[Path]] = None,
             configs: Optional[Iterable[Path]] = None) -> List[Dict[str, object]]:
    """The programs for mime: the default first, then those made for mime, then those for a
    related kind (fits "related"), each by name. {id, name, icon, isDefault, fits}."""
    dirs = list(dirs) if dirs is not None else data_dirs()
    entries = desktop_entries(dirs)
    assoc = associations(configs, dirs)
    default = run(["xdg-mime", "query", "default", mime]).split(";")[0].strip() if mime else ""

    def for_kind(kind: str) -> List[str]:
        removed = set(assoc["removed"].get(kind, []))
        ids = [i for i in assoc["added"].get(kind, []) if i in entries]
        ids += [i for i, e in entries.items() if kind in e["mimes"] and i not in ids]
        return [i for i in ids if i not in removed]

    out: List[Dict[str, object]] = []
    placed = set()
    groups = [("exact", for_kind(mime))] + [("related", for_kind(k)) for k in parents(mime, dirs)]
    for fits, ids in groups:
        for desktop_id in sorted(ids, key=lambda i: str(entries[i]["name"]).lower()):
            if desktop_id in placed:
                continue
            placed.add(desktop_id)
            entry = entries[desktop_id]
            # NoDisplay: parts of other programs (Okular's per-kind entries); the app choosers
            # of the file browsers leave them out too, unless it is the default or added.
            if entry["noDisplay"] and desktop_id != default and desktop_id not in assoc["added"].get(mime, []):
                continue
            out.append({"id": desktop_id, "name": entry["name"], "icon": entry["icon"],
                        "isDefault": desktop_id == default, "fits": fits})
    out.sort(key=lambda app: not app["isDefault"])  # stable: the rest keeps its order
    return out


def command_for(entry: Dict[str, object], path: Path) -> List[str]:
    """The program's Exec line for one file (desktop entry spec): %f/%F the path, %u/%U its
    file URI, %i the icon, %c the name, %k the .desktop file; the path appended when Exec
    names no file at all."""
    try:
        words = shlex.split(str(entry["exec"]))
    except ValueError:
        return []
    argv: List[str] = []
    placed = False
    for word in words:
        if word in ("%f", "%F"):
            argv.append(str(path))
            placed = True
        elif word in ("%u", "%U"):
            argv.append(path.as_uri())
            placed = True
        elif word == "%i":
            if entry.get("icon"):
                argv += ["--icon", str(entry["icon"])]
        elif word in ("%d", "%D", "%n", "%N", "%v", "%m"):
            continue  # deprecated codes: dropped
        else:
            word = (word.replace("%c", str(entry.get("name", "")))
                        .replace("%k", str(entry.get("file", "")))
                        .replace("%%", "%"))
            argv.append(word)
    if not placed and argv:
        argv.append(str(path))
    if argv and entry.get("terminal"):
        terminal = shutil.which("x-terminal-emulator") or shutil.which("gnome-terminal")
        if not terminal:
            return []
        argv = [terminal, "--", *argv] if terminal.endswith("gnome-terminal") else [terminal, "-e", *argv]
    return argv


def set_default(mime: str, desktop_id: str, run: Run = run_quietly) -> bool:
    """Make desktop_id the default for mime (xdg-mime writes ~/.config/mimeapps.list) and
    check that it took."""
    if not mime or not desktop_id.endswith(".desktop"):
        return False
    run(["xdg-mime", "default", desktop_id, mime])
    return run(["xdg-mime", "query", "default", mime]).split(";")[0].strip() == desktop_id
