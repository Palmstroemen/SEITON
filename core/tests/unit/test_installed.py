"""Which SEITON runs: an installed version or the repository (core/installed.py)."""

import json

from core import installed


def test_an_installed_version_tells_its_name(tmp_path):
    (tmp_path / installed.VERSION_FILE).write_text(json.dumps({"version": "2026-12-27-aa0ec41", "commit": "aa0ec41f"}))
    assert installed.describe(tmp_path) == {"mode": "installed", "version": "2026-12-27-aa0ec41", "commit": "aa0ec41f"}


def test_the_repository_is_the_development_mode(tmp_path):
    assert installed.describe(tmp_path) == {"mode": "development", "version": "", "commit": ""}
    (tmp_path / installed.VERSION_FILE).write_text("not json")
    assert installed.describe(tmp_path)["mode"] == "development"


def test_the_installer_writes_what_it_reads():
    from installer import seiton_install as inst
    assert inst.VERSION_FILE == installed.VERSION_FILE
