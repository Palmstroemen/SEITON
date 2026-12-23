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


FOLDER = QColor("#aab2c6")  # the fallback's front (assets/brand/seiton-scope.svg)
YELLOW = QColor("#e8c35a")  # a theme's folder, as Mint-Y-Sand's


def _yellow_folder():
    from PySide6.QtGui import QIcon, QPixmap
    pixmap = QPixmap(256, 256)
    pixmap.fill(YELLOW)
    return QIcon(pixmap)


def _has_p(image, size):
    p = [image.pixelColor(x, y).value() for x in range(round(size * 0.55), round(size * 0.85))
         for y in range(round(size * 0.45), round(size * 0.78))]
    return min(p) < 90


@pytest.mark.parametrize("size", SIZES)
def test_scope_s_icon_is_the_themes_folder_with_the_black_p(size):
    from apps.Scope.window_icon import scope_icon
    image = scope_icon(_yellow_folder()).pixmap(size, size).toImage()
    assert image.width() == size and image.height() == size
    assert _near(image.pixelColor(round(size * 0.2), round(size * 0.3)), YELLOW, 12)
    if size >= 22:  # at 16 the P is a few pixels, smoothed
        assert _has_p(image, size)


@pytest.mark.parametrize("size", SIZES)
def test_without_a_theme_folder_scope_svg(size, monkeypatch):
    from apps.Scope import window_icon
    monkeypatch.setattr(window_icon, "theme_folder", lambda: None)
    image = window_icon.scope_icon().pixmap(size, size).toImage()
    assert image.pixelColor(0, 0).alpha() == 0  # no box: the corner is empty
    assert _near(image.pixelColor(round(size * 0.2), round(size * 0.6)), FOLDER, 12)
    assert _has_p(image, size)


def test_the_menu_icon_carries_the_themes_folder_and_the_p(tmp_path):
    from PySide6.QtGui import QIcon
    from apps.Scope.window_icon import refresh_menu_icon
    icon = tmp_path / "hicolor" / "scalable" / "apps" / "seiton-scope.svg"
    icon.parent.mkdir(parents=True)
    icon.write_text("<svg>the blue one</svg>")
    ran = []
    assert refresh_menu_icon(icon, _yellow_folder(), run=lambda cmd, **k: ran.append(cmd),
                             which=lambda name: "/usr/bin/" + name)
    text = icon.read_text()
    assert 'href="data:image/png;base64,' in text and ">P</text>" in text
    assert ran == [["gtk-update-icon-cache", "-q", "-t", str(tmp_path / "hicolor")]]
    rendered = QIcon(str(icon)).pixmap(64, 64).toImage()
    assert _near(rendered.pixelColor(12, 20), YELLOW, 12) and _has_p(rendered, 64)
    # the same again: nothing written, no cache renewed
    assert not refresh_menu_icon(icon, _yellow_folder(), run=lambda cmd, **k: ran.append(cmd),
                                 which=lambda name: "/usr/bin/" + name)
    assert len(ran) == 1


def test_no_menu_icon_where_seiton_is_not_installed(tmp_path):
    from apps.Scope.window_icon import refresh_menu_icon
    icon = tmp_path / "seiton-scope.svg"
    assert not refresh_menu_icon(icon, _yellow_folder(), run=None, which=lambda name: None)
    assert not icon.exists()


def test_the_menu_icon_lies_where_the_installer_lays_it():
    from apps.Scope.window_icon import menu_icon_path
    assert menu_icon_path({"XDG_DATA_HOME": "/d"}) == Path("/d/icons/hicolor/scalable/apps/seiton-scope.svg")
    assert menu_icon_path({"HOME": "/h"}) == Path("/h/.local/share/icons/hicolor/scalable/apps/seiton-scope.svg")


def test_scope_shows_the_folder_and_the_headline_the_box():
    """Scope's main() sets the theme's folder and lays it into its menu entry, the Headline's the
    box (2026-12-23)."""
    scope = (REPO / "apps" / "Scope" / "Scope.py").read_text(encoding="utf-8")
    headline = (REPO / "apps" / "Headline" / "Headline.py").read_text(encoding="utf-8")
    assert "app.setWindowIcon(scope_icon())" in scope and "refresh_menu_icon()" in scope
    assert "app.setWindowIcon(seiton_icon())" in headline
