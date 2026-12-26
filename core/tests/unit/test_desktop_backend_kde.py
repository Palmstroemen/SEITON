"""KDE Plasma desk backend (core/desktop_backends/kde.py), as found on Plasma 6.8.1 (Fedora 45
test VM, 30 November 2026): Plasma writes only what differs from its defaults, its wallpapers
are packages (folders), the Plasma style is the panel theme, and a Desk.md from Mint names
themes that are not there.

A small Plasma is built in tmp_path; subprocess is always faked: tests never change the
real desktop."""

import subprocess
from pathlib import Path

import pytest

from core.brand import META_DIR
from core.desk import DeskConfig
from core.desk_runtime import DeskRuntime, DeskRuntimeSettings
from core.desktop_backends.base import DesktopState
from core.desktop_backends.kde import KdeDesktopBackend

FEDORA = "org.fedoraproject.fedora.desktop"
APPLETS = "plasma-org.kde.plasma.desktop-appletsrc"


class Plasma:
    def __init__(self, root: Path) -> None:
        self.config = root / "config"
        self.data = root / "share"
        self.config.mkdir(parents=True)
        (self.config / "kdedefaults").mkdir()

    def write(self, name: str, text: str) -> None:
        place = self.config / name
        place.parent.mkdir(parents=True, exist_ok=True)
        place.write_text(text, encoding="utf-8")

    def look_and_feel(self, name: str, defaults: str = "") -> None:
        contents = self.data / "plasma" / "look-and-feel" / name / "contents"
        contents.mkdir(parents=True)
        (contents / "defaults").write_text(defaults, encoding="utf-8")

    def wallpaper(self, name: str) -> Path:
        package = self.data / "wallpapers" / name
        (package / "contents" / "images").mkdir(parents=True)
        (package / "contents" / "images" / "1920x1080.png").write_bytes(b"png")
        return package

    def plasma_style(self, name: str) -> None:
        (self.data / "plasma" / "desktoptheme" / name).mkdir(parents=True)

    def fresh_fedora(self) -> None:
        """A Plasma nobody changed yet, as Fedora 45 leaves it."""
        self.write("kdedefaults/package", FEDORA)
        self.write("kdedefaults/plasmarc", "[Theme]\nname=breeze-dark\n")
        self.write("kdeglobals", "[KDE]\ncontrast=4\n")
        self.write(APPLETS, "[Containments][1]\nactivityId=6ea1e79b\nformfactor=0\nplugin=org.kde.plasma.folder\n"
                            "wallpaperplugin=org.kde.image\n\n"
                            "[Containments][2]\nactivityId=\nformfactor=2\nplugin=org.kde.panel\n")
        self.look_and_feel(FEDORA, "[kdeglobals][KDE]\nwidgetStyle=Breeze\n\n[Wallpaper]\nImage=Fedora\n")
        self.wallpaper("Fedora")
        self.plasma_style("default")
        self.plasma_style("breeze-dark")


@pytest.fixture
def plasma(monkeypatch, tmp_path):
    found = Plasma(tmp_path / "plasma")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(found.config))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "plasma" / "home-share"))
    monkeypatch.setenv("XDG_DATA_DIRS", str(found.data))
    return found


class Commands:
    def __init__(self) -> None:
        self.calls = []

    def run(self, argv, **_kwargs):
        self.calls.append(list(argv))
        return subprocess.CompletedProcess(argv, 0, "", "")


@pytest.fixture
def commands(monkeypatch):
    fake = Commands()
    monkeypatch.setattr("core.desktop_backends.command.subprocess.run", fake.run)
    monkeypatch.setattr("core.desktop_backends.command.shutil.which", lambda name: "/usr/bin/" + name)
    return fake


def _config(tmp_path: Path, **values) -> DeskConfig:
    data = {"Desk": {key: [value] for key, value in values.items()}}
    return DeskConfig.from_data(tmp_path / "Projekt" / META_DIR / "Desk.md", data)


# --- reading the desktop ---------------------------------------------------------------------

def test_a_plasma_nobody_changed_is_read_from_its_defaults(plasma):
    """Else the user's own desktop is never kept and does not come back outside the projects."""
    plasma.fresh_fedora()

    assert KdeDesktopBackend().capture() == DesktopState(
        theme=FEDORA, wallpaper=str(plasma.data / "wallpapers" / "Fedora"), panel_theme="breeze-dark")


def test_what_the_user_chose_wins_over_the_defaults(plasma):
    plasma.fresh_fedora()
    plasma.write("kdeglobals", "[KDE]\nLookAndFeelPackage=org.kde.breezedark.desktop\n")
    plasma.write("plasmarc", "[Theme]\nname=breeze-light\n")
    altai = plasma.wallpaper("Altai")
    plasma.write(APPLETS, (plasma.config / APPLETS).read_text()
                 + f"\n[Containments][1][Wallpaper][org.kde.image][General]\nImage=file://{altai}/\n")

    assert KdeDesktopBackend().capture() == DesktopState(
        theme="org.kde.breezedark.desktop", wallpaper=str(altai), panel_theme="breeze-light")


def test_the_wallpaper_is_the_desktops_not_a_panels(plasma):
    plasma.fresh_fedora()
    plasma.write(APPLETS, "[Containments][1]\nactivityId=\nplugin=org.kde.panel\n\n"
                          "[Containments][1][Wallpaper][org.kde.image][General]\nImage=file:///panel.png\n\n"
                          "[Containments][7]\nactivityId=abc\nplugin=org.kde.plasma.folder\n\n"
                          "[Containments][7][Wallpaper][org.kde.image][General]\nImage=file:///home/u/Garten.jpg\n")

    assert KdeDesktopBackend().capture().wallpaper == "/home/u/Garten.jpg"


def test_a_desktop_without_a_picture_keeps_no_wallpaper(plasma):
    """A plain colour or a slideshow: there is no one picture to keep."""
    plasma.fresh_fedora()
    plasma.write(APPLETS, "[Containments][1]\nactivityId=abc\nwallpaperplugin=org.kde.color\n")

    assert KdeDesktopBackend().capture().wallpaper == ""


def test_without_a_wallpaper_in_its_look_and_feel_plasmas_own_is_taken(plasma):
    plasma.fresh_fedora()
    (plasma.data / "plasma" / "look-and-feel" / FEDORA / "contents" / "defaults").write_text("", encoding="utf-8")
    nothing = KdeDesktopBackend().capture().wallpaper
    next_ = plasma.wallpaper("Next")

    assert nothing == "" and KdeDesktopBackend().capture().wallpaper == str(next_)


def test_a_broken_config_file_gives_nothing_rather_than_a_wrong_desktop(plasma):
    plasma.fresh_fedora()
    plasma.write("plasmarc", "[Theme\nname=x\n")

    assert KdeDesktopBackend().capture() is None


# --- setting it ------------------------------------------------------------------------------

def test_a_look_and_feel_that_is_not_installed_is_skipped(plasma, commands, tmp_path):
    """A Desk.md from Mint on KDE (VM: "Unable to find the theme named Mint-Y-Aqua")."""
    plasma.look_and_feel("org.kde.breezedark.desktop")
    backend = KdeDesktopBackend()

    skipped = backend.apply_theme(_config(tmp_path, themepreset="Mint-Y-Aqua"), dry_run=False)
    applied = backend.apply_theme(_config(tmp_path, themepreset="org.kde.breezedark.desktop"), dry_run=False)

    assert skipped.ok and "not installed" in skipped.message
    assert applied.message == "theme applied"
    assert commands.calls == [["lookandfeeltool", "-a", "org.kde.breezedark.desktop"]]


def test_the_panel_theme_is_the_plasma_style(plasma, commands, tmp_path):
    plasma.plasma_style("breeze-dark")
    backend = KdeDesktopBackend()

    assert backend.apply_panel_theme(_config(tmp_path, paneltheme="breeze-dark"), dry_run=False).message \
        == "panel theme applied"
    skipped = backend.apply_panel_theme(_config(tmp_path, paneltheme="Mint-Y-Dark-Aqua"), dry_run=False)
    assert skipped.ok and "not installed" in skipped.message
    assert backend.apply_panel_theme(_config(tmp_path, paneltheme="-x"), dry_run=False).ok is False
    assert commands.calls == [["plasma-apply-desktoptheme", "breeze-dark"]]


def test_a_wallpaper_package_is_a_wallpaper(plasma, commands, tmp_path):
    package = plasma.wallpaper("Altai")
    empty = tmp_path / "leer"
    empty.mkdir()
    backend = KdeDesktopBackend()

    assert backend.apply_wallpaper(_config(tmp_path, wallpaperpath=str(package)), dry_run=False).message \
        == "wallpaper applied"
    assert commands.calls == [["plasma-apply-wallpaperimage", str(package)]]
    assert "missing" in backend.apply_wallpaper(_config(tmp_path, wallpaperpath=str(empty)), dry_run=False).message


def test_a_desk_from_mint_still_sets_what_fits_on_kde(plasma, commands, tmp_path):
    """Before: the unknown theme failed the step and nothing after it was set."""
    plasma.fresh_fedora()
    picture = tmp_path / "Projekt" / "garten.jpg"
    picture.parent.mkdir()
    picture.write_bytes(b"jpg")
    desk = tmp_path / "Projekt" / META_DIR / "Desk.md"
    desk.parent.mkdir()
    desk.write_text(f"# Desk\nThemePreset: Mint-Y-Aqua\nPanelTheme: Mint-Y-Dark-Aqua\nWallpaperPath: {picture}\n",
                    encoding="utf-8")
    settings = DeskRuntimeSettings(enabled=True, dry_run=False, backend_name="kde", include_root_desk=False,
                                   prefer_filter_desk=True, fallback_profile=None)

    result = DeskRuntime(settings=settings, backend=KdeDesktopBackend()).handle_context(tmp_path / "Projekt")

    assert result["ok"] and result["reason"] == "applied"
    assert commands.calls == [["plasma-apply-wallpaperimage", str(picture)]]
