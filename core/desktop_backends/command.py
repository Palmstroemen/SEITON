"""
command.py - shared base of desktop backends that run commands (KDE tools, gsettings).

Commands are argv lists (never a shell); values from a project's Desk.md are checked
before they reach a command.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path

from core.brand import getenv
from typing import Iterable, Optional, Sequence
from urllib.parse import unquote, urlparse

from core.desk import DeskConfig
from core.desktop_backends.base import BackendStepResult, DesktopBackend

# Theme names as desktops use them ("Mint-Y-Dark-Aqua", "Breeze Dark", "org.kde.breeze").
# Security: no leading "-" (would be read as an option), no quotes or control characters.
_THEME_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._+()-]{0,99}$")


def is_safe_theme_name(name: str) -> bool:
    return bool(_THEME_NAME_RE.match(str(name or "")))


# Programs in the taskbar: .desktop ids, Cinnamon adds ":flatpak" for Flatpak apps.
# Security: no leading "-", no path separators, quotes, spaces or control characters.
_APP_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,150}\.desktop(:[a-z]{1,20})?$")


def is_safe_app_id(app: str) -> bool:
    return bool(_APP_ID_RE.match(str(app or "")))


def plain_path(value: str) -> str:
    """A wallpaper as a plain path: KDE and GNOME store file:// URIs."""
    text = str(value or "").strip()
    if text.startswith("file://"):
        return unquote(urlparse(text).path)
    return text


# A wallpaper file that is not there: skipped, not failed (Designdocument Desk, 12).
WALLPAPER_MISSING = "wallpaper skipped (file missing)"


def data_dirs() -> list[Path]:
    """Where desktops look for themes and wallpapers: XDG_DATA_HOME, then XDG_DATA_DIRS."""
    home = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    system = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    return [Path(home)] + [Path(part) for part in system.split(":") if part]


def is_installed(name: str, places: Iterable[Path], inside: str = "") -> Optional[bool]:
    """Whether a theme of this name is in one of the places (as places/name[/inside]).
    None when none of the places exists: then nothing can be told and the theme is tried.
    A Desk.md from another desktop (Mint's theme on KDE) names themes that are not there:
    those are skipped, the rest of the desk still applies (Designdocument Desk, 9)."""
    looked = False
    for place in places:
        if not place.is_dir():
            continue
        looked = True
        if (place / name / inside if inside else place / name).is_dir():
            return True
    return False if looked else None


def not_installed(label: str, name: str) -> BackendStepResult:
    return BackendStepResult(ok=True, message=f"{label} skipped (not installed: {name})")


class CommandDesktopBackend(DesktopBackend):
    timeout_key = "DESK_TIMEOUT_S"  # MYOS_DESK_TIMEOUT_S

    def __init__(self) -> None:
        self.command_timeout_s = self._read_timeout_seconds()

    def _read_timeout_seconds(self) -> int:
        raw = str(getenv(self.timeout_key, "15")).strip()
        try:
            timeout = int(raw or "15")
        except Exception:
            timeout = 15
        # Security: clamp timeout to a sane range to prevent hangs/abuse.
        return max(1, min(timeout, 120))

    def _checked_theme(self, config: DeskConfig, value: Optional[str] = None,
                       label: str = "theme") -> tuple[str, Optional[BackendStepResult]]:
        """(name, None) for a usable theme name, ("", result) to return instead."""
        preset = str(config.theme_preset if value is None else value or "").strip()
        if not preset:
            return "", BackendStepResult(ok=True, message=f"{label} skipped (no preset)")
        if not is_safe_theme_name(preset):
            return "", BackendStepResult(ok=False, message=f"{label} failed (invalid name)")
        return preset, None

    def _resolve_wallpaper_path(self, config: DeskConfig) -> tuple[str, str]:
        base_dir = config.source_path.parent.resolve()

        def _validate(resolved: Path) -> tuple[str, str]:
            if not resolved.exists() or not self._is_wallpaper(resolved):
                # Gone (deleted, the project renamed, a Desk.md from another computer): the
                # wallpaper is left as it is and the rest of the desk still applies.
                return "", WALLPAPER_MISSING
            return str(resolved), ""

        explicit = str(config.wallpaper_path or "").strip()
        if explicit:
            try:
                resolved_explicit = Path(explicit).expanduser().resolve()
            except Exception:
                return "", "wallpaper failed (invalid path)"
            # Security: explicit wallpaper paths are treated as trusted user
            # intent and may point outside profile directories.
            return _validate(resolved_explicit)

        preset = str(config.wallpaper_preset or "").strip()
        if not preset:
            return "", ""

        # Treat relative presets as paths relative to the desk file directory.
        candidate = Path(preset).expanduser()
        if candidate.is_absolute():
            try:
                resolved_abs = candidate.resolve()
            except Exception:
                return "", "wallpaper failed (invalid path)"
            return _validate(resolved_abs)

        try:
            resolved_rel = (base_dir / candidate).resolve()
        except Exception:
            return "", "wallpaper failed (invalid path)"
        # Security: keep relative wallpaper presets within profile directory.
        try:
            resolved_rel.relative_to(base_dir)
        except ValueError:
            return "", "wallpaper failed (preset escapes profile directory)"
        return _validate(resolved_rel)

    def _is_wallpaper(self, path: Path) -> bool:
        """A picture file; KDE also takes its wallpaper packages (folders)."""
        return path.is_file()

    def _run_command(self, argv: Sequence[str], *, dry_run: bool, label: str) -> BackendStepResult:
        binary = str(argv[0]).strip()
        if not shutil.which(binary):
            return BackendStepResult(ok=False, message=f"{label} failed (missing binary: {binary})")
        if dry_run:
            rendered = " ".join(shlex.quote(str(part)) for part in argv)
            return BackendStepResult(ok=True, message=f"{label} dry-run: {rendered}")
        try:
            proc = subprocess.run(
                [str(part) for part in argv],
                check=False,
                capture_output=True,
                text=True,
                timeout=self.command_timeout_s,
            )
        except subprocess.TimeoutExpired:
            # Security: explicit timeout handling prevents backend command hangs.
            return BackendStepResult(ok=False, message=f"{label} failed (timeout)")
        except OSError as exc:
            return BackendStepResult(ok=False, message=f"{label} failed ({exc})")
        if proc.returncode != 0:
            stderr = (proc.stderr or proc.stdout or "").strip()
            return BackendStepResult(ok=False, message=f"{label} failed ({proc.returncode}): {stderr}")
        return BackendStepResult(ok=True, message=f"{label} applied")

    def _read_output(self, argv: Sequence[str]) -> Optional[str]:
        """stdout of a reading command, None when it is missing or fails."""
        if not shutil.which(str(argv[0])):
            return None
        try:
            proc = subprocess.run(
                [str(part) for part in argv],
                check=False,
                capture_output=True,
                text=True,
                timeout=self.command_timeout_s,
            )
        except (subprocess.TimeoutExpired, OSError):
            return None
        return proc.stdout if proc.returncode == 0 else None
