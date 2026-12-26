from __future__ import annotations

import configparser
import os
import re
from pathlib import Path
from typing import Optional

from core.desk import DeskConfig, env_flag_is_true
from core.desktop_backends.base import BackendStepResult, DesktopState
from core.desktop_backends.command import (WALLPAPER_MISSING, CommandDesktopBackend, data_dirs, is_installed,
                                          not_installed, plain_path)
from core.brand import getenv

# Plasma writes only what differs from its defaults. A Plasma never changed has no
# LookAndFeelPackage and no wallpaper Image: they are in kdedefaults/ (written from the
# look-and-feel package at login) and in that package's contents/defaults (Plasma 6.8).
_CONTAINMENT_RE = re.compile(r"^Containments\]\[(\d+)$")
_IMAGE_SECTION = "Containments][{}][Wallpaper][org.kde.image][General"
_DEFAULT_WALLPAPER = "Next"  # Plasma's own, when a look-and-feel package names none


def _config_home() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def _ini(path: Path) -> Optional[configparser.ConfigParser]:
    """The file read as KDE writes it; None when it is missing or cannot be read."""
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str
    try:
        return parser if parser.read([str(path)], encoding="utf-8") else None
    except (configparser.Error, OSError, UnicodeDecodeError):
        return None


def _value(parser: Optional[configparser.ConfigParser], section: str, key: str) -> str:
    return parser.get(section, key, fallback="").strip() if parser is not None else ""


def _places(kind: str) -> list[Path]:
    return [place / kind for place in data_dirs()]


def _wallpaper_package(path: Path) -> bool:
    return path.is_dir() and ((path / "contents" / "images").is_dir() or (path / "metadata.json").is_file()
                              or (path / "metadata.desktop").is_file())


class KdeDesktopBackend(CommandDesktopBackend):
    """
    KDE adapter for Desk runtime operations.

    Commands are capability-gated by environment flags so the backend can be
    enabled safely in incremental rollout.
    """

    name = "kde"
    timeout_key = "DESK_KDE_TIMEOUT_S"  # MYOS_DESK_KDE_TIMEOUT_S

    def __init__(self) -> None:
        super().__init__()
        self.enable_theme = env_flag_is_true(getenv("DESK_KDE_THEME_ENABLE", "1"))
        self.enable_wallpaper = env_flag_is_true(getenv("DESK_KDE_WALLPAPER_ENABLE", "1"))
        self.enable_recent_policy = env_flag_is_true(getenv("DESK_KDE_RECENT_ENABLE", "0"))

    def capture(self) -> Optional[DesktopState]:
        """Look-and-feel package, Plasma style and wallpaper from the KDE config files, with
        Plasma's defaults for what was never changed."""
        config = _config_home()
        names = ("kdeglobals", "plasmarc", "plasma-org.kde.plasma.desktop-appletsrc")
        if any((config / name).exists() and _ini(config / name) is None for name in names):
            return None  # a broken file: better nothing than a wrong desktop
        globals_, plasmarc, applets = (_ini(config / name) for name in names)
        defaults = config / "kdedefaults"
        package = self._read_text(defaults / "package")
        if globals_ is None and plasmarc is None and applets is None and not package:
            return None
        theme = _value(globals_, "KDE", "LookAndFeelPackage") or package
        panel = _value(plasmarc, "Theme", "name") or _value(_ini(defaults / "plasmarc"), "Theme", "name")
        wallpaper = self._captured_wallpaper(applets)
        if wallpaper is None:
            wallpaper = self._default_wallpaper(theme)
        return DesktopState(theme=theme, wallpaper=wallpaper, panel_theme=panel)

    @staticmethod
    def _read_text(path: Path) -> str:
        try:
            return path.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeDecodeError):
            return ""

    @staticmethod
    def _captured_wallpaper(applets: Optional[configparser.ConfigParser]) -> Optional[str]:
        """The picture of the first desktop; "" when it shows no picture, None when it
        shows Plasma's default picture (or there is no desktop to read)."""
        if applets is None:
            return None
        # Desktops belong to an activity; panels and the tray have none.
        desktops = sorted(int(m.group(1)) for m in map(_CONTAINMENT_RE.match, applets.sections())
                          if m and applets.get(m.string, "activityId", fallback="").strip())
        for number in desktops:
            section = f"Containments][{number}"
            if applets.get(section, "wallpaperplugin", fallback="org.kde.image") != "org.kde.image":
                return ""  # a colour or a slideshow: no single picture to keep
            image = _value(applets, _IMAGE_SECTION.format(number), "Image")
            if image:
                path = plain_path(image)
                return path.rstrip("/") or path
            return None
        return None

    @staticmethod
    def _default_wallpaper(theme: str) -> str:
        """The look-and-feel package's wallpaper ([Wallpaper] Image in contents/defaults)."""
        name = ""
        if theme:
            for place in _places("plasma/look-and-feel"):
                found = _ini(place / theme / "contents" / "defaults")
                if found is not None:
                    name = _value(found, "Wallpaper", "Image")
                    break
        name = name or _DEFAULT_WALLPAPER
        if name.startswith(("/", "file://")):
            return plain_path(name).rstrip("/")
        if "/" in name or name.startswith("."):
            return ""
        for place in _places("wallpapers"):
            if _wallpaper_package(place / name):
                return str(place / name)
        return ""

    def _is_wallpaper(self, path: Path) -> bool:
        return path.is_file() or _wallpaper_package(path)

    def apply_theme(self, config: DeskConfig, *, dry_run: bool = True) -> BackendStepResult:
        preset, skipped = self._checked_theme(config)
        if skipped is not None:
            return skipped
        if not self.enable_theme:
            return BackendStepResult(ok=True, message="theme skipped (capability disabled)")
        if is_installed(preset, _places("plasma/look-and-feel")) is False:
            return not_installed("theme", preset)
        return self._run_command(["lookandfeeltool", "-a", preset], dry_run=dry_run, label="theme")

    def apply_panel_theme(self, config: DeskConfig, *, dry_run: bool = True) -> BackendStepResult:
        """The Plasma style: panel, menus, notifications."""
        name, skipped = self._checked_theme(config, config.panel_theme or "", label="panel theme")
        if skipped is not None:
            return skipped
        if not self.enable_theme:
            return BackendStepResult(ok=True, message="panel theme skipped (capability disabled)")
        if is_installed(name, _places("plasma/desktoptheme")) is False:
            return not_installed("panel theme", name)
        return self._run_command(["plasma-apply-desktoptheme", name], dry_run=dry_run, label="panel theme")

    def apply_wallpaper(self, config: DeskConfig, *, dry_run: bool = True) -> BackendStepResult:
        wallpaper, error = self._resolve_wallpaper_path(config)
        if error:
            return BackendStepResult(ok=error == WALLPAPER_MISSING, message=error)
        if not wallpaper:
            return BackendStepResult(ok=True, message="wallpaper skipped (no path/preset)")
        if not self.enable_wallpaper:
            return BackendStepResult(ok=True, message="wallpaper skipped (capability disabled)")
        return self._run_command(["plasma-apply-wallpaperimage", wallpaper], dry_run=dry_run, label="wallpaper")

    def apply_dock(self, config: DeskConfig, *, dry_run: bool = True) -> BackendStepResult:
        if config.taskbar is None:
            return BackendStepResult(ok=True, message="taskbar skipped (none set)")
        # Plasma keeps its launchers in plasma-org.kde.plasma.desktop-appletsrc and takes
        # changes only through its scripting API; not built yet (no KDE to try it on).
        return BackendStepResult(ok=True, message="taskbar skipped (not supported on kde yet)")

    def apply_recent_policy(self, config: DeskConfig, *, dry_run: bool = True) -> BackendStepResult:
        policy = str(config.recent_policy or "").strip()
        if not policy:
            return BackendStepResult(ok=True, message="recent policy skipped (none)")
        if not self.enable_recent_policy:
            return BackendStepResult(ok=True, message="recent policy skipped (capability disabled)")
        return BackendStepResult(ok=True, message=f"recent policy not used yet ({policy})")

    def rollback(
        self,
        config: DeskConfig,
        *,
        applied_steps: list[str],
        dry_run: bool = True,
    ) -> BackendStepResult:
        if not applied_steps:
            return BackendStepResult(ok=True, message="rollback skipped (no applied steps)")
        return BackendStepResult(ok=True, message=f"rollback noop ({','.join(applied_steps)})")

