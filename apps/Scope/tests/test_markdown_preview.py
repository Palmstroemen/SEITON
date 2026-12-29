"""Scope draws its own Markdown previews: the renderer it starts must exist (in the repository
and in the installed app, both have scripts/ next to apps/)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QGuiApplication  # noqa: E402

sys.path.insert(0, str(REPO))
from apps.Scope.Scope import Thumbnailer  # noqa: E402


def test_the_markdown_renderer_scope_starts_exists():
    QGuiApplication.instance() or QGuiApplication([])
    assert Thumbnailer()._md_thumbnailer.is_file()


def test_a_markdown_file_gets_a_preview(tmp_path, monkeypatch):
    QGuiApplication.instance() or QGuiApplication([])
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    note = tmp_path / "Notiz.md"
    note.write_text("# Titel\n\nEin Absatz.\n", encoding="utf-8")
    thumbs = Thumbnailer()
    target = tmp_path / "out" / "preview.png"
    uri = thumbs._generate_thumbnail(note, target, "text/markdown")
    assert uri == target.as_uri()
    assert target.stat().st_size > 0
