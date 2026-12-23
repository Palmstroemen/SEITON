"""Window icons: SEITON's box (assets/brand, made by scripts/make_brand_svgs.py) with its letters
in every size - even unreadable they make it known - for the Headline and SunTree; Scope's is the
folder with the projects' P (2026-12-23)."""

import os
import sys
from pathlib import Path

import pytest

SCOPE_DIR = Path(__file__).resolve().parents[1]
REPO = SCOPE_DIR.parents[1]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QColor, QGuiApplication  # noqa: E402

sys.path.insert(0, str(REPO))
from apps.Scope.window_icon import SIZES, seiton_icon  # noqa: E402

FRAME = QColor("#16130f")
LOUD_RED = QColor("#e2402b")


@pytest.fixture(scope="module", autouse=True)
def _app():
    return QGuiApplication.instance() or QGuiApplication([])


def _near(colour, wanted, tolerance=6):
    return all(abs(a - b) <= tolerance for a, b in zip(colour.getRgb()[:3], wanted.getRgb()[:3]))


@pytest.mark.parametrize("size", SIZES)
def test_every_size_is_the_black_box_with_the_red_s(size):
    image = seiton_icon().pixmap(size, size).toImage()
    assert image.width() == size and image.height() == size
    assert _near(image.pixelColor(0, 0), FRAME)  # the frame, square to the corner
    s = image.pixelColor(round(size * 0.08), round(size * 0.08))  # top left in the S compartment
    assert _near(s, LOUD_RED, 12)


def _darkest_inside_s(size):
    """The darkest pixel inside the S compartment: the letter, if there is one."""
    image = seiton_icon().pixmap(size, size).toImage()
    box = range(round(size * 0.10), round(size * 0.30))
    return min(image.pixelColor(x, y).value() for x in box for y in range(round(size * 0.10), round(size * 0.45)))


@pytest.mark.parametrize("size", SIZES)
def test_every_size_has_the_letters(size):
    assert _darkest_inside_s(size) < 180  # the S, red alone is far lighter


def test_suntree_shows_the_box():
    text = (REPO / "examples" / "SunTree" / "SunTree.py").read_text(encoding="utf-8")
    assert "setWindowIcon(seiton_icon())" in text


FOLDER = QColor("#aab2c6")  # the folder's front (apps/Scope/Theme/icons/folder.svg)


@pytest.mark.parametrize("size", SIZES)
def test_scope_s_icon_is_the_folder_with_the_black_p(size):
    image = seiton_icon("scope.svg").pixmap(size, size).toImage()
    assert image.width() == size and image.height() == size
    assert image.pixelColor(0, 0).alpha() == 0  # no box: the corner is empty
    assert _near(image.pixelColor(round(size * 0.2), round(size * 0.6)), FOLDER, 12)
    p = [image.pixelColor(x, y).value() for x in range(round(size * 0.55), round(size * 0.85))
         for y in range(round(size * 0.45), round(size * 0.78))]
    assert min(p) < 90  # the P


def test_scope_shows_the_folder_and_the_headline_the_box():
    """Scope's main() sets the folder, the Headline's the box (2026-12-23)."""
    scope = (REPO / "apps" / "Scope" / "Scope.py").read_text(encoding="utf-8")
    headline = (REPO / "apps" / "Headline" / "Headline.py").read_text(encoding="utf-8")
    assert 'app.setWindowIcon(seiton_icon("scope.svg"))' in scope
    assert "app.setWindowIcon(seiton_icon())" in headline
