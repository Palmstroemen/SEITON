"""Scope and render (core/render.py): built files say where they come from, a Markdown file
offers the formats that fit it, and is built in the background (the bridge's thread)."""

import os
import subprocess
from pathlib import Path

import pytest

import core.render as render_module
from core.brand import META_DIR, env_name
from core.render import mark_built
from core.scope_api import ScopeApi


def needs_xattr():
    if not hasattr(os, "setxattr"):
        pytest.skip("no extended attributes here")


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.delenv(env_name("ACL_MODE"), raising=False)
    root = tmp_path / "Data"
    root.mkdir()
    return root


def entry_named(api, folder, name):
    return next(e for e in api.list_entries(str(folder)) if e["name"] == name)


def test_a_built_file_says_from_what(folder):
    needs_xattr()
    (folder / "Bericht.md").write_text("x")
    (folder / "Bericht.pdf").write_text("y")
    mark_built(folder / "Bericht.pdf", folder / "Bericht.md")
    old, new = 1_700_000_000, 1_700_000_100
    os.utime(folder / "Bericht.md", (old, old))
    os.utime(folder / "Bericht.pdf", (new, new))
    api = ScopeApi(str(folder))
    entry = entry_named(api, folder, "Bericht.pdf")
    assert entry["builtFrom"] == "Bericht.md" and entry["builtStale"] is False
    assert entry["builtSource"] == str((folder / "Bericht.md").resolve()) and entry["builtFormat"] == "pdf"
    os.utime(folder / "Bericht.md", (new + 50, new + 50))
    assert entry_named(api, folder, "Bericht.pdf")["builtStale"] is True


def test_other_files_say_nothing_of_it(folder):
    (folder / "Brief.pdf").write_text("y")
    (folder / "Notiz.md").write_text("y")
    api = ScopeApi(str(folder))
    for name in ("Brief.pdf", "Notiz.md"):
        assert "builtFrom" not in entry_named(api, folder, name)


def test_a_markdown_file_offers_what_fits(folder):
    (folder / "Kurz.md").write_text("Danke.\n")
    (folder / "Lang.md").write_text("# T\n\n" + "".join(f"## {s}\n\nx\n\n" for s in "abcde"))
    (folder / "Bild.png").write_bytes(b"x")
    api = ScopeApi(str(folder))
    assert api.render_offers(str(folder / "Kurz.md"))[:2] == ["pdf", "docx"] and "slides" not in api.render_offers(str(folder / "Kurz.md"))
    assert "slides" in api.render_offers(str(folder / "Lang.md"))
    assert api.render_offers(str(folder / "Bild.png")) == []
    assert api.render_offers(str(folder / "fehlt.md")) == []


def test_render_builds_and_says_where(folder, monkeypatch):
    needs_xattr()
    (folder / "Bericht.md").write_text("x")

    def fake_run(cmd, **kwargs):
        if "--version" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout="pandoc 3.14\n", stderr="")
        Path(cmd[cmd.index("-o") + 1]).write_text("built")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(render_module.subprocess, "run", fake_run)
    monkeypatch.setattr(render_module.shutil, "which", lambda name: f"/usr/bin/{name}" if name == "pandoc" else None)
    result = ScopeApi(str(folder)).render_file(str(folder / "Bericht.md"), "docx")
    assert result == {"ok": True, "path": str(folder / "Bericht.docx"), "message": ""}


def test_render_says_what_went_wrong(folder, monkeypatch):
    (folder / "Bericht.md").write_text("x")
    (folder / "Bericht.pdf").write_text("by hand")
    result = ScopeApi(str(folder)).render_file(str(folder / "Bericht.md"), "pdf")
    assert result["ok"] is False and "--force" not in result["message"] and "Bericht.pdf" in result["message"]
    assert (folder / "Bericht.pdf").read_text() == "by hand"


def test_the_note_before_building_is_empty_without_rights(folder):
    (folder / "Bericht.md").write_text("x")
    assert ScopeApi(str(folder)).render_note(str(folder / "Bericht.md"), "pdf") == ""


def test_render_needs_the_right_to_write_there(folder, monkeypatch):
    project = folder / "P"
    (project / META_DIR).mkdir(parents=True)
    (project / META_DIR / "Project.md").write_text("# SEITON Project\n")
    (project / META_DIR / "ACLs.md").write_text(
        "# Permissions\n\n## Leser\n- /*: read\n\n# Users\nmia: Leser\n")
    (project / "Bericht.md").write_text("x")
    monkeypatch.setenv(env_name("ACL_MODE"), "enforce")
    monkeypatch.setenv(env_name("ACL_USER"), "mia")
    result = ScopeApi(str(project)).render_file(str(project / "Bericht.md"), "html")
    assert result["ok"] is False and not (project / "Bericht.html").exists()


def test_the_name_of_what_is_made(folder):
    (folder / "Bericht.md").write_text("x")
    api = ScopeApi(str(folder))
    assert api.render_target_name(str(folder / "Bericht.md"), "slides") == "Bericht.slides.html"
    assert api.render_target_name(str(folder / "Bericht.md"), "rtf") == ""


# --- printing: Pandoc's PDF on a printer (core/render.py print_markdown) ------------------------

def test_a_note_is_printed_through_render(folder, monkeypatch):
    (folder / "Kurz.md").write_text("x")
    api = ScopeApi(str(folder))
    asked = []
    monkeypatch.setattr("core.scope_api.render_print_markdown", lambda source, printer: asked.append((source.name, printer)))
    assert api.print_file(str(folder / "Kurz.md"), "Brother_HL") == {"ok": True, "message": ""}
    assert asked == [("Kurz.md", "Brother_HL")]


def test_what_went_wrong_in_printing_is_said(folder, monkeypatch):
    from core.render import RenderError
    (folder / "Kurz.md").write_text("x")
    (folder / "Bild.png").write_bytes(b"png")
    api = ScopeApi(str(folder))

    def refuse(source, printer):
        raise RenderError("Weg did not print Kurz.md: no such printer")
    monkeypatch.setattr("core.scope_api.render_print_markdown", refuse)
    assert api.print_file(str(folder / "Kurz.md"), "Weg") == {"ok": False, "message": "Weg did not print Kurz.md: no such printer"}
    assert api.print_file(str(folder / "Bild.png"), "Weg")["ok"] is False


def test_the_printers_only_where_printing_through_pandoc_works(folder, monkeypatch):
    api = ScopeApi(str(folder))
    monkeypatch.setattr("core.scope_api.render_printers", lambda: [{"name": "P", "label": "P"}])
    monkeypatch.setattr("core.scope_api.render_can_print", lambda: True)
    assert api.render_printers() == [{"name": "P", "label": "P"}]
    monkeypatch.setattr("core.scope_api.render_can_print", lambda: False)
    assert api.render_printers() == []


# --- a new mail of the note (core/mail.py) ---------------------------------------------------------

def test_a_note_goes_into_a_mail_through_core_mail(folder, monkeypatch):
    (folder / "Kurz.md").write_text("x")
    api = ScopeApi(str(folder))
    asked = []
    monkeypatch.setattr("core.scope_api.render_mail_note",
                        lambda source, attach_pdf: asked.append((source.name, attach_pdf)))
    assert api.mail_file(str(folder / "Kurz.md")) == {"ok": True, "message": ""}
    assert api.mail_file(str(folder / "Kurz.md"), True) == {"ok": True, "message": ""}
    assert asked == [("Kurz.md", False), ("Kurz.md", True)]


def test_what_went_wrong_with_the_mail_is_said(folder, monkeypatch):
    from core.render import RenderError
    (folder / "Kurz.md").write_text("x")
    (folder / "Bild.png").write_bytes(b"png")
    api = ScopeApi(str(folder))

    def refuse(source, attach_pdf):
        raise RenderError("A mail with the PDF attached needs Thunderbird")
    monkeypatch.setattr("core.scope_api.render_mail_note", refuse)
    assert api.mail_file(str(folder / "Kurz.md"), True)["message"].startswith("A mail with the PDF")
    assert api.mail_file(str(folder / "Bild.png"))["ok"] is False
