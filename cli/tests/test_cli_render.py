"""seiton render: a Markdown file as PDF, Word, PowerPoint, web page or slides (core/render.py)."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from cli import seiton_render
from core.render import RenderError

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def built(monkeypatch):
    """The core's render, replaced: it records what it was asked and builds nothing."""
    calls = []

    def fake(source, fmt, out=None, *, force=False, style=True, toc=False):
        calls.append((Path(source), fmt, out, force))
        return Path(source).with_suffix("." + fmt)

    monkeypatch.setattr(seiton_render, "render", fake)
    return calls


def test_pdf_is_the_default(built, capsys):
    assert seiton_render.main(["Bericht.md"]) == 0
    assert built == [(Path("Bericht.md"), "pdf", None, False)]
    assert "Bericht.pdf" in capsys.readouterr().out


def test_several_formats_at_once(built):
    assert seiton_render.main(["Bericht.md", "--to", "pdf", "--to", "docx,slides"]) == 0
    assert [fmt for _, fmt, _, _ in built] == ["pdf", "docx", "slides"]


def test_several_files(built):
    assert seiton_render.main(["a.md", "b.md", "--to", "html"]) == 0
    assert [source.name for source, *_ in built] == ["a.md", "b.md"]


def test_out_and_force_are_passed_on(built):
    seiton_render.main(["Bericht.md", "--out", "Ausgang", "--force"])
    assert built == [(Path("Bericht.md"), "pdf", "Ausgang", True)]


def test_one_named_file_cannot_take_several_results(built, capsys, tmp_path):
    assert seiton_render.main(["a.md", "b.md", "--out", str(tmp_path / "x.pdf")]) == 2
    assert "--out" in capsys.readouterr().err and not built


def test_an_unknown_format_is_refused_before_anything_is_built(built, capsys):
    assert seiton_render.main(["Bericht.md", "--to", "pdf,rtf"]) == 2
    assert "rtf" in capsys.readouterr().err and not built


def test_a_problem_is_said_and_the_rest_still_built(monkeypatch, capsys):
    def fake(source, fmt, out=None, *, force=False, style=True, toc=False):
        if Path(source).name == "a.md":
            raise RenderError("a.md does not exist.")
        return Path(source).with_suffix(".pdf")

    monkeypatch.setattr(seiton_render, "render", fake)
    assert seiton_render.main(["a.md", "b.md"]) == 1
    said = capsys.readouterr()
    assert "a.md does not exist." in said.err and "b.pdf" in said.out


@pytest.mark.skipif(shutil.which("pandoc") is None, reason="no pandoc here")
def test_through_the_one_command(tmp_path):
    (tmp_path / "Bericht.md").write_text("# Bericht\n\nText.\n", encoding="utf-8")
    result = subprocess.run([sys.executable, str(REPO / "cli" / "seiton.py"), "render",
                             str(tmp_path / "Bericht.md"), "--to", "html"],
                            capture_output=True, text=True)
    if "too old" in result.stderr:
        pytest.skip(result.stderr)
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "Bericht.html").exists()


def test_no_style_leaves_the_projects_look_out(monkeypatch):
    seen = []
    monkeypatch.setattr(seiton_render, "render",
                        lambda source, fmt, out=None, *, force=False, style=True, toc=False: seen.append(style) or Path("x"))
    seiton_render.main(["Bericht.md", "--no-style"])
    seiton_render.main(["Bericht.md"])
    assert seen == [False, True]


def test_again_builds_what_is_out_of_date_below_the_folders(monkeypatch, capsys, tmp_path):
    asked = []

    def fake_again(folder, *, style=True, on_start=None):
        asked.append((Path(folder), style))
        return [(Path(folder) / "a.pdf", None), (Path(folder) / "b.docx", "its source b.md is gone.")]

    monkeypatch.setattr(seiton_render, "render_again", fake_again)
    assert seiton_render.main(["--again", str(tmp_path), "--no-style"]) == 1
    said = capsys.readouterr()
    assert asked == [(tmp_path, False)]
    assert "a.pdf" in said.out and "b.docx: its source b.md is gone." in said.err


def test_again_without_a_folder_is_here(monkeypatch, capsys):
    asked = []
    monkeypatch.setattr(seiton_render, "render_again",
                        lambda folder, *, style=True, on_start=None: asked.append(Path(folder)) or [])
    assert seiton_render.main(["--again"]) == 0
    assert asked == [Path(".")] and "Nothing is out of date." in capsys.readouterr().out


def test_without_files_and_without_again_it_asks_for_a_file(capsys):
    with pytest.raises(SystemExit):
        seiton_render.main([])


def test_offers_lists_what_fits(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr("core.render.office_program", lambda which=None: "/usr/bin/soffice")
    (tmp_path / "a.md").write_text("# A\n\n" + "".join(f"## {n}\n\nx\n\n" for n in range(5)), encoding="utf-8")
    assert seiton_render.main(["--offers", str(tmp_path / "a.md")]) == 0
    assert capsys.readouterr().out.split() == ["pdf", "docx", "odt", "html", "slides", "pptx", "odp"]


def test_offers_lists_only_files(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr("core.mail.can_mail", lambda which=None: True)
    (tmp_path / "a.md").write_text("Hallo.\n", encoding="utf-8")
    assert seiton_render.main(["--offers", str(tmp_path / "a.md")]) == 0
    assert "email" not in capsys.readouterr().out.split()


def test_toc_is_passed_on(built, monkeypatch):
    seen = []
    monkeypatch.setattr(seiton_render, "render",
                        lambda source, fmt, out=None, *, force=False, style=True, toc=False: seen.append(toc) or Path("x"))
    seiton_render.main(["Bericht.md", "--toc"])
    assert seen == [True]


def test_the_rights_note_comes_before_the_build(built, monkeypatch, capsys):
    asked = []
    monkeypatch.setattr(seiton_render, "rights_note_text",
                        lambda source, target: asked.append(Path(target).name) or "Bilanz.pdf will contain …")
    assert seiton_render.main(["Bilanz.md"]) == 0
    said = capsys.readouterr()
    assert asked == ["Bilanz.pdf"] and "Note: Bilanz.pdf will contain …" in said.err and built


def test_quiet_leaves_the_note_out(built, monkeypatch, capsys):
    monkeypatch.setattr(seiton_render, "rights_note_text", lambda source, target: "something")
    seiton_render.main(["Bilanz.md", "--quiet"])
    assert "something" not in capsys.readouterr().err


def test_it_says_what_it_is_making_before_it_waits(built, capsys):
    seiton_render.main(["Bericht.md", "--to", "pdf,docx"])
    err = capsys.readouterr().err
    assert "Making Bericht.pdf …" in err and "Making Bericht.docx …" in err


def test_again_says_each_file_before_it_waits(monkeypatch, capsys, tmp_path):
    def fake_again(folder, *, style=True, on_start=None):
        on_start(Path(folder) / "a.pdf")
        return [(Path(folder) / "a.pdf", None)]

    monkeypatch.setattr(seiton_render, "render_again", fake_again)
    seiton_render.main(["--again", str(tmp_path)])
    assert "Making a.pdf …" in capsys.readouterr().err
