#!/usr/bin/env python3
"""SEITON's installer, for one user, from this git folder (install.sh starts it).

    ./install.sh                 install or update (after git pull: the same again)
    ./install.sh --suntree       also SunTree at login (Ctrl+Alt+Space)
    ./install.sh --thumbnailer   also Markdown previews in the file browsers
    ./install.sh --headline      also the Headline at login (the line at the top edge)
    ./install.sh --clock         also the time tracking at login (its clock)
    ./install.sh --render        also Pandoc and LaTeX: Markdown as PDF, Word, slides
    ./install.sh --yes           ask nothing: system packages yes, extras only as given
    ./install.sh --uninstall     take away what it wrote; settings and templates stay

What it does:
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
6. On request SunTree at login and Markdown previews in the file browsers.
7. On request what `seiton render` needs (a Markdown file as PDF, Word, slides): Pandoc and a
   LaTeX with lualatex, through the package manager; reveal.js for slides without network, from
   npm, checked. A Pandoc too old (Mint 21.3 ships 2.9) is said, with where to get a new one.

Everything written outside the venv is listed in ~/.local/share/seiton/installed.txt; uninstalling
takes exactly that, the venv, and SunTree's login entry.

Standard library only: it runs before the venv exists.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Mapping, Optional, Tuple

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from core.brand import CONFIG_DIR, META_DIR, NAME, file_name  # noqa: E402

APP_ID = CONFIG_DIR  # seiton: the menu entry, the icon, the main launcher

# What SEITON needs from the system, per package manager.
PACKAGES = {
    "apt": ["python3-venv", "fuse3", "libfuse2", "libxcb-cursor0", "poppler-utils", "xdg-utils",
            "bubblewrap"],
    "dnf": ["python3", "fuse", "fuse-libs", "xcb-util-cursor", "poppler-utils", "xdg-utils", "bubblewrap"],
    "zypper": ["python3", "fuse", "libfuse2", "libxcb-cursor0", "poppler-tools", "xdg-utils", "bubblewrap"],
    "pacman": ["python", "fuse2", "xcb-util-cursor", "poppler", "xdg-utils", "bubblewrap"],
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

Run = Callable[..., int]
Ask = Callable[[str], bool]
Which = Callable[[str], Optional[str]]


@dataclass(frozen=True)
class Places:
    repo: Path
    home: Path
    data: Path  # XDG_DATA_HOME
    config: Path  # SEITON's settings folder, below XDG_CONFIG_HOME

    @classmethod
    def from_env(cls, repo: Path = REPO, env: Mapping[str, str] = os.environ) -> "Places":
        home = Path(env.get("HOME") or Path.home())
        data = Path(env.get("XDG_DATA_HOME") or home / ".local" / "share")
        config = Path(env.get("XDG_CONFIG_HOME") or home / ".config") / CONFIG_DIR
        return cls(Path(repo), home, data, config)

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
    thumbnailer: bool = False
    headline: bool = False  # the Headline at login
    clock: bool = False  # the time tracking's clock at login
    render: bool = False  # Pandoc and LaTeX for seiton render
    system_packages: bool = True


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

    def copy(self, source: Path, target: Path) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        self.paths.append(target)


def _quoted(path: Path) -> str:
    text = str(path)
    # Security: launchers and desktop entries are run; refuse what plain quoting cannot hold.
    if any(c in text for c in '"`$\\\n'):
        raise ValueError(f"not a plain path: {text!r}")
    return f'"{text}"'


def _launcher(places: Places, script: Path) -> str:
    return f'#!/bin/sh\n# {NAME} (installer/seiton_install.py)\nexec {_quoted(places.python)} {_quoted(script)} "$@"\n'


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
    reveal_js(places, fetch)


def python_packages(places: Places, run: Run) -> None:
    # Asked by pip, not by python: a first run without python3-venv leaves a venv with python
    # but no pip, and every later run stopped there (I3). --clear makes such a one anew.
    if not (places.venv / "bin" / "pip").exists():
        if run([sys.executable, "-m", "venv", "--clear", str(places.venv)]) != 0:
            raise SystemExit(f"Could not make the venv {places.venv} (python3-venv missing?)")
    run([str(places.python), "-m", "pip", "install", "--upgrade", "pip"])
    if run([str(places.python), "-m", "pip", "install", "-r", str(places.repo / "installer" / "requirements.txt")]) != 0:
        raise SystemExit("Installing the Python packages failed.")
    if run([str(places.python), "-m", "pip", "install", "--no-deps", "-r",
            str(places.repo / "installer" / "requirements-nodeps.txt")]) != 0:
        raise SystemExit("Installing the Python packages failed.")


def launchers(places: Places, written: Written) -> None:
    # The one command (cli/seiton.py): alone it starts Scope, seiton ls & co. run the tools.
    written.text(places.bin / APP_ID, _launcher(places, places.repo / "cli" / "seiton.py"), executable=True)
    written.text(places.bin / HEADLINE, _launcher(places, places.repo / "apps" / "Headline" / "Headline.py"),
                 executable=True)
    # The time tracking: its screen, and the clock (started in its sandbox, cli/seiton_clock.py).
    written.text(places.bin / file_name("time"), _launcher(places, places.repo / "apps" / "Time" / "TimeScreen.py"),
                 executable=True)
    written.text(places.bin / file_name("clock"), _launcher(places, places.repo / "cli" / "seiton_clock.py"),
                 executable=True)
    postfix = places.repo / "examples" / "PostFix" / "cli.py"
    if postfix.is_file():  # "postfix" alone is a mail server's command
        written.text(places.bin / file_name("postfix"), _launcher(places, postfix), executable=True)


def icons(places: Places, written: Written, run: Run) -> None:
    written.copy(places.repo / "assets" / "brand" / file_name("icon.svg"),
                 places.hicolor / "scalable" / "apps" / f"{APP_ID}.svg")
    for folder in ("emblems", "emblems-light"):
        for emblem in sorted((places.repo / "assets" / "icons" / folder).glob("emblem-seiton-*.svg")):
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
        f"Icon={APP_ID}\n"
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
    source = places.repo / "apps" / "Headline" / "cinnamon" / HEADLINE_APPLET
    target = places.data / "cinnamon" / "applets" / HEADLINE_APPLET
    script = (source / "applet.js").read_text(encoding="utf-8")
    written.text(target / "applet.js", script.replace("__LAUNCHER__", str(places.bin / HEADLINE)))
    written.copy(source / "metadata.json", target / "metadata.json")
    written.copy(places.repo / "assets" / "brand" / file_name("icon-small.svg"), target / "icon.svg")


# --- the button in Cinnamon's panel, right after the start menu (2026-12-13) ------------------

PANEL_SCHEMA = "org.cinnamon"
START_MENU = "menu@cinnamon.org"


def _gsettings_get(schema: str, key: str) -> Optional[str]:
    try:
        done = subprocess.run(["gsettings", "get", schema, key], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def _gsettings_set(schema: str, key: str, value: str) -> bool:
    try:
        return subprocess.run(["gsettings", "set", schema, key, value], capture_output=True,
                              timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _applet_list(text: Optional[str]) -> Optional[List[str]]:
    """Cinnamon's enabled-applets as a list ("@as []" when empty); None when unreadable."""
    import ast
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


def panel_button(which: Which) -> None:
    """On Cinnamon SEITON's button goes into the panel, right after the start menu (2026-12-13:
    always there, not left to the person to find)."""
    if not which("cinnamon"):
        return
    applets = _applet_list(_gsettings_get(PANEL_SCHEMA, "enabled-applets"))
    next_text = (_gsettings_get(PANEL_SCHEMA, "next-applet-id") or "").split()[-1:]
    if applets is None or not next_text or not next_text[0].isdigit():
        print("The SEITON button for Cinnamon's panel: right click on the panel, Applets, SEITON.")
        return
    placed = with_applet(applets, HEADLINE_APPLET, int(next_text[0]))
    if placed is None:
        return
    applets, next_id = placed
    if _gsettings_set(PANEL_SCHEMA, "next-applet-id", str(next_id)) \
            and _gsettings_set(PANEL_SCHEMA, "enabled-applets", repr(applets)):
        print("SEITON's button is in Cinnamon's panel, right after the start menu.")


def panel_button_away(which: Which) -> None:
    if not which("cinnamon"):
        return
    applets = _applet_list(_gsettings_get(PANEL_SCHEMA, "enabled-applets"))
    kept = without_applet(applets, HEADLINE_APPLET) if applets is not None else None
    if kept is not None:
        _gsettings_set(PANEL_SCHEMA, "enabled-applets", repr(kept))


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
    source = places.repo / "templates"
    for template in sorted(p for p in source.iterdir() if p.is_dir()):
        target = places.templates / template.name
        if target.exists():
            continue
        shutil.copytree(template, target, ignore=shutil.ignore_patterns(".gitkeep"))


def suntree(places: Places, run: Run) -> None:
    run([str(places.python), str(places.repo / "examples" / "SunTree" / "install_autostart.py"), str(places.home)])


def thumbnailer(places: Places, written: Written) -> None:
    template = (places.repo / "installer" / file_name("md.thumbnailer")).read_text(encoding="utf-8")
    script = places.repo / "scripts" / "seiton_md_thumbnailer.py"
    exec_line = next(line for line in template.splitlines() if line.startswith("Exec="))
    # Quoted: the file browsers split Exec like a shell (g_shell_parse_argv).
    entry = (template.replace("TryExec=python3", f"TryExec={places.python}")
             .replace(exec_line, f"Exec={_quoted(places.python)} {_quoted(script)} %i %o %s"))
    folder = places.data / "thumbnailers"
    written.text(folder / file_name("md.thumbnailer"), entry)
    # The same definition under the former name (MyOS) would render every preview twice.
    for former in ("myos-md.thumbnailer", "myos-markdown.thumbnailer"):
        (folder / former).unlink(missing_ok=True)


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
            which: Which = shutil.which) -> None:
    written = Written()
    # The settings under the former name come over before anything writes the new folder (D5).
    from core.name_migration import take_over_old_config
    take_over_old_config({"XDG_CONFIG_HOME": str(places.config.parent)})
    print(f"{NAME}: system packages ...")
    system_packages(places, options, run, ask, which)
    render_tools(places, options, run, ask, which)
    print(f"{NAME}: Python packages in {places.venv} ...")
    python_packages(places, run)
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
        thumbnailer(places, written)
    if options.headline or options.clock:
        # The clock learns the active project from the Headline only (Time.md 4.1): a clock
        # without it would run and count nothing (review 2026-11-18, O1).
        headline_at_login(places, written)
    if options.clock:
        clock_at_login(places, written)
    _write_manifest(places, written)
    print(f"\n{NAME} is installed. Start it from the menu or with: {places.bin / APP_ID}")
    if str(places.bin) not in os.environ.get("PATH", "").split(os.pathsep):
        print(f"(Add {places.bin} to PATH to start it by name: seiton, seiton help.)")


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
    for line in _read_manifest(places):
        path = Path(line)
        if path.is_file() or path.is_symlink():
            path.unlink()
    if places.python.exists():
        run([str(places.python), str(places.repo / "examples" / "SunTree" / "install_autostart.py"), "--remove"], quiet=True)
    shutil.rmtree(places.venv, ignore_errors=True)
    shutil.rmtree(places.own / "reveal.js", ignore_errors=True)
    places.manifest.unlink(missing_ok=True)
    print(f"{NAME} is uninstalled. Settings ({places.config}) and templates ({places.templates}) stay.")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=f"Install {NAME} for this user.")
    parser.add_argument("--suntree", action="store_true", help="SunTree at login (Ctrl+Alt+Space)")
    parser.add_argument("--thumbnailer", action="store_true", help="Markdown previews in the file browsers")
    parser.add_argument("--headline", action="store_true", help="the Headline at login (the line at the top edge)")
    parser.add_argument("--clock", action="store_true", help="the time tracking at login (its clock)")
    parser.add_argument("--render", action="store_true",
                        help="Pandoc and LaTeX: Markdown as PDF, Word, slides (seiton render)")
    parser.add_argument("--no-system-packages", action="store_true", help="leave the system packages alone")
    parser.add_argument("--yes", action="store_true", help="ask nothing")
    parser.add_argument("--uninstall", action="store_true", help="take away what was installed")
    args = parser.parse_args(argv)
    places = Places.from_env()
    if args.uninstall:
        uninstall(places)
        return 0
    ask = (lambda question: True) if args.yes else ask_user
    ask_extra = (lambda question: False) if args.yes else ask_user
    autostart = places.config.parent / "autostart"
    suntree_wanted = wanted_at_login(args.suntree, "Also SunTree, the folder fan, at login (Ctrl+Alt+Space)?",
                                     autostart / file_name("suntree.desktop"), ask_extra)
    previews_wanted = args.thumbnailer or ask_extra("Also Markdown previews in the system's file browsers?")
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
    install(places, Options(suntree=suntree_wanted, render=render_wanted, thumbnailer=previews_wanted, headline=headline_wanted, clock=clock_wanted,
                            system_packages=not args.no_system_packages), ask=ask)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
