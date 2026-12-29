"""Copying files and folders (core/file_copy.py, "Designdocument File browser.md", step 1)."""
import os
from pathlib import Path

import pytest

from core import file_copy
from core.brand import META_DIR


def _tree(root: Path, files: dict) -> None:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def test_free_name_counts_up_and_keeps_the_extension(tmp_path):
    (tmp_path / "Brief.md").write_text("x")
    (tmp_path / "Brief (2).md").write_text("x")
    assert file_copy.free_name(tmp_path, "Brief.md") == "Brief (3).md"
    assert file_copy.free_name(tmp_path, "Neu.md") == "Neu.md"


def test_free_name_of_a_folder_with_a_dot_counts_after_the_whole_name(tmp_path):
    (tmp_path / "v1.2").mkdir()
    assert file_copy.free_name(tmp_path, "v1.2", is_dir=True) == "v1.2 (2)"


def test_copy_name_is_marked_as_copy(tmp_path):
    (tmp_path / "Brief.md").write_text("x")
    assert file_copy.copy_name(tmp_path, "Brief.md") == "Brief (copy).md"
    (tmp_path / "Brief (copy).md").write_text("x")
    assert file_copy.copy_name(tmp_path, "Brief.md") == "Brief (copy 2).md"


def test_a_file_is_copied_with_its_times(tmp_path):
    src = tmp_path / "a.txt"
    src.write_text("hallo")
    os.utime(src, (1_000_000_000, 1_000_000_000))
    target = tmp_path / "out"
    target.mkdir()
    report = file_copy.copy_entry(src, target / "a.txt")
    assert (target / "a.txt").read_text() == "hallo"
    assert int((target / "a.txt").stat().st_mtime) == 1_000_000_000
    assert report.files == 1 and report.left_out == []
    assert src.exists()


def test_a_folder_is_copied_with_its_folder_tags(tmp_path):
    _tree(tmp_path / "A", {"x.txt": "1", "sub/y.txt": "2", ".TagsHere.json": "[\"rot\"]"})
    file_copy.copy_entry(tmp_path / "A", tmp_path / "B")
    assert (tmp_path / "B" / "sub" / "y.txt").read_text() == "2"
    assert (tmp_path / "B" / ".TagsHere.json").exists()


def test_what_may_not_be_read_is_left_out_and_reported(tmp_path):
    _tree(tmp_path / "A", {"open.txt": "1", "secret/s.txt": "2"})
    secret = tmp_path / "A" / "secret"
    report = file_copy.copy_entry(tmp_path / "A", tmp_path / "B", may_read=lambda p: p != secret)
    assert (tmp_path / "B" / "open.txt").exists()
    assert not (tmp_path / "B" / "secret").exists()
    assert report.left_out == [secret]


def test_a_symlink_is_copied_as_a_link_not_followed(tmp_path):
    _tree(tmp_path / "A", {"real.txt": "1"})
    (tmp_path / "A" / "link").symlink_to("real.txt")
    file_copy.copy_entry(tmp_path / "A", tmp_path / "B")
    assert (tmp_path / "B" / "link").is_symlink()
    assert os.readlink(tmp_path / "B" / "link") == "real.txt"


def test_a_copied_project_leaves_its_trash_and_time_log_behind(tmp_path):
    _tree(tmp_path / "P", {
        f"{META_DIR}/Project.md": "# SEITON Project\n",
        f"{META_DIR}/ACLs.md": "rules\n",
        f"{META_DIR}/Trash/old.txt": "gone",
        "0_Admin/Zeitaufwand/oliver.md": "| 1 |",
        "0_Admin/Rechnung.md": "kept",
        "Kind/" + META_DIR + "/Project.md": "# SEITON Project\n",
        "Kind/0_Admin/Zeitaufwand/oliver.md": "| 2 |",
        "Kind/notes.md": "n",
    })
    file_copy.copy_entry(tmp_path / "P", tmp_path / "Q")
    q = tmp_path / "Q"
    assert (q / META_DIR / "Project.md").exists()
    assert (q / META_DIR / "ACLs.md").exists()
    assert not (q / META_DIR / "Trash").exists()
    assert not (q / "0_Admin" / "Zeitaufwand").exists()
    assert (q / "0_Admin" / "Rechnung.md").exists()
    assert not (q / "Kind" / "0_Admin" / "Zeitaufwand").exists()
    assert (q / "Kind" / "notes.md").exists()


def test_a_time_log_folder_outside_a_project_is_copied(tmp_path):
    _tree(tmp_path / "A", {"0_Admin/Zeitaufwand/x.md": "1"})
    file_copy.copy_entry(tmp_path / "A", tmp_path / "B")
    assert (tmp_path / "B" / "0_Admin" / "Zeitaufwand" / "x.md").exists()


def test_progress_counts_files_and_bytes(tmp_path):
    _tree(tmp_path / "A", {"a": "12345", "b/c": "123"})
    seen = []
    file_copy.copy_entry(tmp_path / "A", tmp_path / "B", progress=lambda f, b: seen.append((f, b)))
    assert seen[-1] == (2, 8)


def test_measure_counts_what_a_copy_will_write(tmp_path):
    _tree(tmp_path / "A", {"a": "12345", "b/c": "123"})
    (tmp_path / "f").write_text("xy")
    assert file_copy.measure([tmp_path / "A", tmp_path / "f"]) == (3, 10)


def test_cancel_stops_and_leaves_no_half_file(tmp_path):
    _tree(tmp_path / "A", {"1": "a" * 10, "2": "b" * 10, "3": "c" * 10})
    calls = []

    def cancelled():
        calls.append(1)
        return len(calls) > 2

    with pytest.raises(file_copy.Cancelled):
        file_copy.copy_entry(tmp_path / "A", tmp_path / "B", cancelled=cancelled, chunk=4)
    for path in (tmp_path / "B").rglob("*"):
        if path.is_file():
            assert path.stat().st_size == 10, f"half file left: {path}"
    assert not list((tmp_path / "B").glob(".*.part"))


def test_copying_into_itself_is_refused(tmp_path):
    (tmp_path / "A").mkdir()
    with pytest.raises(ValueError):
        file_copy.copy_entry(tmp_path / "A", tmp_path / "A" / "inner")


def test_an_existing_destination_is_never_overwritten(tmp_path):
    (tmp_path / "a").write_text("new")
    (tmp_path / "b").write_text("old")
    with pytest.raises(FileExistsError):
        file_copy.copy_entry(tmp_path / "a", tmp_path / "b")
    assert (tmp_path / "b").read_text() == "old"


def test_move_across_file_systems_copies_then_removes(tmp_path, monkeypatch):
    _tree(tmp_path / "A", {"x": "1"})
    monkeypatch.setattr(file_copy, "_same_device", lambda a, b: False)
    (tmp_path / "out").mkdir()
    seen = []
    file_copy.move_entry(tmp_path / "A", tmp_path / "out" / "A", progress=lambda f, b: seen.append(f))
    assert (tmp_path / "out" / "A" / "x").read_text() == "1"
    assert not (tmp_path / "A").exists()
    assert seen


def test_a_cancelled_move_keeps_the_source(tmp_path, monkeypatch):
    _tree(tmp_path / "A", {"1": "a", "2": "b", "3": "c"})
    monkeypatch.setattr(file_copy, "_same_device", lambda a, b: False)
    (tmp_path / "out").mkdir()
    calls = []
    with pytest.raises(file_copy.Cancelled):
        file_copy.move_entry(tmp_path / "A", tmp_path / "out" / "A",
                             cancelled=lambda: calls.append(1) or len(calls) > 2)
    assert sorted(p.name for p in (tmp_path / "A").iterdir()) == ["1", "2", "3"]
    assert not (tmp_path / "out" / "A").exists()


def test_move_on_the_same_file_system_renames(tmp_path):
    _tree(tmp_path / "A", {"x": "1"})
    file_copy.move_entry(tmp_path / "A", tmp_path / "B")
    assert (tmp_path / "B" / "x").exists() and not (tmp_path / "A").exists()
