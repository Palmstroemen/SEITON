#!/usr/bin/env python3
"""SEITON's installer, for one user, from this git folder (install.sh starts it).

    ./install.sh                 install or update (after git pull: the same again)
    ./install.sh --suntree       also SunTree at login (Ctrl+Alt+Space)
    ./install.sh --no-thumbnailer   without Markdown previews in the file browsers
    ./install.sh --headline      also the Headline at login (the line at the top edge)
    ./install.sh --clock         also the time tracking at login (its clock)
    ./install.sh --render        also Pandoc and LaTeX: Markdown as PDF, Word, slides
    ./install.sh --yes           ask nothing: system packages yes, extras only as given
    ./install.sh --dev           development mode: this repository installed editable (pip -e)
    ./install.sh --back          the version installed before this one, again
    ./install.sh --uninstall     take away what it wrote; settings and templates stay

What it does:
0. A version: SEITON's package (setup.cfg) is built from the committed code (never the working
   tree, without tests) into ~/.local/share/seiton/app/<version>/, its entry points in its bin,
   and put in force through the link app/current; the last three stay, and any a program still
   runs from. Running programs of the old version are named; the clock and the Headline are
   restarted when asked
   (docs/Designdokument.md, "Installation: where SEITON lives").
1. System packages through the distribution's package manager (apt, dnf, zypper, pacman):
   libfuse 2 for the lens, Qt's xcb-cursor, pdftoppm, xdg-utils. Only the missing ones, after
   asking, with sudo.
2. Python packages in a venv of SEITON's own (~/.local/share/seiton/venv): newer distributions
   refuse pip in the system (PEP 668), and SEITON keeps its own Qt version.
3. Launchers in ~/.local/bin (seiton with its commands, seiton-postfix), the icon, the menu entry,
   the emblems.
4. The templates to ~/.seiton/Templates; a template one has already is kept.
5. The Headline: its launcher, a menu entry that opens its panel (to pin to a taskbar), on
   Cinnamon its applet; on request the Headline at login.
6. Markdown previews in the file browsers. Where these start thumbnailers in a sandbox without the
   home folder (GNOME, Cinnamon since 6.8), they go to /usr/local, after asking, with sudo.
   On request SunTree at login.
7. On request what `seiton render` needs (a Markdown file as PDF, Word, slides): Pandoc and a
   LaTeX with lualatex, through the package manager; reveal.js for slides without network, from
   npm, checked. A Pandoc too old (Mint 21.3 ships 2.9) is said, with where to get a new one.

Everything written outside the venv is listed in ~/.local/share/seiton/installed.txt; uninstalling
takes exactly that, the venv, SunTree's login entry and the previews in /usr/local.

Standard library only: it runs before the venv exists.
"""

from __future__ import annotations

import argparse
import dataclasses
import glob
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Mapping, Optional, Set, Tuple

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from core.brand import CONFIG_DIR, META_DIR, NAME, file_name  # noqa: E402
from core.installed import VERSION_FILE  # noqa: E402  (a version's name and commit)

APP_ID = CONFIG_DIR  # seiton: the menu entry, the icon, the main launcher

# What SEITON needs from the system, per package manager.
# GIO for the system's Python with GTK's password dialog: Scope's drives (core/drives_gio_helper.py).
PACKAGES = {
    "apt": ["python3-venv", "fuse3", "libfuse2", "libxcb-cursor0", "poppler-utils", "xdg-utils",
            "bubblewrap", "python3-gi", "gir1.2-gtk-3.0"],
    "dnf": ["python3", "fuse", "fuse-libs", "xcb-util-cursor", "poppler-utils", "xdg-utils", "bubblewrap",
            "python3-gobject", "gtk3"],
    "zypper": ["python3", "fuse", "libfuse2", "libxcb-cursor0", "poppler-tools", "xdg-utils", "bubblewrap",
               "python3-gobject", "typelib-1_0-Gtk-3_0"],
    "pacman": ["python", "fuse2", "xcb-util-cursor", "poppler", "xdg-utils", "bubblewrap",
               "python-gobject", "gtk3"],
}
# What seiton render needs (core/render.py): Pandoc, and a LaTeX that sets Pandoc's PDF (the
# recommended packages hold xcolor and the like; lualatex sets the characters pdflatex does not
# know, core/render.py falls back to it). Typst would do instead, but no distribution of these
# ships it yet. Some hundred MB: only on request.
RENDER_PACKAGES = {
    "apt": ["pandoc", "texlive-latex-recommended", "texlive-luatex"],
    "dnf": ["pandoc", "texlive-collection-latexrecommended", "texlive-collection-luatex"],
    "zypper": ["pandoc", "texlive-collection-latexrecommended", "texlive-collection-luatex"],
    "pacman": ["pandoc-cli", "texlive-latexrecommended", "texlive-luatex"],
}
# The previews in a sandboxed file browser run with the system's Python: its Pillow.
PILLOW = {"apt": "python3-pil", "dnf": "python3-pillow", "zypper": "python3-Pillow", "pacman": "python-pillow"}
SYSTEM_PYTHON = "/usr/bin/python3"
# File browser -> the library that starts its thumbnailers. Newer ones start them in a sandbox
# (bubblewrap) that shows /usr but not the home folder: GNOME's, Cinnamon's since 6.8 (Mint 27).
PREVIEW_LIBRARIES = {"nemo": "libcinnamon-desktop.so*", "nautilus": "libgnome-desktop-[34].so*"}
LIBRARY_FOLDERS = ("/usr/lib", "/usr/lib64", "/usr/lib/*-linux-gnu*")
# reveal.js, the slides' program, carried inside every slide deck so it shows without network
# (core/render.py). Pandoc 3.14 and newer want 6, older ones (Ubuntu 24.04's 3.1) 5: both, from
# npm, each checked against the checksum npm publishes. MIT licence, some 2.4 MB each.
REVEAL_VERSIONS = {
    "5.1.0": "sha512-KDt7m0+xwKV6nAZt4CNPVFBf42sTKRQapg0bGGKB5PKO5XvChnMfwlZkybydHiQJ7p5+6LbHKRGrhXODdoNIaA==",
    "6.0.2": "sha512-JYIg5D9aoxoaLeb84O+OvAwsKWdIavVgEDScxtYEXFCT6t6TQrhNtSgogcjdCpdLsWglhJn3zyE3fUOwiH5KEg==",
}
REVEAL_URL = "https://registry.npmjs.org/reveal.js/-/reveal.js-{version}.tgz"
# The program that tells the manager, the query whether a package is there, the install command.
FINDS = (("apt-get", "apt"), ("dnf", "dnf"), ("zypper", "zypper"), ("pacman", "pacman"))
QUERY = {"apt": ["dpkg", "-s"], "dnf": ["rpm", "-q"], "zypper": ["rpm", "-q"], "pacman": ["pacman", "-Q"]}
INSTALL = {
    "apt": ["sudo", "apt-get", "install", "-y"],
    "dnf": ["sudo", "dnf", "install", "-y"],
    "zypper": ["sudo", "zypper", "--non-interactive", "install"],
    "pacman": ["sudo", "pacman", "-S", "--needed", "--noconfirm"],
}
# The Headline (apps/Scope/Designdocument Headline.md): its launcher, and its applet in Cinnamon.
HEADLINE = file_name("headline")
HEADLINE_APPLET = "seiton-headline@seiton"

# The installed versions (docs/Designdokument.md, "Installation: where SEITON lives", stage 1):
# what of the repository a version holds, what never goes along, how many stay.
APP_PARTS = ("apps", "assets", "cli", "core", "daemon", "examples", "installer", "scripts", "templates")
LEFT_BEHIND = ("tests", "__pycache__")  # folder names never copied
KEEP_VERSIONS = 3
# Stage 2: a version is SEITON's package (setup.cfg) built from the commit into its folder; these
# files of the repository make it one. DIST is the package's name there.
PACKAGE_FILES = ("pyproject.toml", "setup.cfg", "MANIFEST.in")
DIST = CONFIG_DIR
# The path file in the venv that puts the version in force (app/current) on Python's path:
# the entry points in app/<version>/bin import cli.entry from there.
VERSION_PATH = f"{CONFIG_DIR}-app.pth"
# program -> its entry point (setup.cfg, console_scripts; cli/entry.py)
ENTRY_POINTS = {APP_ID: APP_ID, "headline": file_name("headline"), "time": file_name("time"),
                "clock": file_name("clock"), "postfix": file_name("postfix")}
CURRENT = "current"  # the link to the version in force; the launchers go through it
HISTORY = "versions.txt"  # the versions in the order they were put in force

Run = Callable[..., int]
Ask = Callable[[str], bool]
Which = Callable[[str], Optional[str]]
Git = Callable[..., Optional[str]]
Build = Callable[[Path, Path, Path], None]  # (python, source, target)


@dataclass(frozen=True)
class Places:
    repo: Path
    home: Path
    data: Path  # XDG_DATA_HOME
    config: Path  # SEITON's settings folder, below XDG_CONFIG_HOME
    # Where the programs run from: the installed version's link (app/current), None in the
    # development mode - then the repository itself (docs/Designdokument.md, "Installation").
    code: Optional[Path] = None
    cache: Optional[Path] = None  # XDG_CACHE_HOME
    system: Path = Path("/usr/local")  # for the previews of sandboxed file browsers

    @classmethod
    def from_env(cls, repo: Path = REPO, env: Mapping[str, str] = os.environ) -> "Places":
        home = Path(env.get("HOME") or Path.home())
        data = Path(env.get("XDG_DATA_HOME") or home / ".local" / "share")
        config = Path(env.get("XDG_CONFIG_HOME") or home / ".config") / CONFIG_DIR
        cache = Path(env.get("XDG_CACHE_HOME") or home / ".cache")
        return cls(Path(repo), home, data, config, cache=cache)

    @property
    def own(self) -> Path:
        return self.data / CONFIG_DIR

    @property
    def venv(self) -> Path:
        return self.own / "venv"

    @property
    def python(self) -> Path:
        return self.venv / "bin" / "python"

    @property
    def site_packages(self) -> Path:
        found = sorted((self.venv / "lib").glob("python3*/site-packages"))
        if found:
            return found[-1]
        return self.venv / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages"

    @property
    def runs_from(self) -> Path:
        """The folder the launchers, the previews and the templates take the code from."""
        return self.code if self.code is not None else self.repo

    @property
    def versions(self) -> Path:
        """The installed versions, one folder each, and the link current to the one in force."""
        return self.own / "app"

    @property
    def current(self) -> Path:
        return self.versions / CURRENT

    @property
    def manifest(self) -> Path:
        return self.own / "installed.txt"

    @property
    def bin(self) -> Path:
        return self.home / ".local" / "bin"

    @property
    def applications(self) -> Path:
        return self.data / "applications"

    @property
    def hicolor(self) -> Path:
        return self.data / "icons" / "hicolor"

    @property
    def templates(self) -> Path:
        return self.home / META_DIR / "Templates"


@dataclass(frozen=True)
class Options:
    suntree: bool = False
    thumbnailer: bool = True  # Markdown previews in the file browsers
    headline: bool = False  # the Headline at login
    clock: bool = False  # the time tracking's clock at login
    render: bool = False  # Pandoc and LaTeX for seiton render
    system_packages: bool = True
    dev: bool = False  # the repository installed editable (pip install -e), no version is laid down


def run_command(command: List, quiet: bool = False) -> int:
    out = subprocess.DEVNULL if quiet else None
    try:
        return subprocess.run([str(c) for c in command], stdout=out, stderr=out, check=False).returncode
    except FileNotFoundError:
        return 127


def ask_user(question: str) -> bool:
    try:
        return input(f"{question} [y/N] ").strip().lower() in {"y", "yes", "j", "ja"}
    except EOFError:
        return False


def package_manager(which: Which = shutil.which) -> Optional[str]:
    for program, manager in FINDS:
        if which(program):
            return manager
    return None


# Packages that went under another name in newer releases: either one counts
# (Ubuntu 24.04, Mint 22, Debian 13 call libfuse2 libfuse2t64; I12).
SAME_AS = {"libfuse2": ("libfuse2t64",)}


def missing_packages(manager: str, run: Run, packages: Optional[Mapping[str, List[str]]] = None) -> List[str]:
    def there(package: str) -> bool:
        return any(run([*QUERY[manager], name], quiet=True) == 0 for name in (package, *SAME_AS.get(package, ())))
    return [p for p in (packages or PACKAGES)[manager] if not there(p)]


def render_missing(manager: str, run: Run) -> List[str]:
    """What seiton render still lacks from the system."""
    return missing_packages(manager, run, RENDER_PACKAGES)


def pandoc_problem() -> str:
    """What is wrong with the Pandoc here (none, too old), or "" when it serves."""
    from core.render import RenderError, find_pandoc  # standard library only
    try:
        find_pandoc()
    except RenderError as problem:
        return str(problem)
    return ""


class Written:
    """What the installer writes outside the venv, for the manifest."""

    def __init__(self) -> None:
        self.paths: List[Path] = []

    def text(self, path: Path, content: str, executable: bool = False) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        if executable:
            path.chmod(0o755)
        self.paths.append(path)

    def copy(self, source: Path, target: Path, keep: bool = False) -> None:
        """keep: one already there stays (a program has made it its own since)."""
        target.parent.mkdir(parents=True, exist_ok=True)
        if not (keep and target.is_file()):
            shutil.copyfile(source, target)
        self.paths.append(target)


def _quoted(path: Path) -> str:
    text = str(path)
    # Security: launchers and desktop entries are run; refuse what plain quoting cannot hold.
    if any(c in text for c in '"`$\\\n'):
        raise ValueError(f"not a plain path: {text!r}")
    return f'"{text}"'


def _launcher(places: Places, program: str) -> str:
    """A launcher in ~/.local/bin: the program's entry point, of the version in force
    (app/current/bin) or, in the development mode, of the venv (pip install -e). The link is
    followed first: the running program then names its version, and prune leaves that one."""
    head = f'#!/bin/sh\n# {NAME} (installer/seiton_install.py)\n'
    if places.code is None:
        return head + f'exec {_quoted(places.venv / "bin" / ENTRY_POINTS[program])} "$@"\n'
    return (head + f'app={_quoted(places.code)}\n'
            'app=$(cd "$app" && pwd -P) || exit 1\n'
            f'exec "$app/bin/{ENTRY_POINTS[program]}" "$@"\n')


# --- the installed versions -------------------------------------------------------------------

def git_output(repo: Path, *args: str) -> Optional[str]:
    """What git says in repo (stripped), None when it fails or there is no git."""
    try:
        done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=False)
    except FileNotFoundError:
        return None
    return done.stdout.strip() if done.returncode == 0 else None


@dataclass(frozen=True)
class Version:
    name: str  # the tag, else the commit's day and its short id: 2026-12-27-aa0ec41
    commit: str  # the full commit, "" when the repository is no git folder
    dirty: bool = False  # the working tree holds changes to what a version holds: they stay behind


def version_of(repo: Path, git: Git = git_output) -> Version:
    """The version a copy of repo's HEAD would be. Without git (a downloaded folder): its day."""
    commit = git(repo, "rev-parse", "HEAD")
    if not commit:
        from datetime import date
        return Version(name=f"{date.today().isoformat()}-unversioned", commit="")
    tag = git(repo, "describe", "--tags", "--exact-match", "HEAD")
    day = git(repo, "show", "-s", "--format=%cs", "HEAD") or "0000-00-00"
    name = tag if tag and _plain_name(tag) else f"{day}-{commit[:7]}"
    dirty = bool(git(repo, "status", "--porcelain", "--", *APP_PARTS, *PACKAGE_FILES))
    return Version(name=name, commit=commit, dirty=dirty)


def _plain_name(name: str) -> bool:
    # Security: a version names a folder; nothing that leaves it or hides it.
    return bool(name) and "/" not in name and "\\" not in name and not name.startswith(".") and name != CURRENT


def _left_behind(path: str) -> bool:
    return any(part in LEFT_BEHIND for part in Path(path).parts)


def pip_build(python: Path, source: Path, target: Path) -> None:
    """SEITON's package built from source into target (pip install --target): the modules, what
    MANIFEST.in carries along, the entry points in target/bin. Nothing is fetched: the packages
    it needs are in the venv already, and it builds with the venv's setuptools."""
    done = subprocess.run([str(python), "-m", "pip", "install", "--quiet", "--no-deps", "--no-build-isolation",
                           "--no-cache-dir", "--target", str(target), str(source)],
                          capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise SystemExit(f"Building {NAME}'s package failed:\n{(done.stderr or done.stdout).strip()}")


def lay_down(places: Places, version: Version, git: Git = git_output, build: Optional[Build] = None) -> Path:
    """The version's folder below places.versions: the package built from the committed code
    of APP_PARTS, never the working tree, without the tests. Made beside it and renamed, so it
    is whole or not there; one already there (the same commit installed again) is kept."""
    import io
    import json
    import tarfile
    if not _plain_name(version.name):
        raise ValueError(f"not a version name: {version.name!r}")
    folder = places.versions / version.name
    if (folder / VERSION_FILE).is_file():
        return folder
    staging = places.versions / f".{version.name}.new"
    source = places.versions / f".{version.name}.source"
    for scratch in (staging, source):
        shutil.rmtree(scratch, ignore_errors=True)
    source.mkdir(parents=True)
    try:
        if version.commit:
            present = set((git(places.repo, "ls-tree", "--name-only", version.commit) or "").splitlines())
            missing = [name for name in PACKAGE_FILES if name not in present]
            if missing:
                raise SystemExit(f"Version {version.name} is no package yet (it has no {', '.join(missing)}); "
                                 f"install a later commit, or ./install.sh --dev.")
            parts = [part for part in (*APP_PARTS, *PACKAGE_FILES) if part in present]
            done = subprocess.run(["git", "-C", str(places.repo), "archive", "--format=tar", version.commit,
                                   "--", *parts], capture_output=True, check=False)
            if done.returncode != 0:
                raise SystemExit(f"Could not take version {version.name} from git: {done.stderr.decode().strip()}")
            with tarfile.open(fileobj=io.BytesIO(done.stdout), mode="r:") as tar:
                for member in tar.getmembers():
                    name = Path(member.name)
                    # Security: only plain files and folders that stay inside the version.
                    if name.is_absolute() or ".." in name.parts or not (member.isfile() or member.isdir()):
                        continue
                    if _left_behind(member.name):
                        continue
                    target = source / name
                    if member.isdir():
                        target.mkdir(parents=True, exist_ok=True)
                        continue
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(tar.extractfile(member).read())
                    if member.mode & 0o111:
                        target.chmod(0o755)
        else:
            for part in APP_PARTS:
                if (places.repo / part).is_dir():
                    shutil.copytree(places.repo / part, source / part, symlinks=False,
                                    ignore=shutil.ignore_patterns(*LEFT_BEHIND))
            for name in PACKAGE_FILES:
                if (places.repo / name).is_file():
                    shutil.copy2(places.repo / name, source / name)
        (build or pip_build)(places.python, source, staging)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(source, ignore_errors=True)
    (staging / VERSION_FILE).write_text(json.dumps({"version": version.name, "commit": version.commit}) + "\n",
                                        encoding="utf-8")
    shutil.rmtree(folder, ignore_errors=True)
    staging.rename(folder)
    return folder


def compile_version(places: Places, folder: Path, run: Run) -> None:
    """Python's compiled files laid down with the version: no program writes into it later
    (the clock sees it read-only in its sandbox)."""
    run([str(places.python), "-m", "compileall", "-q", str(folder)], quiet=True)


def history(places: Places) -> List[str]:
    path = places.versions / HISTORY
    if not path.is_file():
        return []
    return [line for line in path.read_text(encoding="utf-8").splitlines() if line]


def current_version(places: Places) -> Optional[str]:
    """The version in force, None when none is (never installed, or the development mode)."""
    try:
        return os.readlink(places.current)
    except OSError:
        return None


def switch_to(places: Places, name: str) -> None:
    """Put a version in force: the link current points to it, swapped in at once, so a program
    started meanwhile sees the old version or the new, never half of one."""
    if not (places.versions / name / VERSION_FILE).is_file():
        raise SystemExit(f"No installed version {name}.")
    link = places.versions / f".{CURRENT}.new"
    if link.is_symlink() or link.exists():
        link.unlink()
    link.symlink_to(name)  # relative: the folder may move with XDG_DATA_HOME
    os.replace(link, places.current)
    order = [entry for entry in history(places) if entry != name] + [name]
    (places.versions / HISTORY).write_text("".join(f"{entry}\n" for entry in order), encoding="utf-8")
    prune(places)


def versions_in_use(places: Places, proc: Path = Path("/proc")) -> Set[str]:
    """The versions a running process of this user was started from: named in its command line
    (the launchers follow the link current) or its working folder (the daemons)."""
    roots = {f"{places.versions}/", f"{os.path.realpath(places.versions)}/"}
    used = set()
    for entry in proc.iterdir() if proc.is_dir() else ():
        if not entry.name.isdigit():
            continue
        try:
            if entry.stat().st_uid != os.getuid():
                continue
            named = [os.fsdecode(arg) for arg in (entry / "cmdline").read_bytes().split(b"\0")]
        except OSError:  # ended meanwhile
            continue
        try:
            named.append(os.readlink(entry / "cwd"))
        except OSError:
            pass
        used |= {path[len(root):].split("/")[0] for path in named for root in roots if path.startswith(root)}
    return used


def prune(places: Places, proc: Path = Path("/proc")) -> None:
    """Of the versions put in force, the last KEEP_VERSIONS stay (and the one in force), and those
    a program still runs from: it reads files of its version later on - the Headline its colours
    at light / dark (2026-12-29). They go at a later install, once nothing runs from them."""
    order = history(places)
    keep = set(order[-KEEP_VERSIONS:]) | {current_version(places)} | versions_in_use(places, proc)
    for name in order:
        if name not in keep:
            shutil.rmtree(places.versions / name, ignore_errors=True)
    left = [name for name in order if name in keep]
    (places.versions / HISTORY).write_text("".join(f"{entry}\n" for entry in left), encoding="utf-8")


def previous_version(places: Places) -> Optional[str]:
    """The version put in force before the one in force, if it is still there."""
    now = current_version(places)
    order = [name for name in history(places) if (places.versions / name / VERSION_FILE).is_file()]
    if now not in order:
        return order[-1] if order else None
    index = order.index(now)
    return order[index - 1] if index > 0 else None


def system_packages(places: Places, options: Options, run: Run, ask: Ask, which: Which) -> None:
    if not options.system_packages:
        return
    manager = package_manager(which)
    if manager is None:
        print(f"No known package manager. {NAME} needs: libfuse 2, xcb-cursor, poppler (pdftoppm), xdg-utils, bubblewrap, python3 venv.")
        return
    missing = missing_packages(manager, run)
    if not missing:
        return
    command = [*INSTALL[manager], *missing]
    if ask(f"Missing system packages: {' '.join(missing)}\nInstall them now? ({' '.join(command)})"):
        if run(command) != 0:
            print("Installing the system packages failed; continuing, some parts may not work.")
    else:
        print(f"Not installed. Later: {' '.join(command)}")


def fetch_url(url: str) -> bytes:
    import urllib.request
    with urllib.request.urlopen(url, timeout=60) as answer:  # noqa: S310 - a fixed https URL
        return answer.read()


def reveal_js(places: Places, fetch: Optional[Callable[[str], bytes]] = None) -> None:
    """reveal.js into ~/.local/share/seiton/reveal.js/<version>, each version once."""
    fetch = fetch or fetch_url
    import base64
    import hashlib
    import io
    import tarfile
    home = places.own / "reveal.js"
    for version, integrity in REVEAL_VERSIONS.items():
        folder = home / version
        if (folder / "dist" / "reveal.js").is_file():
            continue
        try:
            raw = fetch(REVEAL_URL.format(version=version))
        except OSError as problem:
            print(f"reveal.js {version} could not be fetched ({problem}); slides need network while built.")
            continue
        # Security: what was fetched must be what npm published, byte for byte.
        if "sha512-" + base64.b64encode(hashlib.sha512(raw).digest()).decode() != integrity:
            print(f"reveal.js {version} does not match its checksum: not laid down.")
            continue
        try:
            with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tar:
                members = []
                for member in tar.getmembers():
                    name = Path(member.name)
                    # Security: only plain files and folders below package/, nothing that leaves it.
                    if (name.parts[:1] != ("package",) or ".." in name.parts or name.is_absolute()
                            or not (member.isfile() or member.isdir())):
                        raise ValueError(f"unexpected entry {member.name}")
                    members.append(member)
                staging = home / f".{version}.new"
                shutil.rmtree(staging, ignore_errors=True)
                for member in members:
                    target = staging / Path(*Path(member.name).parts[1:])
                    if member.isdir():
                        target.mkdir(parents=True, exist_ok=True)
                        continue
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(tar.extractfile(member).read())
        except (tarfile.TarError, ValueError, OSError) as problem:
            print(f"reveal.js {version} could not be unpacked ({problem}).")
            shutil.rmtree(home / f".{version}.new", ignore_errors=True)
            continue
        shutil.rmtree(folder, ignore_errors=True)
        staging.rename(folder)


def render_tools(places: Places, options: Options, run: Run, ask: Ask, which: Which,
                 fetch: Optional[Callable[[str], bytes]] = None) -> None:
    """Pandoc and LaTeX for seiton render, after asking; then whether the Pandoc is new enough."""
    if not options.render:
        return
    manager = package_manager(which)
    if manager is None:
        print("No known package manager. seiton render needs Pandoc 3 and a LaTeX with lualatex (or Typst).")
        return
    missing = render_missing(manager, run)
    if missing:
        command = [*INSTALL[manager], *missing]
        if ask(f"For making PDF, Word and slides: {' '.join(missing)}\nInstall them now? ({' '.join(command)})"):
            if run(command) != 0:
                print("Installing them failed; seiton render may not make PDFs.")
        else:
            print(f"Not installed. Later: {' '.join(command)}")
    problem = pandoc_problem()
    if problem:
        print(problem)
    if not any(which(name) for name in ("soffice", "libreoffice")):
        print("LibreOffice presentations (ODP) need LibreOffice too (libreoffice-impress); "
              "without it they are not offered. LibreOffice texts (ODT) need only Pandoc.")
    reveal_js(places, fetch)


def make_venv(places: Places, run: Run) -> None:
    """SEITON's venv, before a version is built with it."""
    # Asked by pip, not by python: a first run without python3-venv leaves a venv with python
    # but no pip, and every later run stopped there (I3). --clear makes such a one anew.
    if not (places.venv / "bin" / "pip").exists():
        if run([sys.executable, "-m", "venv", "--clear", str(places.venv)]) != 0:
            raise SystemExit(f"Could not make the venv {places.venv} (python3-venv missing?)")
    # setuptools 70.1 or later: it builds wheels itself (a version is built as one; older ones
    # need the package wheel) and installs editable (PEP 660, the development mode).
    if run([str(places.python), "-m", "pip", "install", "--upgrade", "pip", "setuptools>=70.1"]) != 0:
        print("  (pip and setuptools could not be brought up to date: building may fail offline)")


def python_packages(places: Places, run: Run) -> None:
    if run([str(places.python), "-m", "pip", "install", "-r", str(places.runs_from / "installer" / "requirements.txt")]) != 0:
        raise SystemExit("Installing the Python packages failed.")
    if run([str(places.python), "-m", "pip", "install", "--no-deps", "-r",
            str(places.runs_from / "installer" / "requirements-nodeps.txt")]) != 0:
        raise SystemExit("Installing the Python packages failed.")


def launchers(places: Places, written: Written) -> None:
    # The one command (cli/seiton.py): alone it starts Scope, seiton ls & co. run the tools.
    written.text(places.bin / APP_ID, _launcher(places, APP_ID), executable=True)
    written.text(places.bin / HEADLINE, _launcher(places, "headline"), executable=True)
    # The time tracking: its screen, and the clock (started in its sandbox, cli/seiton_clock.py).
    written.text(places.bin / file_name("time"), _launcher(places, "time"), executable=True)
    written.text(places.bin / file_name("clock"), _launcher(places, "clock"), executable=True)
    if (places.runs_from / "examples" / "PostFix" / "cli.py").is_file():  # "postfix" alone is a mail server's command
        written.text(places.bin / file_name("postfix"), _launcher(places, "postfix"), executable=True)


def _editable(places: Places) -> bool:
    """Whether the repository is installed editable in the venv (the development mode)."""
    sp = places.site_packages
    return (any(sp.glob(f"__editable__*{DIST}*")) or (sp / f"{DIST}.egg-link").exists()
            or any(sp.glob(f"{DIST}-*.dist-info")))


def develop(places: Places, run: Run) -> None:
    """The development mode: the repository installed editable, the entry points in the venv.
    The version's path file goes first: through it pip would take the installed version for
    the one to replace, and remove its files."""
    (places.site_packages / VERSION_PATH).unlink(missing_ok=True)
    if run([str(places.python), "-m", "pip", "install", "--quiet", "--no-deps", "--no-build-isolation",
            "--editable", str(places.repo)]) != 0:
        raise SystemExit("Installing the repository editable failed (setuptools 64 or later in the venv?).")


def version_in_force(places: Places, run: Run) -> None:
    """The version in force on the venv's path (app/current); the editable repository out of it."""
    path = places.site_packages / VERSION_PATH
    path.unlink(missing_ok=True)  # first: else pip uninstall would find the version's package
    if _editable(places):
        run([str(places.python), "-m", "pip", "uninstall", "--quiet", "--yes", DIST])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{places.current}\n", encoding="utf-8")


def icons(places: Places, written: Written, run: Run) -> None:
    written.copy(places.runs_from / "assets" / "brand" / file_name("icon.svg"),
                 places.hicolor / "scalable" / "apps" / f"{APP_ID}.svg")
    # Scope's own: the folder with the P (its menu entry, its taskbar button; 2026-12-23). A
    # stand-in only: Scope lays the theme's folder into it at each start (apps/Scope/
    # window_icon.py), which installing again keeps (2026-12-29).
    written.copy(places.runs_from / "assets" / "brand" / file_name("scope.svg"),
                 places.hicolor / "scalable" / "apps" / f"{APP_ID}-scope.svg", keep=True)
    for folder in ("emblems", "emblems-light"):
        for emblem in sorted((places.runs_from / "assets" / "icons" / folder).glob("emblem-seiton-*.svg")):
            written.copy(emblem, places.hicolor / "scalable" / "emblems" / emblem.name)
    if shutil.which("gtk-update-icon-cache"):
        run(["gtk-update-icon-cache", "-q", "-t", str(places.hicolor)], quiet=True)


def menu_entry(places: Places, written: Written, run: Run) -> None:
    written.text(places.applications / f"{APP_ID}.desktop", (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={NAME}\n"
        "GenericName=Project file browser\n"
        "Comment=A place for everything, everything in its place\n"
        f"Exec={_quoted(places.bin / APP_ID)} %f\n"
        f"Icon={APP_ID}-scope\n"
        "Terminal=false\n"
        "Categories=Utility;FileManager;\n"
        "MimeType=inode/directory;\n"))
    if shutil.which("update-desktop-database"):
        run(["update-desktop-database", "-q", str(places.applications)], quiet=True)


def headline_entry(places: Places, written: Written) -> None:
    """A menu entry that opens the Headline's panel: to pin to any taskbar (as the start menu)."""
    written.text(places.applications / f"{HEADLINE}.desktop", (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={NAME} Panel\n"
        "Comment=Where you are, the project's folders, the perspectives\n"
        f"Exec={_quoted(places.bin / HEADLINE)} --panel\n"
        f"Icon={APP_ID}\n"
        "Terminal=false\n"
        "Categories=Utility;\n"))


def cinnamon_applet(places: Places, written: Written, which: Which) -> None:
    """On Cinnamon the applet: a button in the panel that opens the Headline's panel above it;
    panel_button puts it into the panel."""
    if not which("cinnamon"):
        return
    source = places.runs_from / "apps" / "Headline" / "cinnamon" / HEADLINE_APPLET
    target = places.data / "cinnamon" / "applets" / HEADLINE_APPLET
    script = (source / "applet.js").read_text(encoding="utf-8")
    written.text(target / "applet.js", script.replace("__LAUNCHER__", str(places.bin / HEADLINE)))
    written.copy(source / "metadata.json", target / "metadata.json")
    # SEITON's box with its letters: the Headline's sign (2026-12-23; Scope has the folder)
    written.copy(places.runs_from / "assets" / "brand" / file_name("icon.svg"), target / "icon.svg")


# --- the button in Cinnamon's panel, right after the start menu (2026-12-13) ------------------

from core import cinnamon_panel  # noqa: E402
from core.cinnamon_panel import with_applet, without_applet  # noqa: E402,F401  (named here too)


def _gsettings_get(schema: str, key: str) -> Optional[str]:
    return cinnamon_panel.gsettings_get(schema, key)


def _gsettings_set(schema: str, key: str, value: str) -> bool:
    return cinnamon_panel.gsettings_set(schema, key, value)


def panel_button(which: Which) -> None:
    """On Cinnamon SEITON's button goes into the panel, right after the start menu - when the
    Headline is to live there (Headline/place: taskbar or both; 2026-12-13)."""
    if not which("cinnamon"):
        return
    from core.settings import Settings
    if Settings().get("Headline/place") not in ("taskbar", "both"):
        return
    done = cinnamon_panel.put_in(_gsettings_get, _gsettings_set)
    if done is None:
        print("The SEITON button for Cinnamon's panel: right click on the panel, Applets, SEITON.")
    elif done:
        print("SEITON's button is in Cinnamon's panel, right after the start menu.")


def panel_button_away(which: Which) -> None:
    if which("cinnamon"):
        cinnamon_panel.take_out(_gsettings_get, _gsettings_set)


def clock_widget(places: Places, written: Written) -> None:
    """The clock as the Headline's widget (core/clock_widget.py): its registration; a click on
    it opens the time screen."""
    import json
    from core import clock_widget as cw

    registration = cw.registration(cw.folder(), [str(places.bin / file_name("time"))])
    written.text(places.config / "headline" / "widgets" / "clock.json",
                 json.dumps(registration, ensure_ascii=False, indent=2) + "\n")


def clock_at_login(places: Places, written: Written) -> None:
    """The clock of the time tracking at login (cli/seiton_clock.py: its role's drive, its
    sandbox; the first root below the home folder)."""
    written.text(places.config.parent / "autostart" / f"{file_name('clock')}.desktop", (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={NAME} Time\n"
        f"Exec={_quoted(places.bin / file_name('clock'))}\n"
        f"Icon={APP_ID}\n"
        "Terminal=false\n"
        "X-GNOME-Autostart-enabled=true\n"))


def headline_at_login(places: Places, written: Written) -> None:
    written.text(places.config.parent / "autostart" / f"{HEADLINE}.desktop", (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={NAME} Headline\n"
        f"Exec={_quoted(places.bin / HEADLINE)}\n"
        f"Icon={APP_ID}\n"
        "Terminal=false\n"
        "X-GNOME-Autostart-enabled=true\n"))


def templates(places: Places) -> None:
    """The shipped templates, each one only when one has none of that name (it is one's own)."""
    source = places.runs_from / "templates"
    for template in sorted(p for p in source.iterdir() if p.is_dir()):
        target = places.templates / template.name
        if target.exists():
            continue
        shutil.copytree(template, target, ignore=shutil.ignore_patterns(".gitkeep"))


def suntree(places: Places, run: Run) -> None:
    run([str(places.python), str(places.runs_from / "examples" / "SunTree" / "install_autostart.py"), str(places.home)])


def sandboxed_browsers(which: Which, folders: Tuple[str, ...] = LIBRARY_FOLDERS) -> List[str]:
    """The file browsers here that start thumbnailers in a sandbox, where the home folder is missing.
    Told by the library itself: no version number says it reliably across distributions."""
    def in_sandbox(pattern: str) -> bool:
        files = {Path(f).resolve() for folder in folders for f in glob.glob(f"{folder}/{pattern}")}
        return any(b"bwrap" in file.read_bytes() for file in files if file.is_file())
    return [browser for browser, pattern in PREVIEW_LIBRARIES.items() if which(browser) and in_sandbox(pattern)]


def _system_entry(places: Places) -> Path:
    return places.system / "share" / "thumbnailers" / file_name("md.thumbnailer")


def _system_code(places: Places) -> Path:
    return places.system / "lib" / "seiton-md-thumbnailer"


def _system_files(places: Places) -> List[Tuple[Path, Path]]:
    """(source, target) of the previews below /usr/local: the renderer and what it imports, the
    entry last (it names the others)."""
    code = places.runs_from
    parts = [code / "scripts" / "seiton_md_thumbnailer.py", code / "core" / "__init__.py", code / "core" / "brand.py",
             *sorted((code / "core" / "thumbnailer").glob("*.py"))]
    return [*((part, _system_code(places) / part.relative_to(code)) for part in parts),
            (code / "installer" / file_name("md-system.thumbnailer"), _system_entry(places))]


def system_thumbnailer(places: Places, options: Options, run: Run, ask: Ask, which: Which) -> bool:
    """The previews for sandboxed file browsers, below /usr/local with sudo, after asking; whether
    they are there. An update asks only when the renderer has changed."""
    there = _system_entry(places).is_file()
    changed = [(source, target) for source, target in _system_files(places)
               if not target.is_file() or target.read_bytes() != source.read_bytes()]
    pillow = run([SYSTEM_PYTHON, "-I", "-c", "from PIL import ImageFont"], quiet=True) == 0
    if not changed and pillow:
        return True
    if not options.system_packages:
        print(f"The Markdown previews need files in {places.system} here (sudo): ./install.sh without --no-system-packages.")
        return there
    commands = [["sudo", "install", "-D", "-m", "644", str(source), str(target)] for source, target in changed]
    manager = package_manager(which)
    if not pillow and manager:
        commands.insert(0, [*INSTALL[manager], PILLOW[manager]])
    if not ask(f"This system's file browser starts previews in a sandbox that cannot see your home folder.\n"
               f"Put the Markdown previews into {places.system} for it (with sudo)?"):
        print("Not installed; the file browser shows no current Markdown previews. Later: ./install.sh")
        return there
    if not all(run(command) == 0 for command in commands):
        print("Setting up the Markdown previews failed; the file browser may show none.")
    return _system_entry(places).is_file()


def no_system_thumbnailer(places: Places, run: Run) -> None:
    """Takes the previews below /usr/local away again; nothing there, no sudo."""
    ours = [path for path in (_system_entry(places), _system_code(places)) if path.exists()]
    if ours:
        print(f"Removing the Markdown previews from {places.system} (sudo) ...")
        if run(["sudo", "rm", "-rf", "--", *map(str, ours)]) != 0:
            print(f"That failed. Later: sudo rm -rf {' '.join(map(str, ours))}")


def forget_failed_previews(places: Places) -> None:
    """The file browsers never try a preview again that failed once, until the file changes:
    the marks of Markdown files go (the PNG names its file in the text Thumb::URI)."""
    key = b"tEXtThumb::URI\0"
    for mark in (places.cache or places.home / ".cache").glob("thumbnails/fail/*/*.png"):
        try:
            data = mark.read_bytes()
            at = data.find(key)
            if at < 4:
                continue
            end = at + 4 + int.from_bytes(data[at - 4:at], "big")
            if data[at + len(key):end].lower().endswith((b".md", b".markdown")):
                mark.unlink()
        except OSError:
            continue


def thumbnailer(places: Places, written: Written, options: Options, run: Run, ask: Ask, which: Which) -> None:
    folder = places.data / "thumbnailers"
    own = folder / file_name("md.thumbnailer")
    if sandboxed_browsers(which) and system_thumbnailer(places, options, run, ask, which):
        own.unlink(missing_ok=True)  # it would win over the system's and fail in the sandbox
    else:
        template = (places.runs_from / "installer" / file_name("md.thumbnailer")).read_text(encoding="utf-8")
        script = places.runs_from / "scripts" / "seiton_md_thumbnailer.py"
        exec_line = next(line for line in template.splitlines() if line.startswith("Exec="))
        # Quoted: the file browsers split Exec like a shell (g_shell_parse_argv).
        written.text(own, template.replace("TryExec=python3", f"TryExec={places.python}")
                     .replace(exec_line, f"Exec={_quoted(places.python)} {_quoted(script)} %i %o %s"))
    # The same definition under the former name (MyOS) would render every preview twice.
    for former in ("myos-md.thumbnailer", "myos-markdown.thumbnailer"):
        (folder / former).unlink(missing_ok=True)
    forget_failed_previews(places)


def no_thumbnailer(places: Places, run: Run) -> None:
    """--no-thumbnailer: the previews of an earlier install go."""
    (places.data / "thumbnailers" / file_name("md.thumbnailer")).unlink(missing_ok=True)
    no_system_thumbnailer(places, run)


def _write_manifest(places: Places, written: Written) -> None:
    before = _read_manifest(places)
    paths = list(dict.fromkeys([*before, *(str(p) for p in written.paths)]))
    places.manifest.parent.mkdir(parents=True, exist_ok=True)
    places.manifest.write_text("".join(f"{p}\n" for p in paths), encoding="utf-8")


def _read_manifest(places: Places) -> List[str]:
    if not places.manifest.is_file():
        return []
    return [line for line in places.manifest.read_text(encoding="utf-8").splitlines() if line]


def install(places: Places, options: Options, run: Run = run_command, ask: Ask = ask_user,
            which: Which = shutil.which, git: Git = git_output,
            programs: Optional["Programs"] = None, ask_restart: Optional[Ask] = None,
            build: Optional[Build] = None) -> None:
    written = Written()
    # The settings under the former name come over before anything writes the new folder (D5).
    from core.name_migration import take_over_old_config
    take_over_old_config({"XDG_CONFIG_HOME": str(places.config.parent)})
    print(f"{NAME}: system packages ...")
    system_packages(places, options, run, ask, which)
    render_tools(places, options, run, ask, which)
    before = current_version(places)
    make_venv(places, run)
    if options.dev:
        print(f"{NAME}: development mode - the repository {places.repo} installed editable")
        places = dataclasses.replace(places, code=None)
        version = None
    else:
        version = version_of(places.repo, git)
        print(f"{NAME}: version {version.name} to {places.versions} ...")
        if version.dirty:
            print("  (changes not committed stay behind; to try them: ./install.sh --dev)")
        folder = lay_down(places, version, git, build)
        places = dataclasses.replace(places, code=folder)  # the packages the version names
    print(f"{NAME}: Python packages in {places.venv} ...")
    python_packages(places, run)
    if version is None:
        develop(places, run)
    else:
        compile_version(places, places.code, run)
        switch_to(places, version.name)
        places = dataclasses.replace(places, code=places.current)
        version_in_force(places, run)
    print(f"{NAME}: launchers, icon, menu entry ...")
    launchers(places, written)
    icons(places, written, run)
    menu_entry(places, written, run)
    headline_entry(places, written)
    cinnamon_applet(places, written, which)
    panel_button(which)
    clock_widget(places, written)
    templates(places)
    if options.suntree:
        suntree(places, run)
    if options.thumbnailer:
        thumbnailer(places, written, options, run, ask, which)
    else:
        no_thumbnailer(places, run)
    if options.headline or options.clock:
        # The clock learns the active project from the Headline only (Time.md 4.1): a clock
        # without it would run and count nothing (review 2026-11-18, O1).
        headline_at_login(places, written)
    if options.clock:
        clock_at_login(places, written)
    _write_manifest(places, written)
    after = None if options.dev else current_version(places)
    print(f"\n{NAME} is installed ({after or 'development mode'}). Start it from the menu or with: {places.bin / APP_ID}")
    if after != before:
        restart_running(places, programs or Programs(), ask_restart or ask, which)
    if str(places.bin) not in os.environ.get("PATH", "").split(os.pathsep):
        print(f"(Add {places.bin} to PATH to start it by name: seiton, seiton help.)")


def back(places: Places, ask: Ask = ask_user, which: Which = shutil.which,
         programs: Optional["Programs"] = None, run: Run = run_command) -> int:
    """./install.sh --back: the version put in force before this one is in force again."""
    name = previous_version(places)
    if name is None:
        print("No earlier version to go back to.")
        return 1
    switch_to(places, name)
    places = dataclasses.replace(places, code=places.current)
    version_in_force(places, run)  # out of --dev, too
    written = Written()
    launchers(places, written)
    _write_manifest(places, written)
    print(f"{NAME}: back to version {name}.")
    restart_running(places, programs or Programs(), ask, which)
    return 0


# --- the programs that run the old version -----------------------------------------------------

# A program by the script its launcher starts; restarted by the installer only the two that run
# all day (the clock first: it writes its running stretch when it ends).
SCRIPTS = (("cli/seiton_clock.py", "clock"), ("apps/Headline/Headline.py", "headline"),
           ("apps/Time/TimeScreen.py", "time"), ("cli/seiton.py", APP_ID), ("examples/PostFix/cli.py", "postfix"))
RESTARTED = ("clock", "headline")


def find_programs(proc: Path, uid: Optional[int] = None) -> List[Tuple[int, str]]:
    """(pid, program) of the SEITON programs in proc: a python running one of SCRIPTS."""
    uid = os.getuid() if uid is None else uid
    found = []
    for entry in proc.iterdir() if proc.is_dir() else ():
        if not entry.name.isdigit():
            continue
        try:
            if entry.stat().st_uid != uid:
                continue
            args = (entry / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if len(args) < 2 or "python" not in Path(args[0].decode(errors="replace")).name:
            continue
        script = args[1].decode(errors="replace")
        started = Path(script)
        named = [program for program, point in ENTRY_POINTS.items()
                 if started.name == point and started.parent.name == "bin"]
        if named:  # an entry point (stage 2): app/<version>/bin or the venv's bin
            found.append((int(entry.name), named[0]))
            continue
        for tail, program in SCRIPTS:
            if script.endswith("/" + tail):
                found.append((int(entry.name), program))
                break
    return found


class Programs:
    """The running SEITON programs and starting and stopping them (replaced in the tests)."""

    def __init__(self, proc: Path = Path("/proc")) -> None:
        self.proc = proc

    def running(self) -> List[Tuple[int, str]]:
        """(pid, program) of the SEITON programs running for this user."""
        return find_programs(self.proc)

    def stop(self, pid: int, wait: float = 15.0) -> bool:
        import signal
        import time
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            return True
        end = time.monotonic() + wait
        while time.monotonic() < end:
            try:
                os.kill(pid, 0)
            except OSError:
                return True
            time.sleep(0.2)
        return False

    def start(self, launcher: Path, which: Which) -> None:
        if which("systemd-run"):
            # Started by the user's service manager: not a child of the installer's terminal.
            keep = ("DISPLAY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS",
                    "XDG_CURRENT_DESKTOP", "XDG_SESSION_TYPE", "LANG")
            env = [f"-E{key}={os.environ[key]}" for key in keep if os.environ.get(key)]
            subprocess.run(["systemd-run", "--user", "--collect", "--quiet", *env, str(launcher)], check=False)
        else:
            subprocess.Popen([str(launcher)], start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def restart_running(places: Places, programs: Programs, ask: Ask, which: Which) -> None:
    """After a new version is in force: the running programs still run the old one. Said; the
    clock and the Headline restarted only when asked, the clock first."""
    running = programs.running()
    if not running:
        return
    names = sorted({program for _pid, program in running})
    print(f"Still running the old version: {', '.join(names)}.")
    again = [program for program in RESTARTED if program in names]
    others = [program for program in names if program not in RESTARTED]
    if others:
        print(f"  Close and open again: {', '.join(others)}.")
    if not again or not ask(f"Restart {' and '.join(again)} now with the new version?"):
        if again:
            print(f"  They take the new version at their next start (at the latest at the next login).")
        return
    for program in again:  # RESTARTED's order: the clock first
        pids = [pid for pid, name in running if name == program]
        if all(programs.stop(pid) for pid in pids):
            programs.start(places.bin / file_name(program), which)
        else:
            print(f"  {program} did not end; left as it is.")


def wanted_at_login(flag: bool, question: str, entry: Path, ask: Ask) -> bool:
    """Whether a program is to start at login. Already set up (its entry there): not asked
    again - an N would not stop it - and said how to stop it (I6)."""
    if flag:
        return True
    if entry.exists():
        print(f"{entry.stem} at login: already on (to stop it, remove {entry})")
        return True
    return ask(question)


def uninstall(places: Places, run: Run = run_command, which: Which = shutil.which) -> None:
    panel_button_away(which)
    no_system_thumbnailer(places, run)
    for line in _read_manifest(places):
        path = Path(line)
        if path.is_file() or path.is_symlink():
            path.unlink()
    if places.python.exists():
        run([str(places.python), str(places.repo / "examples" / "SunTree" / "install_autostart.py"), "--remove"], quiet=True)
    shutil.rmtree(places.venv, ignore_errors=True)
    shutil.rmtree(places.versions, ignore_errors=True)
    shutil.rmtree(places.own / "reveal.js", ignore_errors=True)
    places.manifest.unlink(missing_ok=True)
    print(f"{NAME} is uninstalled. Settings ({places.config}) and templates ({places.templates}) stay.")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=f"Install {NAME} for this user.")
    parser.add_argument("--suntree", action="store_true", help="SunTree at login (Ctrl+Alt+Space)")
    parser.add_argument("--no-thumbnailer", dest="thumbnailer", action="store_false",
                        help="no Markdown previews in the file browsers")
    # They come by default since 2026-12-29; the former switch stays understood.
    parser.add_argument("--thumbnailer", dest="thumbnailer", action="store_true", default=True,
                        help=argparse.SUPPRESS)
    parser.add_argument("--headline", action="store_true", help="the Headline at login (the line at the top edge)")
    parser.add_argument("--clock", action="store_true", help="the time tracking at login (its clock)")
    parser.add_argument("--render", action="store_true",
                        help="Pandoc and LaTeX: Markdown as PDF, Word, slides (seiton render)")
    parser.add_argument("--no-system-packages", action="store_true", help="leave the system packages alone")
    parser.add_argument("--yes", action="store_true", help="ask nothing")
    parser.add_argument("--uninstall", action="store_true", help="take away what was installed")
    parser.add_argument("--dev", action="store_true",
                        help="development mode: this repository installed editable, no version is laid down")
    parser.add_argument("--back", action="store_true", help="the version installed before this one, again")
    args = parser.parse_args(argv)
    places = Places.from_env()
    if args.uninstall:
        uninstall(places)
        return 0
    if args.back:
        return back(places, ask=(lambda question: False) if args.yes else ask_user)
    ask = (lambda question: True) if args.yes else ask_user
    ask_extra = (lambda question: False) if args.yes else ask_user
    autostart = places.config.parent / "autostart"
    suntree_wanted = wanted_at_login(args.suntree, "Also SunTree, the folder fan, at login (Ctrl+Alt+Space)?",
                                     autostart / file_name("suntree.desktop"), ask_extra)
    headline_wanted = wanted_at_login(args.headline, "Also the Headline at login (the line at the top edge)?",
                                      autostart / f"{HEADLINE}.desktop", ask_extra)
    clock_wanted = wanted_at_login(args.clock, "Also the time tracking at login (its clock counts the time per "
                                   "project; the Headline comes along, it tells the clock the project)?",
                                   autostart / f"{file_name('clock')}.desktop", ask_extra)
    # Asked while something is missing; once there, an update leaves it be.
    manager = package_manager()
    render_wanted = args.render or (manager is not None and not args.no_system_packages
                                    and bool(render_missing(manager, run_command))
                                    and ask_extra("Also making PDF, Word and slides from Markdown "
                                                  "(Pandoc and LaTeX, some hundred MB)?"))
    install(places, Options(suntree=suntree_wanted, render=render_wanted, thumbnailer=args.thumbnailer, headline=headline_wanted, clock=clock_wanted,
                            system_packages=not args.no_system_packages, dev=args.dev),
            ask=ask, ask_restart=ask_extra)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
