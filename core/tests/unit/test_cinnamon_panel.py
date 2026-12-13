"""SEITON's button in Cinnamon's panel (core/cinnamon_panel.py; 2026-12-13): in for the taskbar
and both, out for the top edge; always right after the start menu. gsettings is a dict here."""

from core import cinnamon_panel as cp

APPLETS = "['panel1:left:0:menu@cinnamon.org:77', 'panel1:left:1:separator@cinnamon.org:78']"


def _store():
    store = {"org.cinnamon enabled-applets": APPLETS, "org.cinnamon next-applet-id": "uint32 92"}
    get = lambda schema, key: store.get(f"{schema} {key}")  # noqa: E731
    set_ = lambda schema, key, value: store.__setitem__(f"{schema} {key}", value) or True  # noqa: E731
    return store, get, set_


def test_the_place_decides(monkeypatch):
    monkeypatch.setattr(cp, "on_cinnamon", lambda: True)
    store, get, set_ = _store()
    assert cp.follow_place("taskbar", get, set_) is True
    assert "'panel1:left:1:seiton-headline@seiton:92'" in store["org.cinnamon enabled-applets"]
    assert cp.follow_place("both", get, set_) is False  # there already
    assert cp.follow_place("top", get, set_) is True
    assert store["org.cinnamon enabled-applets"] == APPLETS


def test_elsewhere_nothing_is_touched(monkeypatch):
    monkeypatch.setattr(cp, "on_cinnamon", lambda: False)
    store, get, set_ = _store()
    assert cp.follow_place("taskbar", get, set_) is None and store["org.cinnamon enabled-applets"] == APPLETS


def test_in_the_tests_the_real_panel_is_never_read_nor_written():
    assert cp.gsettings_get("org.cinnamon", "enabled-applets") is None
    assert cp.gsettings_set("org.cinnamon", "enabled-applets", "[]") is False
