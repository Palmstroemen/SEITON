"""The programs for a kind of file and the default, from the freedesktop lists every file
browser shares (core.mime_apps)."""

from __future__ import annotations

from pathlib import Path

import pytest

from core import mime_apps as ma


def _app(base: Path, name: str, text: str) -> None:
    folder = base / "applications"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text("[Desktop Entry]\nType=Application\n" + text, encoding="utf-8")


@pytest.fixture
def places(tmp_path, monkeypatch):
    monkeypatch.setenv("LANG", "de_AT.UTF-8")
    monkeypatch.delenv("LC_ALL", raising=False)
    monkeypatch.delenv("LC_MESSAGES", raising=False)
    home, system, config = tmp_path / "home", tmp_path / "usr", tmp_path / "config"
    config.mkdir()
    _app(system, "writer.desktop", "Name=Writer\nName[de]=Schreiber\nExec=writer %U\nMimeType=text/markdown;\n")
    _app(system, "edit.desktop", "Name=Edit\nExec=edit --new %f\nMimeType=text/plain;\n")
    _app(system, "gone.desktop", "Name=Gone\nExec=gone %f\nMimeType=text/markdown;\n")
    _app(system, "part.desktop", "Name=Part\nNoDisplay=true\nExec=part %f\nMimeType=text/markdown;\n")
    _app(system, "viewer.desktop", "Name=Viewer\nExec=viewer\nMimeType=image/png;\n")
    _app(home, "gone.desktop", "Name=Gone\nHidden=true\n")  # the user hid it
    _app(home, "mine.desktop", "Name=Mine\nExec=mine %f\n")
    (system / "mime").mkdir()
    (system / "mime" / "subclasses").write_text("text/markdown text/plain\n", encoding="utf-8")
    (config / "mimeapps.list").write_text(
        "[Added Associations]\ntext/markdown=mine.desktop;\n\n"
        "[Removed Associations]\ntext/plain=nothing.desktop;\n", encoding="utf-8")
    return [home, system], [config]


def _default(found: str):
    return lambda args: found if args[:3] == ["xdg-mime", "query", "default"] else ""


def test_programs_for_markdown_default_first_then_own_then_related(places):
    dirs, configs = places
    apps = ma.apps_for("text/markdown", _default("writer.desktop"), dirs, configs)
    assert [(a["id"], a["fits"], a["isDefault"]) for a in apps] == [
        ("writer.desktop", "exact", True),
        ("mine.desktop", "exact", False),
        ("edit.desktop", "related", False),
    ]
    assert apps[0]["name"] == "Schreiber"  # Name[de] for de_AT


def test_a_hidden_entry_of_the_user_hides_the_system_one(places):
    dirs, configs = places
    ids = [a["id"] for a in ma.apps_for("text/markdown", _default(""), dirs, configs)]
    assert "gone.desktop" not in ids


def test_removed_associations_take_a_program_away(places, tmp_path):
    dirs, configs = places
    (configs[0] / "mimeapps.list").write_text(
        "[Removed Associations]\ntext/plain=edit.desktop;\n", encoding="utf-8")
    ids = [a["id"] for a in ma.apps_for("text/markdown", _default(""), dirs, configs)]
    assert ids == ["writer.desktop"]


def test_parents_of_a_text_kind():
    assert ma.parents("text/x-python", []) == ["text/plain"]
    assert ma.parents("image/png", []) == []


def test_command_for_fills_in_the_file(tmp_path):
    note = tmp_path / "a b.md"
    assert ma.command_for({"exec": "writer %U"}, note) == ["writer", note.as_uri()]
    assert ma.command_for({"exec": "edit --new %f"}, note) == ["edit", "--new", str(note)]
    assert ma.command_for({"exec": "viewer"}, note) == ["viewer", str(note)]
    assert ma.command_for({"exec": "app %i %c %%x %f", "icon": "ic", "name": "App"}, note) == [
        "app", "--icon", "ic", "App", "%x", str(note)]


def test_set_default_asks_xdg_mime_and_checks(places):
    calls = []
    state = {"default": ""}

    def run(args):
        calls.append(args)
        if args[:2] == ["xdg-mime", "default"]:
            state["default"] = args[2]
            return ""
        return state["default"]

    assert ma.set_default("text/markdown", "edit.desktop", run) is True
    assert calls[0] == ["xdg-mime", "default", "edit.desktop", "text/markdown"]
    assert ma.set_default("text/markdown", "not-a-desktop-id", run) is False


def test_parts_of_other_programs_stay_out_unless_default(places):
    dirs, configs = places
    assert "part.desktop" not in [a["id"] for a in ma.apps_for("text/markdown", _default(""), dirs, configs)]
    assert ma.apps_for("text/markdown", _default("part.desktop"), dirs, configs)[0]["id"] == "part.desktop"


def test_a_terminal_program_runs_in_a_terminal(tmp_path, monkeypatch):
    monkeypatch.setattr(ma.shutil, "which", lambda name: "/usr/bin/x-terminal-emulator" if name == "x-terminal-emulator" else None)
    note = tmp_path / "a.md"
    assert ma.command_for({"exec": "vim %F", "terminal": True}, note) == [
        "/usr/bin/x-terminal-emulator", "-e", "vim", str(note)]
