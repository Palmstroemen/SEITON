"""Drives in Scope's window (step 3), with the drive list sent as the GIO helper would: the
button's dot, opening a drive, mounting first, a drive that disappears while Scope is in it,
and "This computer"."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))
from core.scope_api import ScopeApi  # noqa: E402
from apps.Scope.Scope import close_scope, load_scope  # noqa: E402


@pytest.fixture
def scope(tmp_path):
    root = tmp_path / "Projekte" / "Garten"
    (root / ".seiton").mkdir(parents=True)
    (root / ".seiton" / "Project.md").write_text("# SEITON Project\n", encoding="utf-8")
    media = tmp_path / "media" / "Stick"
    (media / "Fotos").mkdir(parents=True)
    app = QGuiApplication.instance() or QGuiApplication([])
    engine = load_scope(ScopeApi(str(root)), app)
    window = engine.rootObjects()[0]
    backend = engine._backend
    actions = []
    backend.driveAction = lambda kind, target: actions.append((kind, target)) or True  # noqa: E731
    app.processEvents()
    yield window, backend, media, root, actions
    close_scope(engine, app)


def _value(window, name):
    value = window.property(name)
    return value.toVariant() if hasattr(value, "toVariant") else value


def _stick(media, mounted=True):
    return {"id": "volume:A", "name": "Stick", "kind": "removable", "icons": [], "mounted": mounted,
            "path": str(media) if mounted else "", "canEject": True, "canUnmount": mounted,
            "canMount": not mounted, "free": 10, "total": 40}


def _go(window, path):
    from PySide6.QtCore import Q_ARG, QMetaObject
    QMetaObject.invokeMethod(window, "goIntoFolder", Q_ARG("QVariant", str(path)))
    QTest.qWait(30)


def _call(window, name, *args):
    from PySide6.QtCore import Q_ARG, QMetaObject
    QMetaObject.invokeMethod(window, name, *[Q_ARG("QVariant", a) for a in args])
    QTest.qWait(30)


def test_a_stick_shows_on_the_button(scope):
    window, backend, media, _root, _actions = scope
    assert window.property("drivesHasRemovable") is False
    backend.drivesChanged.emit([_stick(media)])
    QTest.qWait(10)
    assert window.property("drivesHasRemovable") is True
    assert window.property("drivesAvailable") is True


def test_opening_a_mounted_drive_goes_there(scope):
    window, backend, media, _root, actions = scope
    _call(window, "openDrive", _stick(media))
    assert window.property("committedCTDPath") == str(media)
    assert actions == []


def test_an_unmounted_drive_is_mounted_first_then_opened(scope):
    window, backend, media, _root, actions = scope
    _call(window, "openDrive", _stick(media, mounted=False))
    assert actions == [("mount", "volume:A")]
    backend.driveActionDone.emit("mount", "volume:A", {"ok": True, "path": str(media), "error": ""})
    QTest.qWait(30)
    assert window.property("committedCTDPath") == str(media)


def test_a_drive_that_goes_while_scope_is_in_it(scope):
    window, backend, media, _root, _actions = scope
    backend.drivesChanged.emit([_stick(media)])
    _go(window, media / "Fotos")
    assert window.property("committedCTDPath") == str(media / "Fotos")
    backend.drivesChanged.emit([])
    QTest.qWait(30)
    assert window.property("committedCTDPath") == str(media.parent)


def test_eject_leaves_the_drive_first(scope):
    window, backend, media, _root, actions = scope
    backend.drivesChanged.emit([_stick(media)])
    _go(window, media)
    _call(window, "ejectDrive", _stick(media))
    assert window.property("committedCTDPath") == str(media.parent)
    assert actions == [("eject", "volume:A")]


def test_this_computer_shows_and_any_place_hides_it(scope):
    window, backend, media, root, _actions = scope
    _call(window, "showComputer")
    assert window.property("computerShown") is True
    page = window.findChild(QObject, "computerPage")
    assert page is not None and page.property("visible") is True
    _go(window, media)
    assert window.property("computerShown") is False
