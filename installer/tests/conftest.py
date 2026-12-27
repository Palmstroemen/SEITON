"""Guards for every installer test: none sees, stops or starts the real SEITON programs.
(2026-12-27: a test that answered every question with yes stopped the real clock and Headline,
which the restart after a new version found in /proc.)"""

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
