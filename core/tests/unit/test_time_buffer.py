"""The buffer and Freizeit (core/time_buffer.py, "Designdocument Time.md" 4.7): time with input
but without a sure project waits in a project of its own, Puffer; the time screen asks
afterwards, gathered, where it belongs, and moving it turns it "korrigiert"."""

from datetime import date, time, timedelta
from pathlib import Path

import pytest

from core import time_buffer as tb
from core import time_log as tl
from core.brand import META_DIR
from core.perspective_session import is_project


def _project(path: Path) -> Path:
    (path / META_DIR).mkdir(parents=True, exist_ok=True)
    (path / META_DIR / "Project.md").write_text("# Project\n")
    return path


def _stretch(hour, minutes, note="aktiv: Küche", day=date(2026, 12, 13)):
    return tl.Stretch(day=day, start=time(hour, 0), duration=timedelta(minutes=minutes), kind="auto", note=note)


def test_the_buffer_lies_in_documents_when_it_is_a_root(tmp_path):
    _project(tmp_path / "BigNumbers")  # sorts first, but ~/Dokumente is where documents go
    _project(tmp_path / "Dokumente")
    assert tb.places(tmp_path) == (tmp_path / "Dokumente" / "Puffer", tmp_path / "Dokumente" / "Freizeit")


def test_else_in_the_first_root(tmp_path):
    _project(tmp_path / "Projekte")
    assert tb.places(tmp_path) == (tmp_path / "Projekte" / "Puffer", tmp_path / "Projekte" / "Freizeit")
    assert tb.places(tmp_path / "leer") is None


def test_an_existing_buffer_is_found_where_it_was_moved(tmp_path):
    """Puffer and Freizeit moved from ~/Dokumente into ~/Projekte (2026-12-26): they are found
    there, no new empty buffer is made in ~/Dokumente."""
    _project(tmp_path / "Dokumente")
    root = _project(tmp_path / "Projekte")
    _project(root / "Puffer")
    _project(root / "Freizeit")
    assert tb.places(tmp_path) == (root / "Puffer", root / "Freizeit")


def test_a_folder_named_puffer_that_is_no_project_does_not_count(tmp_path):
    _project(tmp_path / "Dokumente")
    (tmp_path / "Projekte" / "Puffer").mkdir(parents=True)
    _project(tmp_path / "Projekte")
    assert tb.places(tmp_path) == (tmp_path / "Dokumente" / "Puffer", tmp_path / "Dokumente" / "Freizeit")


def test_where_the_buffer_was_found_freizeit_goes_too_when_it_is_missing(tmp_path):
    _project(tmp_path / "Dokumente")
    root = _project(tmp_path / "Projekte")
    _project(root / "Puffer")
    assert tb.places(tmp_path) == (root / "Puffer", root / "Freizeit")


def test_both_become_projects_once(tmp_path):
    root = _project(tmp_path / "Dokumente")
    buffer, leisure = tb.places(tmp_path)
    assert tb.ensure(buffer) and tb.ensure(leisure)
    assert is_project(buffer) and is_project(leisure)
    (buffer / "Notiz.md").write_text("x")
    assert tb.ensure(buffer) and (buffer / "Notiz.md").exists()  # an existing one is left alone
    assert root.is_dir()


def test_what_waits_and_where_it_was(tmp_path):
    buffer = _project(tmp_path / "Puffer")
    tl.add(buffer, "anna", _stretch(9, 20), language="de")
    tl.add(buffer, "anna", _stretch(14, 40, note=""), language="de", join=False)
    waiting = tb.waiting(buffer, "anna")
    assert [(s.start, s.duration) for s in waiting] == [(time(9, 0), timedelta(minutes=20)),
                                                         (time(14, 0), timedelta(minutes=40))]
    assert tb.was_active(waiting[0]) == "Küche"
    assert tb.was_active(waiting[1]) == ""
    assert tb.waiting(tmp_path / "nichts", "anna") == []


def test_moving_a_stretch_turns_it_corrected_and_takes_it_out(tmp_path):
    buffer = _project(tmp_path / "Puffer")
    kitchen = _project(tmp_path / "Küche")
    stretch = _stretch(9, 20)
    tl.add(buffer, "anna", stretch, language="de")
    assert tb.move(buffer, "anna", stretch, kitchen, language="de")
    assert tb.waiting(buffer, "anna") == []
    [moved] = tl.read(tl.time_file(kitchen, "anna")).stretches
    assert (moved.day, moved.start, moved.duration, moved.kind, moved.note) == (
        stretch.day, time(9, 0), timedelta(minutes=20), "corrected", tb.MOVED_NOTE)


def test_nothing_moves_into_no_project(tmp_path):
    buffer = _project(tmp_path / "Puffer")
    stretch = _stretch(9, 20)
    tl.add(buffer, "anna", stretch, language="de")
    assert not tb.move(buffer, "anna", stretch, tmp_path / "kein Projekt", language="de")
    assert not tb.move(buffer, "anna", stretch, buffer, language="de")
    assert len(tb.waiting(buffer, "anna")) == 1


def test_a_stretch_no_longer_there_is_not_moved(tmp_path):
    buffer = _project(tmp_path / "Puffer")
    kitchen = _project(tmp_path / "Küche")
    assert not tb.move(buffer, "anna", _stretch(9, 20), kitchen, language="de")
    assert not tl.time_file(kitchen, "anna").exists()
