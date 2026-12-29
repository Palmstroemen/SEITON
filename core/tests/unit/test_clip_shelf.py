"""SEITON's Clipboard folder as a history (core/clip_shelf.py)."""
import os

from core import clip_shelf


def test_batches_come_newest_first(tmp_path):
    for name in ("a", "b", "c"):
        (tmp_path / name).write_text(name)
    clip_shelf.record(tmp_path, ["a"], cut=False)
    clip_shelf.record(tmp_path, ["b", "c"], cut=True)
    found = clip_shelf.batches(tmp_path)
    assert [b["paths"] for b in found] == [[str(tmp_path / "b"), str(tmp_path / "c")], [str(tmp_path / "a")]]
    assert [b["cut"] for b in found] == [True, False]


def test_vanished_names_drop_out(tmp_path):
    (tmp_path / "a").write_text("a")
    clip_shelf.record(tmp_path, ["a", "gone"], cut=False)
    clip_shelf.record(tmp_path, ["also-gone"], cut=False)
    found = clip_shelf.batches(tmp_path)
    assert [b["paths"] for b in found] == [[str(tmp_path / "a")]]


def test_things_put_there_by_hand_count_one_by_one_by_time(tmp_path):
    (tmp_path / "old").write_text("x")
    os.utime(tmp_path / "old", (1_000_000_000, 1_000_000_000))
    (tmp_path / "mine").write_text("x")
    clip_shelf.record(tmp_path, ["mine"], cut=False)
    found = clip_shelf.batches(tmp_path)
    assert [b["paths"][0].rsplit("/", 1)[1] for b in found] == ["mine", "old"]


def test_the_manifest_itself_is_no_entry(tmp_path):
    (tmp_path / "a").write_text("a")
    clip_shelf.record(tmp_path, ["a"], cut=False)
    assert len(clip_shelf.batches(tmp_path)) == 1


def test_tidy_forgets_empty_batches(tmp_path):
    (tmp_path / "a").write_text("a")
    clip_shelf.record(tmp_path, ["a"], cut=True)
    clip_shelf.record(tmp_path, ["b"], cut=True)
    clip_shelf.tidy(tmp_path)
    assert clip_shelf._read(tmp_path) == [{**clip_shelf._read(tmp_path)[0], "names": ["a"]}]
    assert len(clip_shelf._read(tmp_path)) == 1


def test_a_missing_folder_has_no_batches(tmp_path):
    assert clip_shelf.batches(tmp_path / "none") == []


def test_after_a_day_entries_move_into_older_and_leave_the_history(tmp_path):
    (tmp_path / "old").write_text("x")
    (tmp_path / "new").write_text("x")
    clip_shelf.record(tmp_path, ["old"], cut=False)
    batches = clip_shelf._read(tmp_path)
    batches[0]["at"] = "2026-01-01T10:00:00"
    clip_shelf._write(tmp_path, batches)
    clip_shelf.record(tmp_path, ["new"], cut=False)
    from datetime import datetime
    now = datetime.fromisoformat("2026-01-02T11:00:00").timestamp()
    os.utime(tmp_path / "new", (now, now))
    report = clip_shelf.age(tmp_path, now=now, to_trash=lambda p: None)
    assert (tmp_path / "Older" / "old").exists()
    assert (tmp_path / "new").exists()
    assert [b["paths"][0].rsplit("/", 1)[1] for b in clip_shelf.batches(tmp_path)] == ["new"]
    assert report["aged"] == [str(tmp_path / "Older" / "old")]


def test_after_a_week_in_older_entries_go_to_the_trash(tmp_path):
    older = tmp_path / "Older"
    older.mkdir()
    (older / "ancient").write_text("x")
    (older / "recent").write_text("x")
    now = 2_000_000_000
    os.utime(older / "ancient", (now - 8 * 86400, now - 8 * 86400))
    os.utime(older / "recent", (now - 2 * 86400, now - 2 * 86400))
    trashed = []
    clip_shelf.age(tmp_path, now=now, to_trash=trashed.append)
    assert trashed == [older / "ancient"]


def test_a_name_taken_in_older_is_kept_both(tmp_path):
    (tmp_path / "Older").mkdir()
    (tmp_path / "Older" / "a").write_text("first")
    (tmp_path / "a").write_text("second")
    os.utime(tmp_path / "a", (1_000_000_000, 1_000_000_000))
    clip_shelf.age(tmp_path, now=1_000_000_000 + 2 * 86400, to_trash=lambda p: None)
    assert (tmp_path / "Older" / "a (2)").read_text() == "second"
