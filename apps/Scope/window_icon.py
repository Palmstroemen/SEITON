"""Window icons from assets/brand. SEITON's bento box (made by scripts/make_brand_svgs.py), with
its letters in every size - even where they cannot be read they make it known again - is the
Headline's and SunTree's. Scope's is the folder with the projects' P ("scope.svg", 2026-12-23):
in the taskbar Scope is told apart from the desktop's file browser and from the Headline."""

from pathlib import Path

from PySide6.QtCore import QSize
from PySide6.QtGui import QIcon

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
