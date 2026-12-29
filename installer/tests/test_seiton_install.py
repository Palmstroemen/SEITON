"""SEITON's installer (installer/seiton_install.py, started by install.sh): for one user, from the
git folder. System packages through the distribution's package manager, Python packages in a
venv of SEITON's own, launchers, the icon, the menu entry, the templates, Markdown previews in the
file browsers; on request SunTree at login. Everything it writes is listed, so uninstalling
takes exactly that and leaves settings and templates.

The tests never touch the real home: every place lies in tmp_path, commands are recorded, not run.
"""

import dataclasses
import os
import shutil
import stat
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from installer import seiton_install as inst  # noqa: E402


class Runner:
    """Records commands; creating the venv makes its python, a query answers from `installed`."""

    def __init__(self, installed=()):
        self.commands = []
        self.installed = set(installed)

    def __call__(self, command, quiet=False):
        self.commands.append([str(c) for c in command])
        if command[1:3] == ["-m", "venv"]:
            # As a real venv: its python and its pip (the path is the last argument).
            for name in ("python", "pip"):
                made = Path(command[-1]) / "bin" / name
                made.parent.mkdir(parents=True, exist_ok=True)
                made.write_text("")
        query = inst.QUERY.get(self.manager)
        if query and list(command[:len(query)]) == query:
            return 0 if command[-1] in self.installed else 1
        return 0

    manager = "apt"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """The tests never fetch: whatever would (reveal.js) is told there is no network."""
    def offline(url):
        raise OSError("no network in tests")
    monkeypatch.setattr(inst, "fetch_url", offline)


@pytest.fixture
def places(tmp_path):
    env = {"HOME": str(tmp_path / "home"), "XDG_DATA_HOME": str(tmp_path / "data"),
           "XDG_CONFIG_HOME": str(tmp_path / "config")}
    return dataclasses.replace(inst.Places.from_env(REPO, env), system=tmp_path / "usr-local")


class NoPrograms(inst.Programs):
    """No SEITON program runs: the tests never see or stop the real ones."""

    def running(self):
        return []


def _install(places, runner=None, **options):
    # The development mode: these tests are about what is written, from the repository itself;
    # laying down a version is tested in test_install_versions.py.
    options.setdefault("dev", True)
    runner = runner or Runner(installed=inst.PACKAGES["apt"])
    inst.install(places, inst.Options(**options), run=runner, ask=lambda question: False,
                 which=lambda name: "/usr/bin/apt-get" if name == "apt-get" else None, programs=NoPrograms())
    return runner


# --- the places ---------------------------------------------------------------------------

def test_the_places_follow_the_xdg_variables(places, tmp_path):
    assert places.venv == tmp_path / "data" / "seiton" / "venv"
    assert places.bin == tmp_path / "home" / ".local" / "bin"
    assert places.templates == tmp_path / "home" / ".seiton" / "Templates"
    assert places.applications == tmp_path / "data" / "applications"


# --- system packages ----------------------------------------------------------------------

@pytest.mark.parametrize("found, manager", [("apt-get", "apt"), ("dnf", "dnf"), ("zypper", "zypper"),
                                            ("pacman", "pacman"), (None, None)])
def test_the_package_manager_is_found(found, manager):
    assert inst.package_manager(lambda name: f"/usr/bin/{name}" if name == found else None) == manager


def test_every_manager_brings_fuse_2_qt_and_pdf_previews():
    for manager, packages in inst.PACKAGES.items():
        text = " ".join(packages)
        assert "fuse" in text, manager  # libfuse 2 for fusepy
        assert "cursor" in text, manager  # Qt's X11 plugin needs xcb-cursor
        assert "poppler" in text, manager  # pdftoppm: Scope's previews of PDFs
        assert "bubblewrap" in packages, manager  # the clock starts in its sandbox (bwrap)


def test_the_venv_gets_what_the_programs_import():
    """The venv sees no system packages: every library SEITON imports must be listed."""
    listed = (Path(inst.__file__).parent / "requirements.txt").read_text(encoding="utf-8").lower()
    for module, package in (("yaml", "pyyaml"), ("markdown_it", "markdown-it-py"), ("casbin", "casbin"),
                            ("pydantic", "pydantic"), ("PIL", "pillow"), ("fuse", "fusepy"),
                            ("tabulate", "tabulate"), ("PySide6", "pyside6")):
        assert package in listed, (module, package)


def test_only_missing_packages_are_installed_after_asking(places):
    runner = Runner(installed=[p for p in inst.PACKAGES["apt"] if p != "libfuse2"])
    asked = []
    inst.install(places, inst.Options(dev=True), run=runner, ask=lambda q: asked.append(q) or True,
                 which=lambda name: "/usr/bin/apt-get" if name == "apt-get" else None)
    install_line = [c for c in runner.commands if c[:3] == ["sudo", "apt-get", "install"]]
    assert install_line == [["sudo", "apt-get", "install", "-y", "libfuse2"]]
    assert any("libfuse2" in q for q in asked)


def test_without_consent_no_sudo(places):
    runner = Runner(installed=[])
    _install(places, runner)
    assert not any(c[0] == "sudo" for c in runner.commands)


# --- python in a venv of its own ------------------------------------------------------------

def test_python_packages_go_into_seitons_own_venv(places):
    runner = _install(places)
    python = str(places.venv / "bin" / "python")
    assert [sys.executable, "-m", "venv", "--clear", str(places.venv)] in runner.commands
    assert [python, "-m", "pip", "install", "-r", str(REPO / "installer" / "requirements.txt")] in runner.commands


def _requirements(name):
    lines = (REPO / "installer" / name).read_text(encoding="utf-8").splitlines()
    return [line.split("#")[0].strip() for line in lines if line.split("#")[0].strip()]


def test_nothing_needs_a_compiler():
    # pynput asks for evdev on Linux, which is only source and needs gcc and kernel headers
    # (Ubuntu 24.04 container, 2026-11-16). SunTree uses pynput's X11 way, which needs
    # python-xlib only: so pynput comes without its own dependencies, these given by hand.
    assert not any(line.startswith("pynput") for line in _requirements("requirements.txt"))
    plain = _requirements("requirements-nodeps.txt")
    assert any(line.startswith("pynput") for line in plain)
    assert not any(line.startswith("evdev") for line in plain + _requirements("requirements.txt"))
    given = _requirements("requirements.txt")
    assert any(line.startswith("python-xlib") for line in given) and any(line.startswith("six") for line in given)


def test_the_packages_without_dependencies_come_after_the_others(places):
    runner = _install(places)
    python = str(places.venv / "bin" / "python")
    with_deps = [python, "-m", "pip", "install", "-r", str(REPO / "installer" / "requirements.txt")]
    plain = [python, "-m", "pip", "install", "--no-deps", "-r", str(REPO / "installer" / "requirements-nodeps.txt")]
    assert with_deps in runner.commands and plain in runner.commands
    assert runner.commands.index(with_deps) < runner.commands.index(plain)


def test_qt_is_pinned_to_one_minor_version():
    lines = (REPO / "installer" / "requirements.txt").read_text(encoding="utf-8").splitlines()
    qt = [line for line in lines if line.startswith("PySide6")]
    assert qt and ">=" in qt[0] and ",<" in qt[0]


# --- launchers, icon, menu ------------------------------------------------------------------

def test_the_launcher_is_the_one_command_with_the_venv(places):
    """seiton alone starts Scope, seiton ls & co. the tools (cli/seiton.py), through its entry
    point; in the development mode the venv's (pip install -e)."""
    _install(places)
    launcher = places.bin / "seiton"
    text = launcher.read_text(encoding="utf-8")
    assert f'exec "{places.venv / "bin" / "seiton"}" "$@"' in text
    assert launcher.stat().st_mode & stat.S_IXUSR


def test_no_launcher_per_tool_but_postfix_gets_one(places):
    _install(places)
    # the tools are commands of seiton: one name in PATH, none called my... or seiton-ls
    assert not list(places.bin.glob("my*"))
    assert not (places.bin / "seiton-ls").exists()
    # "postfix" is a mail server's command: ours carries the name
    assert str(places.venv / "bin" / "seiton-postfix") in (places.bin / "seiton-postfix").read_text(encoding="utf-8")
    assert not (places.bin / "postfix").exists()


def test_the_icon_is_the_box(places):
    _install(places)
    icon = places.data / "icons" / "hicolor" / "scalable" / "apps" / "seiton.svg"
    assert icon.read_bytes() == (REPO / "assets" / "brand" / "seiton-icon.svg").read_bytes()


def test_scope_s_icon_is_the_folder_with_the_p(places):
    _install(places)
    icon = places.data / "icons" / "hicolor" / "scalable" / "apps" / "seiton-scope.svg"
    assert icon.read_bytes() == (REPO / "assets" / "brand" / "seiton-scope.svg").read_bytes()


def test_installing_again_keeps_the_folder_scope_laid_into_its_icon(places):
    """Scope lays the theme's folder with the P into its icon at each start (apps/Scope/
    window_icon.py); installing again must not put the stand-in back (2026-12-29: after an
    install the taskbar showed the wrong folder until Scope started again)."""
    _install(places)
    icon = places.data / "icons" / "hicolor" / "scalable" / "apps" / "seiton-scope.svg"
    icon.write_text("<svg><!-- the theme's folder with the P --></svg>", encoding="utf-8")
    _install(places)
    assert icon.read_text(encoding="utf-8") == "<svg><!-- the theme's folder with the P --></svg>"
    assert str(icon) in inst._read_manifest(places)  # still taken away by --uninstall


def test_the_menu_entry(places):
    _install(places)
    entry = (places.applications / "seiton.desktop").read_text(encoding="utf-8")
    assert "Name=SEITON\n" in entry and "Icon=seiton-scope\n" in entry  # Scope: the folder with the P
    assert f'Exec="{places.bin / "seiton"}" %f\n' in entry
    assert "Type=Application\n" in entry


def test_scope_names_its_menu_entry():
    # So the taskbar finds the entry and its icon (Wayland asks the app for it).
    assert "app.setDesktopFileName(CONFIG_DIR)" in (REPO / "apps" / "Scope" / "Scope.py").read_text(encoding="utf-8")
    assert inst.APP_ID == "seiton"


def test_the_emblems_are_installed(places):
    _install(places)
    emblems = places.data / "icons" / "hicolor" / "scalable" / "emblems"
    assert list(emblems.glob("emblem-seiton-*.svg"))


# --- templates ------------------------------------------------------------------------------

def test_the_templates_come_along_without_gitkeep(places):
    _install(places)
    standard = places.templates / "Standard"
    assert (standard / "4_Finanz" / "44_Rechnungen" / "Eingang").is_dir()
    assert (standard / ".seiton" / "ACLs.md").is_file()
    assert not list(places.templates.rglob(".gitkeep"))
    assert {p.name for p in places.templates.iterdir()} == {"Standard", "Person", "Firma", "Development"}


def test_a_template_one_has_is_kept(places):
    own = places.templates / "Standard"
    own.mkdir(parents=True)
    (own / "Mine.md").write_text("mine")
    _install(places)
    assert [p.name for p in own.iterdir()] == ["Mine.md"]


def test_the_shipped_templates_are_clean():
    templates = REPO / "templates"
    assert not list(templates.rglob("ACLs-history")) and not list(templates.rglob(".TagsHere.json"))
    for note in templates.rglob("*.md"):
        text = note.read_text(encoding="utf-8")
        assert not text.startswith("---"), note  # no window place of PostFix
        assert "# Users" not in text, note  # no test people
    for folder in [p for p in templates.rglob("*") if p.is_dir()]:
        names = [p.name for p in folder.iterdir()]
        assert names, folder  # git keeps no empty folder
        assert ".gitkeep" not in names or names == [".gitkeep"], folder


# --- extras ---------------------------------------------------------------------------------

def test_no_extras_unless_asked(places):
    runner = _install(places)
    assert not any("install_autostart.py" in " ".join(c) for c in runner.commands)


def test_suntree_at_login(places):
    runner = _install(places, suntree=True)
    python = str(places.venv / "bin" / "python")
    assert [python, str(REPO / "examples" / "SunTree" / "install_autostart.py"), str(places.home)] in runner.commands


def test_markdown_previews_in_the_file_browsers(places):
    former = places.data / "thumbnailers" / "myos-markdown.thumbnailer"
    former.parent.mkdir(parents=True)
    former.write_text("[Thumbnailer Entry]\n")  # the same under the former name: would render twice
    _install(places)  # without asking for them: they belong to SEITON (2026-12-29)
    entry = (places.data / "thumbnailers" / "seiton-md.thumbnailer").read_text(encoding="utf-8")
    python = str(places.venv / "bin" / "python")
    # Quoted: the file browsers split Exec like a shell, a path with spaces broke apart (I10).
    assert f'Exec="{python}" "{REPO / "scripts" / "seiton_md_thumbnailer.py"}" %i %o %s' in entry
    assert f"TryExec={python}" in entry and "__REPO_ROOT__" not in entry
    assert not former.exists()


def test_no_markdown_previews_when_not_wanted(places):
    """--no-thumbnailer: none are set up, and those of an earlier install go."""
    entry = places.data / "thumbnailers" / "seiton-md.thumbnailer"
    _install(places, thumbnailer=False)
    assert not entry.exists()
    _install(places)
    assert entry.is_file()
    _install(places, thumbnailer=False)
    assert not entry.exists()


@pytest.mark.parametrize("arguments, wanted", [
    ([], True), (["--yes"], True), (["--thumbnailer"], True), (["--no-thumbnailer"], False)])
def test_the_previews_come_without_a_question(monkeypatch, arguments, wanted):
    seen, asked = [], []
    monkeypatch.setattr(inst, "ask_user", lambda question: asked.append(question) or False)
    monkeypatch.setattr(inst, "install", lambda places, options, **rest: seen.append(options))
    inst.main(arguments)
    assert seen[0].thumbnailer is wanted
    assert not any("preview" in question for question in asked)


# Mint 27, GNOME: the file browser starts thumbnailers in a sandbox without the home folder.

class Sudo(Runner):
    """Carries out what the installer does with sudo, below the test's own /usr/local."""

    def __init__(self, pillow=True, works=True):
        super().__init__(installed=inst.PACKAGES["apt"])
        self.pillow, self.works = pillow, works

    def __call__(self, command, quiet=False):
        code = super().__call__(command, quiet)
        if command[:2] == [inst.SYSTEM_PYTHON, "-I"]:
            return 0 if self.pillow else 1
        if command[0] == "sudo" and not self.works:
            return 1
        if command[:2] == ["sudo", "install"]:
            Path(command[-1]).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(command[-2], command[-1])
        if command[:2] == ["sudo", "rm"]:
            for path in map(Path, command[4:]):
                shutil.rmtree(path) if path.is_dir() else path.unlink()
        return code

    @property
    def sudo(self):
        return [c for c in self.commands if c[0] == "sudo"]


@pytest.fixture
def sandbox(monkeypatch):
    monkeypatch.setattr(inst, "sandboxed_browsers", lambda which: ["nemo"])


def _previews(places, runner, answer=True, **options):
    asked = []
    inst.install(places, inst.Options(dev=True, **options), run=runner,
                 ask=lambda question: asked.append(question) or answer,
                 which=lambda name: "/usr/bin/apt-get" if name == "apt-get" else None, programs=NoPrograms())
    return [q for q in asked if "sandbox" in q]


def _entries(places):
    return ((places.data / "thumbnailers" / "seiton-md.thumbnailer").is_file(),
            (places.system / "share" / "thumbnailers" / "seiton-md.thumbnailer").is_file())


@pytest.mark.parametrize("browser, library, content, wanted", [
    ("nemo", "libcinnamon-desktop.so.4", b"..bwrap..", ["nemo"]),
    ("nemo", "libcinnamon-desktop.so.4", b"....", []),
    ("nautilus", "libgnome-desktop-4.so.2", b"..bwrap..", ["nautilus"]),
    ("nemo", "libgnome-desktop-3.so.19", b"..bwrap..", [])])  # Mint 21.3: there, but Nemo's is another
def test_a_sandbox_is_told_by_the_file_browsers_library(tmp_path, browser, library, content, wanted):
    (tmp_path / library).write_bytes(content)
    assert inst.sandboxed_browsers(lambda name: name if name == browser else None, (str(tmp_path),)) == wanted


def test_for_a_sandboxed_browser_the_previews_go_to_the_system(places, sandbox):
    own = places.data / "thumbnailers" / "seiton-md.thumbnailer"
    own.parent.mkdir(parents=True)
    own.write_text("of an earlier install")  # would win over the system's
    assert len(_previews(places, Sudo())) == 1
    assert _entries(places) == (False, True)


def test_the_system_entry_names_where_the_files_lie():
    text = (REPO / "installer" / "seiton-md-system.thumbnailer").read_text(encoding="utf-8")
    script = inst._system_code(inst.Places.from_env(REPO)) / "scripts" / "seiton_md_thumbnailer.py"
    assert f"Exec={inst.SYSTEM_PYTHON} {script} %i %o %s" in text


def test_the_files_in_the_system_suffice_for_a_preview(places, sandbox, tmp_path):
    _previews(places, Sudo())
    note, picture = tmp_path / "n.md", tmp_path / "n.png"
    note.write_text("# Einkauf\nMilch\n")
    script = inst._system_code(places) / "scripts" / "seiton_md_thumbnailer.py"
    subprocess.run([sys.executable, str(script), str(note), str(picture), "128"], check=True, cwd=tmp_path,
                   env={"PATH": "/usr/bin", "HOME": "/nonexistent"})
    assert picture.read_bytes().startswith(b"\x89PNG")


def test_an_update_needs_sudo_only_when_the_renderer_changed(places, sandbox):
    _previews(places, Sudo())
    again = Sudo()
    assert _previews(places, again) == [] and again.sudo == []
    (inst._system_code(places) / "core" / "brand.py").write_text("old")
    changed = Sudo()
    assert len(_previews(places, changed)) == 1 and len(changed.sudo) == 1


def test_the_systems_pillow_comes_along(places, sandbox):
    runner = Sudo(pillow=False)
    _previews(places, runner)
    assert runner.sudo[0][-1] == "python3-pil"


@pytest.mark.parametrize("runner, answer, options", [
    (Sudo(), False, {}), (Sudo(works=False), True, {}), (Sudo(), True, {"system_packages": False})])
def test_without_sudo_the_entry_in_the_home_stays(places, sandbox, runner, answer, options):
    """Other file browsers without a sandbox still take it."""
    _previews(places, runner, answer, **options)
    assert _entries(places) == (True, False)


def test_uninstall_and_no_thumbnailer_clear_the_system_too(places, sandbox):
    for away in (lambda run: inst.uninstall(places, run=run, which=lambda name: None),
                 lambda run: _previews(places, run, thumbnailer=False)):
        _previews(places, Sudo())
        away(Sudo())
        assert _entries(places) == (False, False) and not inst._system_code(places).exists()
    nothing = Sudo()
    inst.uninstall(places, run=nothing, which=lambda name: None)
    assert nothing.sudo == []


def _failed(places, uri):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    folder = places.cache / "thumbnails" / "fail" / "gnome-thumbnail-factory"
    folder.mkdir(parents=True, exist_ok=True)
    mark = folder / f"{abs(hash(uri))}.png"
    mark.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"tEXt", b"Thumb::URI\0" + uri.encode()) + chunk(b"IEND", b""))
    return mark


def test_previews_that_failed_before_are_tried_again(places):
    note, other = _failed(places, "file:///home/o/Notiz%20A.md"), _failed(places, "file:///home/o/a.docx")
    broken = other.parent / "broken.png"
    broken.write_bytes(b"")
    _install(places)
    assert not note.exists() and other.exists() and broken.exists()


# --- the Headline (apps/Scope/Designdocument Headline.md) ---------------------------------------

def _install_on_cinnamon(places, **options):
    options.setdefault("dev", True)
    runner = Runner(installed=inst.PACKAGES["apt"])
    found = {"apt-get": "/usr/bin/apt-get", "cinnamon": "/usr/bin/cinnamon"}
    inst.install(places, inst.Options(**options), run=runner, ask=lambda question: False,
                 which=found.get, programs=NoPrograms())
    return runner


def test_the_headline_gets_a_launcher(places):
    _install(places)
    launcher = places.bin / "seiton-headline"
    assert launcher.is_file() and os.access(launcher, os.X_OK)
    assert str(places.venv / "bin" / "seiton-headline") in launcher.read_text(encoding="utf-8")


def test_a_menu_entry_opens_the_panel_to_pin_to_any_taskbar(places):
    _install(places)
    entry = (places.applications / "seiton-headline.desktop").read_text(encoding="utf-8")
    assert f"Exec={inst._quoted(places.bin / 'seiton-headline')} --panel" in entry and "Icon=seiton" in entry


def test_on_cinnamon_the_applet_comes_along(places):
    _install_on_cinnamon(places)
    applet = places.data / "cinnamon" / "applets" / "seiton-headline@seiton"
    script = (applet / "applet.js").read_text(encoding="utf-8")
    assert f'const LAUNCHER = "{places.bin / "seiton-headline"}";' in script and "__LAUNCHER__" not in script
    assert (applet / "metadata.json").is_file() and (applet / "icon.svg").is_file()
    # the Headline's sign is SEITON's box with its letters (Scope has the folder; 2026-12-23)
    assert (applet / "icon.svg").read_bytes() == (REPO / "assets" / "brand" / "seiton-icon.svg").read_bytes()


def test_without_cinnamon_no_applet(places):
    _install(places)
    assert not (places.data / "cinnamon").exists()


def test_the_headline_at_login_only_when_asked(places):
    _install(places)
    login = places.config.parent / "autostart" / "seiton-headline.desktop"
    assert not login.exists()
    _install(places, headline=True)
    assert f"Exec={inst._quoted(places.bin / 'seiton-headline')}\n" in login.read_text(encoding="utf-8")


def test_uninstall_takes_the_headline_away(places):
    _install_on_cinnamon(places, headline=True)
    inst.uninstall(places, run=Runner())
    assert not (places.bin / "seiton-headline").exists()
    assert not (places.data / "cinnamon" / "applets" / "seiton-headline@seiton" / "applet.js").exists()
    assert not (places.config.parent / "autostart" / "seiton-headline.desktop").exists()


def test_the_applet_is_valid_javascript():
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        pytest.skip("no node to check the syntax")
    script = REPO / "apps" / "Headline" / "cinnamon" / "seiton-headline@seiton" / "applet.js"
    assert subprocess.run([node, "--check", str(script)], capture_output=True).returncode == 0


# --- the time tracking (Designdocument Time.md; Headline.md, 3a) ----------------------------

def test_the_time_screen_and_the_clock_get_launchers(places):
    _install(places)
    for name in ("seiton-time", "seiton-clock"):
        launcher = places.bin / name
        assert launcher.is_file() and os.access(launcher, os.X_OK)
        assert str(places.venv / "bin" / name) in launcher.read_text(encoding="utf-8")


def test_the_clock_registers_as_the_headlines_widget(places, monkeypatch):
    import json
    monkeypatch.setenv("XDG_RUNTIME_DIR", "/run/user/4711")
    _install(places)
    registration = json.loads((places.config / "headline" / "widgets" / "clock.json").read_text(encoding="utf-8"))
    assert registration["folder"] == "/run/user/4711/seiton-clock"
    assert registration["open"] == [str(places.bin / "seiton-time")]
    assert set(registration["commands"]) == {"start", "stop"}
    assert registration["icon"] == "stopwatch"  # greyed in the Headline while no clock runs


def test_the_clock_at_login_only_when_asked(places):
    login = places.config.parent / "autostart" / "seiton-clock.desktop"
    _install(places)
    assert not login.exists()
    _install(places, clock=True)
    assert f"Exec={inst._quoted(places.bin / 'seiton-clock')}\n" in login.read_text(encoding="utf-8")
    inst.uninstall(places, run=Runner())
    assert not login.exists()


def test_the_clock_at_login_brings_the_headline(places):
    # O1 (review 2026-11-18): the clock learns the active project from the Headline only.
    _install(places, clock=True)
    assert (places.config.parent / "autostart" / "seiton-headline.desktop").is_file()


def test_uninstall_takes_the_registration_away(places):
    _install(places)
    inst.uninstall(places, run=Runner())
    assert not (places.config / "headline" / "widgets" / "clock.json").exists()
    assert not (places.bin / "seiton-time").exists() and not (places.bin / "seiton-clock").exists()


# --- uninstalling ---------------------------------------------------------------------------

def test_uninstall_takes_what_it_wrote_and_keeps_settings_and_templates(places):
    _install(places, thumbnailer=True)
    places.config.mkdir(parents=True, exist_ok=True)
    (places.config / "seiton.conf").write_text("[General]\n")
    runner = Runner()
    inst.uninstall(places, run=runner)
    assert not (places.bin / "seiton").exists() and not (places.applications / "seiton.desktop").exists()
    assert not (places.data / "thumbnailers" / "seiton-md.thumbnailer").exists()
    assert not places.venv.exists() and not places.manifest.exists()
    assert (places.templates / "Standard").is_dir() and (places.config / "seiton.conf").exists()
    assert any("--remove" in c for c in runner.commands)  # SunTree's login entry, if any


def test_uninstall_takes_nothing_it_did_not_write(places):
    _install(places)
    stranger = places.bin / "something-else"
    stranger.write_text("not ours")
    inst.uninstall(places, run=Runner())
    assert stranger.exists()


# --- the entry --------------------------------------------------------------------------------

def test_install_sh_hands_over_to_the_installer():
    text = (REPO / "install.sh").read_text(encoding="utf-8")
    assert "installer/seiton_install.py" in text and "myos_core" not in text
    assert os.access(REPO / "install.sh", os.X_OK)


def test_the_settings_under_the_former_name_come_over_first(places):
    """"docs/Prüfung 2026-11-18.md", D5/P2: the installer made ~/.config/seiton before the old
    settings could move there."""
    from core import brand

    old = places.config.parent / brand.LEGACY_CONFIG_DIRS[0]
    old.mkdir(parents=True)
    (old / "Identity.md").write_text("Names: Oliver\n", encoding="utf-8")
    _install(places)
    assert (places.config / "Identity.md").read_text(encoding="utf-8") == "Names: Oliver\n"
    assert not old.exists()


def test_a_half_made_venv_is_made_anew(places):
    """"docs/Prüfung 2026-11-18.md", I3: a venv without pip (python3-venv was missing at the
    first run) stopped every later run."""
    (places.venv / "bin").mkdir(parents=True)
    places.python.write_text("")  # bin/python, but no pip
    runner = _install(places)
    made = [c for c in runner.commands if c[1:3] == ["-m", "venv"]]
    assert made and "--clear" in made[0]


def test_libfuse2_under_its_new_debian_name_counts():
    """"docs/Prüfung 2026-11-18.md", I12: Ubuntu 24.04, Mint 22, Debian 13 call it libfuse2t64."""
    runner = Runner(installed=[p for p in inst.PACKAGES["apt"] if p != "libfuse2"] + ["libfuse2t64"])
    assert "libfuse2" not in inst.missing_packages("apt", runner)
    assert "libfuse2" in inst.missing_packages("apt", Runner(installed=[]))


def test_an_update_does_not_ask_again_for_what_starts_at_login(places, monkeypatch, capsys):
    """"docs/Prüfung 2026-11-18.md", I6: answering N at an update left it starting anyway."""
    entry = places.config.parent / "autostart" / f"{inst.HEADLINE}.desktop"
    entry.parent.mkdir(parents=True)
    entry.write_text("[Desktop Entry]\n")
    asked = []
    assert inst.wanted_at_login(False, "Also the Headline at login?", entry,
                                ask=lambda q: asked.append(q) or False) is True
    assert asked == [] and str(entry) in capsys.readouterr().out
    entry.unlink()
    assert inst.wanted_at_login(False, "Also the Headline at login?", entry,
                                ask=lambda q: asked.append(q) or False) is False
    assert asked == ["Also the Headline at login?"]


# --- on request: making PDF, Word, slides from Markdown (seiton render) ----------------------

def test_every_manager_knows_what_render_needs():
    for manager, packages in inst.RENDER_PACKAGES.items():
        text = " ".join(packages)
        assert "pandoc" in text, manager  # the converter
        assert "luatex" in text, manager  # lualatex: Unicode fonts
        assert "latexrecommended" in text.replace("-", ""), manager  # xcolor and the like Pandoc's PDF needs


def _render_install(places, runner, render=True, asked=None, pandoc_says=None, monkeypatch=None):
    if pandoc_says is not None:
        monkeypatch.setattr(inst, "pandoc_problem", lambda: pandoc_says)
    inst.install(places, inst.Options(render=render, dev=True), run=runner,
                 ask=lambda q: (asked.append(q) if asked is not None else None) or True,
                 which=lambda name: "/usr/bin/apt-get" if name == "apt-get" else None)


def test_render_installs_only_its_missing_packages_after_asking(places, monkeypatch):
    runner = Runner(installed=inst.PACKAGES["apt"] + ["pandoc", "texlive-luatex"])
    asked = []
    _render_install(places, runner, asked=asked, pandoc_says="", monkeypatch=monkeypatch)
    lines = [c for c in runner.commands if c[:3] == ["sudo", "apt-get", "install"]]
    assert lines == [["sudo", "apt-get", "install", "-y", "texlive-latex-recommended"]]
    assert any("texlive-latex-recommended" in q for q in asked)


def test_without_render_its_packages_stay_away(places):
    runner = _install(places, Runner(installed=inst.PACKAGES["apt"]))
    assert not any("pandoc" in " ".join(c) for c in runner.commands if c[0] == "sudo")


def test_a_pandoc_too_old_is_said_with_where_to_get_a_new_one(places, monkeypatch, capsys):
    runner = Runner(installed=inst.PACKAGES["apt"] + inst.RENDER_PACKAGES["apt"])
    _render_install(places, runner, pandoc_says="Pandoc 2.9 is too old, 3.0 or newer is needed. "
                    "The current version is at https://pandoc.org/installing.html.", monkeypatch=monkeypatch)
    assert "https://pandoc.org/installing.html" in capsys.readouterr().out


def test_without_libreoffice_it_says_what_odp_needs(places, monkeypatch, capsys):
    # LibreOffice is not installed for it (large, and ODT needs only Pandoc): it is said
    runner = Runner(installed=inst.PACKAGES["apt"] + inst.RENDER_PACKAGES["apt"])
    _render_install(places, runner, pandoc_says="", monkeypatch=monkeypatch)
    assert "LibreOffice" in capsys.readouterr().out
    assert not any("libreoffice" in " ".join(c) for c in runner.commands if c[0] == "sudo")


def test_with_libreoffice_nothing_is_said_of_it(places, monkeypatch, capsys):
    runner = Runner(installed=inst.PACKAGES["apt"] + inst.RENDER_PACKAGES["apt"])
    monkeypatch.setattr(inst, "pandoc_problem", lambda: "")
    inst.install(places, inst.Options(render=True, dev=True), run=runner, ask=lambda q: True,
                 which=lambda name: f"/usr/bin/{name}" if name in ("apt-get", "soffice") else None)
    assert "LibreOffice" not in capsys.readouterr().out


def test_render_is_asked_only_while_something_is_missing():
    complete = Runner(installed=inst.RENDER_PACKAGES["apt"])
    complete.manager = "apt"
    assert inst.render_missing("apt", complete) == []
    lacking = Runner(installed=["pandoc"])
    lacking.manager = "apt"
    assert inst.render_missing("apt", lacking) == ["texlive-latex-recommended", "texlive-luatex"]


# --- reveal.js for slides without internet (with --render) -----------------------------------

def _tarball(files):
    import base64
    import hashlib
    import io
    import tarfile
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    raw = buf.getvalue()
    return raw, "sha512-" + base64.b64encode(hashlib.sha512(raw).digest()).decode()


def test_reveal_js_is_fetched_checked_and_laid_down(places, monkeypatch):
    raw, integrity = _tarball({"package/dist/reveal.js": b"reveal", "package/LICENSE": b"MIT"})
    monkeypatch.setattr(inst, "REVEAL_VERSIONS", {"6.0.2": integrity})
    fetched = []
    inst.reveal_js(places, fetch=lambda url: fetched.append(url) or raw)
    assert fetched == ["https://registry.npmjs.org/reveal.js/-/reveal.js-6.0.2.tgz"]
    assert (places.own / "reveal.js" / "6.0.2" / "dist" / "reveal.js").read_bytes() == b"reveal"
    inst.reveal_js(places, fetch=lambda url: fetched.append(url) or raw)
    assert len(fetched) == 1  # there already: not fetched again


def test_a_reveal_js_that_does_not_match_its_checksum_is_not_laid_down(places, monkeypatch, capsys):
    raw, _ = _tarball({"package/dist/reveal.js": b"changed on the way"})
    monkeypatch.setattr(inst, "REVEAL_VERSIONS", {"6.0.2": "sha512-AAAA"})
    inst.reveal_js(places, fetch=lambda url: raw)
    assert not (places.own / "reveal.js" / "6.0.2").exists()
    assert "checksum" in capsys.readouterr().out


def test_a_reveal_js_that_reaches_outside_its_folder_is_refused(places, monkeypatch):
    raw, integrity = _tarball({"package/dist/reveal.js": b"x", "package/../../evil": b"x"})
    monkeypatch.setattr(inst, "REVEAL_VERSIONS", {"6.0.2": integrity})
    inst.reveal_js(places, fetch=lambda url: raw)
    assert not (places.own / "evil").exists() and not (places.own / "reveal.js" / "6.0.2").exists()


def test_without_network_it_says_so_and_goes_on(places, monkeypatch, capsys):
    def offline(url):
        raise OSError("no network")
    inst.reveal_js(places, fetch=offline)
    assert "reveal.js" in capsys.readouterr().out


def test_both_majors_are_known_for_old_and_new_pandocs():
    assert {v.split(".")[0] for v in inst.REVEAL_VERSIONS} == {"5", "6"}


def test_uninstall_takes_reveal_js_too(places):
    (places.own / "reveal.js" / "6.0.2" / "dist").mkdir(parents=True)
    inst.uninstall(places, run=Runner())
    assert not (places.own / "reveal.js").exists()


# --- the applet in Cinnamon's panel, right after the start menu (2026-12-13) ---------------------

@pytest.fixture(autouse=True)
def _no_real_desktop(monkeypatch):
    """No test may change the desktop it runs on: gsettings is a dict here."""
    store = {"org.cinnamon enabled-applets": "['panel1:left:0:menu@cinnamon.org:77', "
                                               "'panel1:left:1:separator@cinnamon.org:78', "
                                               "'panel1:left:2:grouped-window-list@cinnamon.org:79', "
                                               "'panel1:right:0:systray@cinnamon.org:80']",
             "org.cinnamon next-applet-id": "92"}
    monkeypatch.setattr(inst, "_gsettings_get", lambda schema, key: store.get(f"{schema} {key}"))
    monkeypatch.setattr(inst, "_gsettings_set", lambda schema, key, value: store.__setitem__(f"{schema} {key}", value) or True)
    return store


MENU = "panel1:left:0:menu@cinnamon.org:77"


def test_the_applet_goes_right_after_the_start_menu():
    applets = [MENU, "panel1:left:1:separator@cinnamon.org:78", "panel1:left:2:grouped-window-list@cinnamon.org:79",
               "panel1:right:0:systray@cinnamon.org:80"]
    placed, next_id = inst.with_applet(applets, "seiton-headline@seiton", 92)
    assert placed == [MENU, "panel1:left:1:seiton-headline@seiton:92", "panel1:left:2:separator@cinnamon.org:78",
                      "panel1:left:3:grouped-window-list@cinnamon.org:79", "panel1:right:0:systray@cinnamon.org:80"]
    assert next_id == 93


def test_an_applet_already_there_stays_where_it_is():
    applets = [MENU, "panel1:right:4:seiton-headline@seiton:60"]
    assert inst.with_applet(applets, "seiton-headline@seiton", 92) is None


def test_without_a_start_menu_it_goes_first():
    placed, _next = inst.with_applet(["panel1:left:0:grouped-window-list@cinnamon.org:79"], "seiton-headline@seiton", 5)
    assert placed == ["panel1:left:0:seiton-headline@seiton:5", "panel1:left:1:grouped-window-list@cinnamon.org:79"]


def test_installing_on_cinnamon_puts_the_button_into_the_panel(places, _no_real_desktop):
    from core.settings import Settings
    assert Settings().set("Headline/place", "taskbar")  # it is to live there
    _install_on_cinnamon(places)
    applets = _no_real_desktop["org.cinnamon enabled-applets"]
    assert "'panel1:left:1:seiton-headline@seiton:92'" in applets and "'panel1:left:2:separator@cinnamon.org:78'" in applets
    assert _no_real_desktop["org.cinnamon next-applet-id"] == "93"
    _install_on_cinnamon(places)  # again: once only
    assert _no_real_desktop["org.cinnamon enabled-applets"].count("seiton-headline@seiton") == 1


def test_at_the_top_edge_alone_no_button_goes_into_the_panel(places, _no_real_desktop):
    _install_on_cinnamon(places)  # Headline/place: top, as it starts
    assert "seiton-headline" not in _no_real_desktop["org.cinnamon enabled-applets"]


def test_uninstall_takes_the_button_out_of_the_panel(places, _no_real_desktop):
    from core.settings import Settings
    assert Settings().set("Headline/place", "both")
    _install_on_cinnamon(places)
    assert "seiton-headline" in _no_real_desktop["org.cinnamon enabled-applets"]
    inst.uninstall(places, run=Runner(), which={"cinnamon": "/usr/bin/cinnamon"}.get)
    applets = _no_real_desktop["org.cinnamon enabled-applets"]
    assert "seiton-headline" not in applets and "'panel1:left:1:separator@cinnamon.org:78'" in applets


def test_no_test_reaches_the_real_programs():
    """The guard in conftest.py: the real programs are never seen (2026-12-27)."""
    assert inst.Programs().running() == []
    with pytest.raises(AssertionError):
        inst.Programs().stop(1)
