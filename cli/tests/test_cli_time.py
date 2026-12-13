"""seiton time backfill: lists what the Claude transcripts would add, writes nothing."""

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

SCRIPT = Path(__file__).parent.parent.parent / "cli" / "seiton.py"


def _project(path):
    (path / ".seiton").mkdir(parents=True)
    (path / ".seiton" / "Project.md").write_text("# SEITON Project\n", encoding="utf-8")
    return path


def _prompt(uuid, at, cwd):
    return json.dumps({"type": "user", "uuid": uuid, "cwd": str(cwd), "origin": {"kind": "human"},
                       "timestamp": datetime.fromisoformat(at).astimezone().isoformat(),
                       "message": {"role": "user", "content": "x"}})


def _run(args, tmp_path):
    return subprocess.run([sys.executable, str(SCRIPT), "time", "backfill",
                           "--claude", str(tmp_path / "claude"),
                           "--ledger", str(tmp_path / "ledger.json")] + args,
                          capture_output=True, text=True, cwd=tmp_path)


def test_lists_rows_and_writes_nothing(tmp_path):
    work = _project(tmp_path / "Work")
    loose = tmp_path / "Loose"
    loose.mkdir()
    folder = tmp_path / "claude" / "-x"
    folder.mkdir(parents=True)
    (folder / "s.jsonl").write_text("\n".join([
        _prompt("a", "2026-11-18T10:00:00", work), _prompt("b", "2026-11-18T10:04:00", work),
        _prompt("c", "2026-11-18T10:07:00", loose),
    ]) + "\n", encoding="utf-8")
    result = _run([], tmp_path)
    assert result.returncode == 0, result.stderr
    assert "2026-11-18   0:04" in result.stdout and str(work) in result.stdout
    assert "In no project" in result.stdout and str(loose) in result.stdout
    assert not (work / "0_Admin").exists()


def test_a_bad_moved_is_refused(tmp_path):
    (tmp_path / "claude").mkdir()
    result = _run(["--moved", "nothing"], tmp_path)
    assert result.returncode == 2 and "OLD=NEW" in result.stderr


def test_write_writes_and_a_second_run_finds_nothing_more(tmp_path):
    work = _project(tmp_path / "Work")
    folder = tmp_path / "claude" / "-x"
    folder.mkdir(parents=True)
    (folder / "s.jsonl").write_text("\n".join([
        _prompt("a", "2026-11-18T10:00:00", work), _prompt("b", "2026-11-18T10:04:00", work),
    ]) + "\n", encoding="utf-8")
    result = _run(["--write"], tmp_path)
    assert result.returncode == 0, result.stderr
    files = list((work / "0_Admin" / "Zeitaufwand").glob("*.md"))
    assert len(files) == 1 and "aus Claude-Protokollen, geschätzt" in files[0].read_text("utf-8")
    assert "Written: 1 row" in result.stdout and str(files[0]) in result.stdout
    again = _run(["--write"], tmp_path)
    assert again.returncode == 0, again.stderr
    assert "Nothing to add." in again.stdout and "Days added from the transcripts before" in again.stdout


def test_reassign_lists_then_writes(tmp_path):
    preset, work = _project(tmp_path / "Preset"), _project(tmp_path / "Work")
    files = preset / "0_Admin" / "Zeitaufwand"
    files.mkdir(parents=True)
    person = "tester"
    (files / f"{person}.md").write_text(
        f"# Zeitaufwand {person}\n\n| Datum | Von | Dauer | Art | Notiz |\n|---|---|---|---|---|\n"
        "| 2026-11-18 | 10:00 | 0:30 | auto |  |\n", encoding="utf-8")
    folder = tmp_path / "claude" / "-x"
    folder.mkdir(parents=True)
    (folder / "s.jsonl").write_text("\n".join([
        _prompt("a", "2026-11-18T10:10:00", work), _prompt("b", "2026-11-18T10:13:00", work),
    ]) + "\n", encoding="utf-8")
    base = [sys.executable, str(SCRIPT), "time", "reassign", str(preset), "--person", person,
            "--claude", str(tmp_path / "claude")]
    listed = subprocess.run(base, capture_output=True, text=True, cwd=tmp_path)
    assert listed.returncode == 0, listed.stderr
    assert "0:03" in listed.stdout and str(work) in listed.stdout
    assert not (work / "0_Admin").exists()
    written = subprocess.run(base + ["--write"], capture_output=True, text=True, cwd=tmp_path)
    assert written.returncode == 0, written.stderr
    assert "korrigiert" in (work / "0_Admin" / "Zeitaufwand" / f"{person}.md").read_text("utf-8")
    again = subprocess.run(base, capture_output=True, text=True, cwd=tmp_path)
    assert "Nothing to give anew." in again.stdout
