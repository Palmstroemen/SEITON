"""Window icons from assets/brand. SEITON's bento box (made by scripts/make_brand_svgs.py), with
its letters in every size - even where they cannot be read they make it known again - is the
Headline's and SunTree's. Scope's is the folder with the projects' P (2026-12-23): in the
taskbar Scope is told apart from the desktop's file browser and from the Headline. The folder is
the one the system's icon theme shows (the one Scope shows its folders with, Mint-Y-Sand's yellow
one say); "scope.svg" only where the theme has none. Scope lays it into its menu entry's icon at
each start, so the taskbar follows a theme chosen later."""

import base64
import os
import shutil
import subprocess
from pathlib import Path
from typing import Mapping, Optional

from PySide6.QtCore import QBuffer, QIODevice, QPointF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap

from core.brand import file_name

BRAND = Path(__file__).resolve().parents[2] / "assets" / "brand"
SIZES = (16, 22, 24, 32, 48, 64, 128, 256)


def seiton_icon(svg: str = "icon.svg") -> QIcon:
    """The icon in every size the taskbar may ask for; svg: another of SEITON's (the time
    screen's stopwatch, "time.svg")."""
    box = QIcon(str(BRAND / file_name(svg)))
    icon = QIcon()
    for size in SIZES:
        # At factor 1: on a HiDPI screen pixmap(size) answers twice the pixels.
        icon.addPixmap(box.pixmap(QSize(size, size), 1.0))
    return icon


# The projects' P on the folder, as FolderItem.qml draws it: black, bold, italic; on a box of 64
# its middle at 43.5, its foot at 48, 21 high (as in scope.svg).
P_CENTRE, P_FOOT, P_SIZE = 43.5 / 64, 48 / 64, 21 / 64
MENU_ICON_SIZE = 256  # the folder laid into the menu entry's icon


def theme_folder() -> Optional[QIcon]:
    """The folder of the system's icon theme, or None where it has none."""
    icon = QIcon.fromTheme("folder")
    return None if icon.isNull() else icon


def _with_p(folder: QIcon, size: int) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.TextAntialiasing)
    painter.drawPixmap(0, 0, folder.pixmap(QSize(size, size), 1.0))
    font = QFont("sans-serif")
    font.setPixelSize(max(1, round(size * P_SIZE)))
    font.setBold(True)
    font.setItalic(True)
    painter.setFont(font)
    painter.setPen(QColor("#000000"))
    width = painter.fontMetrics().horizontalAdvance("P")
    painter.drawText(QPointF(size * P_CENTRE - width / 2, size * P_FOOT), "P")
    painter.end()
    return pixmap


def scope_icon(folder: Optional[QIcon] = None) -> QIcon:
    """Scope's window icon in every size: the theme's folder (or `folder`) with the P;
    "scope.svg" where the theme has no folder."""
    folder = folder or theme_folder()
    if folder is None:
        return seiton_icon("scope.svg")
    icon = QIcon()
    for size in SIZES:
        icon.addPixmap(_with_p(folder, size))
    return icon


def scope_icon_svg(folder: QIcon) -> str:
    """The menu entry's icon: the theme's folder (a picture inside, the themes ship PNGs) with
    the P as text, like scope.svg."""
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    folder.pixmap(QSize(MENU_ICON_SIZE, MENU_ICON_SIZE), 1.0).save(buffer, "PNG")
    data = base64.b64encode(bytes(buffer.data())).decode("ascii")
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">\n'
        "  <!-- Scope's icon, laid here by Scope at its start (apps/Scope/window_icon.py): the\n"
        "       folder of the system's icon theme with the projects' P. -->\n"
        f'  <image x="0" y="0" width="64" height="64" href="data:image/png;base64,{data}"/>\n'
        f'  <text x="{P_CENTRE * 64:g}" y="{P_FOOT * 64:g}" text-anchor="middle" font-family="sans-serif"'
        f' font-size="{P_SIZE * 64:g}"\n        font-weight="bold" font-style="italic" fill="#000000">P</text>\n'
        "</svg>\n")


def menu_icon_path(env: Mapping[str, str] = os.environ) -> Path:
    """Where the installer lays Scope's menu entry's icon (installer/seiton_install.py)."""
    data = env.get("XDG_DATA_HOME") or str(Path(env.get("HOME") or Path.home()) / ".local" / "share")
    return Path(data) / "icons" / "hicolor" / "scalable" / "apps" / file_name("scope.svg")


def refresh_menu_icon(path: Optional[Path] = None, folder: Optional[QIcon] = None,
                      run=subprocess.run, which=shutil.which) -> bool:
    """Lay the theme's folder with the P into the installed menu icon, if it differs; True when it
    was written. Nothing where SEITON is not installed (no icon there) or the theme has no folder."""
    path = path or menu_icon_path()
    folder = folder or theme_folder()
    if folder is None or not path.is_file():
        return False
    text = scope_icon_svg(folder)
    try:
        if path.read_text(encoding="utf-8") == text:
            return False
        path.write_text(text, encoding="utf-8")
    except OSError:
        return False
    hicolor = path.parents[2]
    if which("gtk-update-icon-cache"):
        run(["gtk-update-icon-cache", "-q", "-t", str(hicolor)], check=False,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True
