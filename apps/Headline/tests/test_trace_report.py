"""The Headline tells the clock where the person wrote last (apps/Headline/trace_report.py,
"Designdocument Time.md" 4.6): from the newest own prompt in the Claude transcripts the nearest
project and its person, with the prompt's time; anew each beat, so a Headline that is gone is no
longer believed, and the file goes away at its end. No Qt timer runs here: beat() is called."""

import json
from datetime import datetime
from pathlib import Path

from apps.Headline import trace_report as tr
from core import clock_sources as cs
from core.time_traces import Prompt


class Watch:
    def __init__(self, prompt=None):
        self.prompt = prompt

    def poll(self, now):
        return self.prompt


def _project(path):
    (path / ".seiton").mkdir(parents=True)
    (path / ".seiton" / "Project.md").write_text("# SEITON Project\n", encoding="utf-8")
    return path


def test_the_newest_prompt_becomes_its_project_and_person(tmp_path):
    project = _project(tmp_path / "SEITON")
    (project / "apps").mkdir()
    at = datetime(2026, 12, 13, 10, 0).astimezone()
    place = tmp_path / "run" / "trace.json"
    report = tr.TraceReport(place, Watch(Prompt(at, project / "apps")), now=lambda: at.timestamp() + 30,
                            person_of=lambda p: "oliver")
    report.beat()
    data = json.loads(place.read_text(encoding="utf-8"))
    assert data == {"project": str(project), "person": "oliver", "at": at.timestamp(),
                    "written": at.timestamp() + 30}
    assert cs.HeadlineTrace(place, now=lambda: at.timestamp() + 60)() == (project, "oliver")
    report.stop()
    assert not place.exists()


def test_without_a_prompt_nothing_is_written_and_a_folder_in_no_project_is_told_so(tmp_path):
    place = tmp_path / "trace.json"
    report = tr.TraceReport(place, Watch(None), now=lambda: 1000.0, person_of=lambda p: "o")
    report.beat()
    assert not place.exists()
    report.watch = Watch(Prompt(datetime(2026, 12, 13, 10, 0).astimezone(), tmp_path / "loose"))
    report.beat()
    assert json.loads(place.read_text(encoding="utf-8"))["project"] is None


def test_a_failing_watch_does_not_end_the_headline(tmp_path):
    class Broken:
        def poll(self, now):
            raise OSError("gone")
    report = tr.TraceReport(tmp_path / "trace.json", Broken(), now=lambda: 1000.0, person_of=lambda p: "o")
    report.beat()  # no exception
