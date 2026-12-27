"""Guards for every installer test: none sees, stops or starts the real SEITON programs.
(2026-12-27: a test that answered every question with yes stopped the real clock and Headline,
which the restart after a new version found in /proc.)"""

import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from installer import seiton_install as inst  # noqa: E402


@pytest.fixture(autouse=True)
def no_real_programs(monkeypatch):
    def none(self):
        return []

    def refused(self, *args, **kwargs):
        raise AssertionError("a test reached the real programs")

    monkeypatch.setattr(inst.Programs, "running", none)
    monkeypatch.setattr(inst.Programs, "stop", refused)
    monkeypatch.setattr(inst.Programs, "start", refused)


def _stand_in_build(python, source, target):
    """pip install --target, as far as the tests need it: the files of source, the entry points
    in bin. The real build has its own test (test_install_versions.py)."""
    shutil.copytree(source, target, dirs_exist_ok=True)
    (target / "bin").mkdir(exist_ok=True)
    for point in inst.ENTRY_POINTS.values():
        (target / "bin" / point).write_text(f"#!{python}\n")


@pytest.fixture(autouse=True)
def no_real_build(monkeypatch):
    """No test builds with pip unless it says so: the venv of a test is a stand-in."""
    monkeypatch.setattr(inst, "pip_build", _stand_in_build)
