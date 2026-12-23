"""One Markdown source, many formats (core/render.py; docs/Designdokument.md, "One Markdown
source, many formats"): Pandoc called as a program of its own, the built file remembers its
source."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from core import render
from core.brand import XATTR_PREFIX
from core.render import RenderError


def which_of(*present):
    """A shutil.which that knows only the given programs."""
    return lambda name: f"/usr/bin/{name}" if name in present else None


def pandoc_says(version):
    def run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 0, stdout=f"pandoc {version}\nFeatures: +server\n", stderr="")
    return run


real = pytest.mark.skipif(shutil.which("pandoc") is None, reason="no pandoc here")


def needs_xattr():
    if not hasattr(os, "setxattr"):
        pytest.skip("no extended attributes here")


# --- finding Pandoc ---------------------------------------------------------------------------

def test_pandoc_is_found_with_its_version():
    assert render.find_pandoc(which=which_of("pandoc"), run=pandoc_says("3.14")) == ("/usr/bin/pandoc", (3, 14))


def test_without_pandoc_it_says_how_to_get_it():
    with pytest.raises(RenderError, match="pandoc.org"):
        render.find_pandoc(which=which_of(), run=pandoc_says("3.14"))


def test_an_old_pandoc_is_refused_with_its_version():
    # Mint 21.3 ships 2.9 from 2020
    with pytest.raises(RenderError, match="2.9"):
        render.find_pandoc(which=which_of("pandoc"), run=pandoc_says("2.9.2.1"))


# --- the program that sets the PDF ------------------------------------------------------------

def test_typst_is_preferred():
    assert render.pdf_engine(which=which_of("pdflatex", "lualatex", "typst")) == "typst"


def test_then_pdflatex_it_is_fast():
    # lualatex takes some 17 s for a page (unicode-math, TeX Live 2021), pdflatex 3.5 s
    assert render.pdf_engine(which=which_of("pdflatex", "lualatex")) == "pdflatex"


def test_lualatex_without_pdflatex():
    assert render.pdf_engine(which=which_of("lualatex")) == "lualatex"


def test_for_characters_pdflatex_lacks_a_unicode_engine():
    assert render.unicode_engine(which=which_of("pdflatex", "xelatex", "lualatex")) == "lualatex"
    assert render.unicode_engine(which=which_of("pdflatex", "xelatex")) == "xelatex"
    assert render.unicode_engine(which=which_of("pdflatex")) is None


def test_without_any_no_engine():
    assert render.pdf_engine(which=which_of()) is None


# --- where the result goes --------------------------------------------------------------------

@pytest.mark.parametrize("fmt, name", [
    ("pdf", "Bericht.pdf"), ("docx", "Bericht.docx"), ("pptx", "Bericht.pptx"),
    ("html", "Bericht.html"), ("slides", "Bericht.slides.html"),
    ("odt", "Bericht.odt"), ("odp", "Bericht.odp"),
])
def test_beside_the_source_by_default(tmp_path, fmt, name):
    assert render.target_for(tmp_path / "Bericht.md", fmt) == tmp_path / name


def test_into_a_folder_with_the_sources_name(tmp_path):
    out = tmp_path / "Ausgang"
    out.mkdir()
    assert render.target_for(tmp_path / "Bericht.md", "pdf", out) == out / "Bericht.pdf"


def test_or_to_a_file_named_outright(tmp_path):
    assert render.target_for(tmp_path / "Bericht.md", "pdf", tmp_path / "x.pdf") == tmp_path / "x.pdf"


def test_an_unknown_format_names_the_known_ones(tmp_path):
    with pytest.raises(RenderError, match="pdf.*docx"):
        render.target_for(tmp_path / "Bericht.md", "rtf")


# --- what Pandoc is asked ---------------------------------------------------------------------

def test_pdf_names_its_engine(tmp_path):
    cmd = render.pandoc_command(tmp_path / "a.md", tmp_path / "a.pdf", "pdf", pdf_engine="lualatex")
    assert cmd[:2] == ["pandoc", str(tmp_path / "a.md")]
    assert cmd[cmd.index("-o") + 1] == str(tmp_path / "a.pdf")
    assert "--pdf-engine=lualatex" in cmd and "--standalone" in cmd


def test_html_is_one_file_that_carries_its_pictures(tmp_path):
    cmd = render.pandoc_command(tmp_path / "a.md", tmp_path / "a.html", "html")
    assert "--embed-resources" in cmd and "--to=html5" in cmd


def test_slides_are_reveal_js_carried_inside(tmp_path):
    cmd = render.pandoc_command(tmp_path / "a.md", tmp_path / "a.slides.html", "slides")
    assert "--to=revealjs" in cmd and "--embed-resources" in cmd


def test_slides_take_reveal_js_from_here_when_given(tmp_path):
    cmd = render.pandoc_command(tmp_path / "a.md", tmp_path / "a.slides.html", "slides", reveal=tmp_path / "r")
    assert f"--variable=revealjs-url:{tmp_path / 'r'}" in cmd


@pytest.mark.parametrize("fmt", ["docx", "pptx", "odt"])
def test_office_formats_need_nothing_more(tmp_path, fmt):
    cmd = render.pandoc_command(tmp_path / "a.md", tmp_path / f"a.{fmt}", fmt)
    assert not any(part.startswith("--pdf-engine") or part.startswith("--to") for part in cmd)


def test_a_list_right_below_its_line_is_a_list(tmp_path):
    # Obsidian and PostFix write "It explains:\n- one": Pandoc's own Markdown wants an empty line
    cmd = render.pandoc_command(tmp_path / "a.md", tmp_path / "a.pdf", "pdf", pdf_engine="typst")
    assert "--from=markdown+lists_without_preceding_blankline" in cmd


@real
def test_real_list_right_below_its_line(tmp_path):
    try:
        render.find_pandoc()
    except RenderError as too_old:
        pytest.skip(str(too_old))
    source = tmp_path / "Liste.md"
    source.write_text("Es erklärt:\n- eins\n- zwei\n", encoding="utf-8")
    page = render.render(source, "html").read_text(encoding="utf-8")
    assert "<li>eins</li>" in page


def test_pictures_are_looked_for_beside_the_source(tmp_path):
    cmd = render.pandoc_command(tmp_path / "a.md", tmp_path / "out" / "a.pdf", "pdf", pdf_engine="typst")
    assert f"--resource-path={tmp_path}" in cmd


# --- the built file remembers its source ------------------------------------------------------

def test_the_mark_is_a_seiton_attribute():
    assert render.SOURCE_ATTR == XATTR_PREFIX + "source"


def test_a_built_file_knows_its_source(tmp_path):
    needs_xattr()
    source, built = tmp_path / "Bericht.md", tmp_path / "Bericht.pdf"
    source.write_text("x")
    built.write_text("y")
    render.mark_built(built, source)
    assert render.source_of(built) == source


def test_the_mark_is_relative_so_it_survives_moving_both(tmp_path):
    needs_xattr()
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "Bericht.md").write_text("x")
    (tmp_path / "a" / "Bericht.pdf").write_text("y")
    render.mark_built(tmp_path / "a" / "Bericht.pdf", tmp_path / "a" / "Bericht.md")
    (tmp_path / "a").rename(tmp_path / "b")
    assert render.source_of(tmp_path / "b" / "Bericht.pdf") == tmp_path / "b" / "Bericht.md"


def test_a_file_written_by_hand_has_no_source(tmp_path):
    (tmp_path / "Brief.pdf").write_text("y")
    assert render.source_of(tmp_path / "Brief.pdf") is None


# --- render: the whole way --------------------------------------------------------------------

class FakePandoc:
    """Writes the target as Pandoc would, and remembers what it was asked."""

    def __init__(self, version="3.14", fail=None, reveal_template="<script src=\"$revealjs-url$/dist/plugin/notes.js\">"):
        self.version, self.fail, self.calls = version, fail, []
        self.reveal_template = reveal_template

    def __call__(self, cmd, **kwargs):
        if "--version" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout=f"pandoc {self.version}\n", stderr="")
        if "--print-default-template=revealjs" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout=self.reveal_template, stderr="")
        self.calls.append((cmd, kwargs))
        if self.fail:
            return subprocess.CompletedProcess(cmd, 43, stdout="", stderr=self.fail)
        Path(cmd[cmd.index("-o") + 1]).write_text("built")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")


def test_render_builds_and_marks(tmp_path):
    needs_xattr()
    source = tmp_path / "Bericht.md"
    source.write_text("# Bericht\n")
    pandoc = FakePandoc()
    target = render.render(source, "pdf", which=which_of("pandoc", "lualatex"), run=pandoc)
    assert target == tmp_path / "Bericht.pdf" and target.read_text() == "built"
    assert render.source_of(target) == source
    assert "--pdf-engine=lualatex" in pandoc.calls[0][0]
    assert pandoc.calls[0][1]["cwd"] == tmp_path


def test_a_missing_source_is_said(tmp_path):
    with pytest.raises(RenderError, match="Bericht.md"):
        render.render(tmp_path / "Bericht.md", "pdf", which=which_of("pandoc", "typst"), run=FakePandoc())


def test_pdf_without_engine_says_what_to_install(tmp_path):
    source = tmp_path / "Bericht.md"
    source.write_text("x")
    with pytest.raises(RenderError, match="typst"):
        render.render(source, "pdf", which=which_of("pandoc"), run=FakePandoc())


def test_other_formats_need_no_pdf_engine(tmp_path):
    needs_xattr()
    source = tmp_path / "Bericht.md"
    source.write_text("x")
    assert render.render(source, "docx", which=which_of("pandoc"), run=FakePandoc()).name == "Bericht.docx"


def test_pandocs_complaint_is_passed_on(tmp_path):
    source = tmp_path / "Bericht.md"
    source.write_text("x")
    with pytest.raises(RenderError, match="Undefined control sequence"):
        render.render(source, "pdf", which=which_of("pandoc", "pdflatex"),
                      run=FakePandoc(fail="Error producing PDF.\n! Undefined control sequence."))


class EngineFussy(FakePandoc):
    """pdflatex fails on a character it does not know, the others build."""

    def __call__(self, cmd, **kwargs):
        if "--pdf-engine=pdflatex" in cmd:
            self.calls.append((cmd, kwargs))
            return subprocess.CompletedProcess(cmd, 43, stdout="", stderr=(
                "Error producing PDF.\n! LaTeX Error: Unicode character 🙂 (U+1F642)\n"
                "               not set up for use with LaTeX."))
        return super().__call__(cmd, **kwargs)


def test_a_character_pdflatex_does_not_know_goes_to_lualatex(tmp_path):
    needs_xattr()
    source = tmp_path / "Bericht.md"
    source.write_text("A → B 🙂")
    pandoc = EngineFussy()
    target = render.render(source, "pdf", which=which_of("pandoc", "pdflatex", "lualatex"), run=pandoc)
    assert target.read_text() == "built"
    engines = [next(p for p in cmd if p.startswith("--pdf-engine")) for cmd, _ in pandoc.calls]
    assert engines == ["--pdf-engine=pdflatex", "--pdf-engine=lualatex"]


def test_without_a_unicode_engine_it_says_which_character(tmp_path):
    source = tmp_path / "Bericht.md"
    source.write_text("🙂")
    with pytest.raises(RenderError, match="(?s)U\\+1F642.*texlive-luatex"):
        render.render(source, "pdf", which=which_of("pandoc", "pdflatex"), run=EngineFussy())


def test_a_latex_without_its_packages_says_what_to_install(tmp_path):
    source = tmp_path / "Bericht.md"
    source.write_text("x")
    with pytest.raises(RenderError, match="(?s)xcolor.sty.*texlive-latex-recommended.*[Tt]ypst"):
        render.render(source, "pdf", which=which_of("pandoc", "lualatex"),
                      run=FakePandoc(fail="Error producing PDF.\n! LaTeX Error: File `xcolor.sty' not found."))


def test_a_file_not_built_from_this_source_is_not_overwritten(tmp_path):
    source = tmp_path / "Bericht.md"
    source.write_text("x")
    (tmp_path / "Bericht.pdf").write_text("signed by hand")
    pandoc = FakePandoc()
    with pytest.raises(render.NotBuiltHere, match="not built from Bericht.md"):
        render.render(source, "pdf", which=which_of("pandoc", "typst"), run=pandoc)
    assert (tmp_path / "Bericht.pdf").read_text() == "signed by hand" and not pandoc.calls


def test_force_overwrites_it(tmp_path):
    needs_xattr()
    source = tmp_path / "Bericht.md"
    source.write_text("x")
    (tmp_path / "Bericht.pdf").write_text("old")
    render.render(source, "pdf", force=True, which=which_of("pandoc", "typst"), run=FakePandoc())
    assert (tmp_path / "Bericht.pdf").read_text() == "built"


def test_its_own_earlier_build_is_overwritten_without_asking(tmp_path):
    needs_xattr()
    source = tmp_path / "Bericht.md"
    source.write_text("x")
    kwargs = dict(which=which_of("pandoc", "typst"), run=FakePandoc())
    render.render(source, "pdf", **kwargs)
    render.render(source, "pdf", **kwargs)
    assert len(kwargs["run"].calls) == 2


def test_the_source_is_never_the_target(tmp_path):
    source = tmp_path / "Bericht.md"
    source.write_text("x")
    with pytest.raises(RenderError):
        render.render(source, "html", out=source, force=True, which=which_of("pandoc"), run=FakePandoc())
    assert source.read_text() == "x"


# --- with the real Pandoc, where there is one -------------------------------------------------



@real
@pytest.mark.parametrize("fmt, magic", [("docx", b"PK"), ("pptx", b"PK"), ("html", b"<!DOCTYPE html>")])
def test_real_pandoc_builds(tmp_path, fmt, magic):
    try:
        render.find_pandoc()
    except RenderError as too_old:
        pytest.skip(str(too_old))
    source = tmp_path / "Bericht.md"
    source.write_text("# Bericht\n\nÄpfel und Birnen.\n\n## Zweite Folie\n\n- eins\n", encoding="utf-8")
    target = render.render(source, fmt)
    assert target.read_bytes().startswith(magic)


@real
def test_real_pdf(tmp_path):
    if render.pdf_engine() is None:
        pytest.skip("no program to set PDF")
    try:
        render.find_pandoc()
    except RenderError as too_old:
        pytest.skip(str(too_old))
    source = tmp_path / "Bericht.md"
    source.write_text("# Bericht\n\nÄpfel und Birnen.\n", encoding="utf-8")
    try:
        target = render.render(source, "pdf")
    except RenderError as said:
        if "texlive-latex-recommended" in str(said):
            pytest.skip("the LaTeX here lacks packages")
        raise
    assert target.read_bytes().startswith(b"%PDF")


# --- the look lives in the project (step 2) ---------------------------------------------------

def make_style(folder, *names):
    style = folder / ".seiton" / "Style"
    style.mkdir(parents=True)
    for name in names:
        (style / name).write_text("body { color: teal }" if name.endswith(".css") else "x")
    return style


def test_the_nearest_style_folder_upwards(tmp_path):
    style = make_style(tmp_path, "style.css")
    (tmp_path / "32_Berichte" / "2026").mkdir(parents=True)
    assert render.find_style_dir(tmp_path / "32_Berichte" / "2026" / "Bericht.md") == style


def test_a_subproject_with_its_own_look_wins_as_a_whole(tmp_path):
    make_style(tmp_path, "style.css", "reference.docx")
    own = make_style(tmp_path / "Produkt", "style.css")
    assert render.find_style_dir(tmp_path / "Produkt" / "Bericht.md") == own
    args = render.style_args(own, "docx", None, tmp_path)
    assert not any("reference" in part for part in args)  # not mixed with the parent's


def test_without_a_style_folder_pandocs_own_look(tmp_path):
    assert render.find_style_dir(tmp_path / "Bericht.md") is None
    assert render.style_args(None, "pdf", "typst", tmp_path) == []


@pytest.mark.parametrize("fmt", ["docx", "pptx", "odt"])
def test_office_files_take_their_reference_document(tmp_path, fmt):
    style = make_style(tmp_path, f"reference.{fmt}")
    assert render.style_args(style, fmt, None, tmp_path) == [f"--reference-doc={style / f'reference.{fmt}'}"]


def test_word_does_not_take_the_powerpoint_reference(tmp_path):
    style = make_style(tmp_path, "reference.pptx")
    assert render.style_args(style, "docx", None, tmp_path) == []


@pytest.mark.parametrize("fmt", ["html", "slides"])
def test_web_pages_and_slides_carry_the_stylesheet_inside(tmp_path, fmt):
    # inside, not linked: the page is one file that keeps its look when sent on
    style = make_style(tmp_path, "style.css")
    work = tmp_path / "work"
    work.mkdir()
    args = render.style_args(style, fmt, None, work)
    assert len(args) == 1 and args[0].startswith("--include-in-header=")
    header = Path(args[0].split("=", 1)[1]).read_text()
    assert header.startswith("<style>") and "color: teal" in header


@pytest.mark.parametrize("engine, name", [("typst", "pdf.typ"), ("lualatex", "pdf.tex"), ("pdflatex", "pdf.tex")])
def test_a_pdf_takes_the_head_for_its_engine(tmp_path, engine, name):
    style = make_style(tmp_path, "pdf.typ", "pdf.tex")
    assert render.style_args(style, "pdf", engine, tmp_path) == [f"--include-in-header={style / name}"]


def test_pandoc_settings_of_ones_own_come_first(tmp_path):
    style = make_style(tmp_path, "pandoc.yaml", "reference.docx")
    args = render.style_args(style, "docx", None, tmp_path)
    assert args[0] == f"--defaults={style / 'pandoc.yaml'}" and len(args) == 2


def test_render_uses_the_projects_look(tmp_path):
    needs_xattr()
    style = make_style(tmp_path, "reference.docx")
    source = tmp_path / "Bericht.md"
    source.write_text("x")
    pandoc = FakePandoc()
    render.render(source, "docx", which=which_of("pandoc"), run=pandoc)
    assert f"--reference-doc={style / 'reference.docx'}" in pandoc.calls[0][0]


def test_render_can_leave_the_look_out(tmp_path):
    needs_xattr()
    make_style(tmp_path, "reference.docx")
    source = tmp_path / "Bericht.md"
    source.write_text("x")
    pandoc = FakePandoc()
    render.render(source, "docx", style=False, which=which_of("pandoc"), run=pandoc)
    assert not any("reference" in part for part in pandoc.calls[0][0])


@real
def test_real_slides_carry_the_projects_stylesheet(tmp_path):
    try:
        render.find_pandoc()
    except RenderError as too_old:
        pytest.skip(str(too_old))
    make_style(tmp_path, "style.css")
    source = tmp_path / "Bericht.md"
    source.write_text("# Bericht\n\n## Folie\n\nText.\n", encoding="utf-8")
    # Slides only with a copy of reveal.js here (installer --render): tests fetch nothing.
    formats = ("slides", "html") if _reveal_here() else ("html",)
    for fmt in formats:
        assert "color: teal" in render.render(source, fmt).read_text(encoding="utf-8")


def _reveal_here():
    done = subprocess.run(["pandoc", "--print-default-template=revealjs"], capture_output=True, text=True)
    return render.local_reveal(render.reveal_major(done.stdout)) is not None


@real
def test_real_slides_show_without_network(tmp_path):
    try:
        render.find_pandoc()
    except RenderError as too_old:
        pytest.skip(str(too_old))
    if not _reveal_here():
        pytest.skip("no copy of reveal.js here (./install.sh --render)")
    source = tmp_path / "Bericht.md"
    source.write_text("# Bericht\n\n## Folie\n\nText.\n", encoding="utf-8")
    page = render.render(source, "slides").read_text(encoding="utf-8")
    assert "unpkg.com" not in page and "Reveal.initialize" in page


# --- built files: from what, and out of date (step 3) -----------------------------------------

def built_pair(folder, name="Bericht", ending=".pdf", source_newer=False):
    source, target = folder / f"{name}.md", folder / f"{name}{ending}"
    source.write_text("x")
    target.write_text("y")
    render.mark_built(target, source)
    old, new = 1_700_000_000, 1_700_000_100
    os.utime(source, (new, new) if source_newer else (old, old))
    os.utime(target, (old, old) if source_newer else (new, new))
    return source, target


@pytest.mark.parametrize("name, fmt", [
    ("a.pdf", "pdf"), ("a.docx", "docx"), ("a.pptx", "pptx"), ("a.html", "html"),
    ("a.slides.html", "slides"), ("a.odt", "odt"), ("a.odp", "odp"), ("a.txt", None),
])
def test_the_format_of_a_built_file_from_its_ending(name, fmt):
    assert render.format_of(Path(name)) == fmt


def test_a_built_file_up_to_date(tmp_path):
    needs_xattr()
    source, target = built_pair(tmp_path)
    state = render.built_state(target)
    assert state.source == source and not state.stale and not state.lost


def test_a_built_file_older_than_its_source_is_out_of_date(tmp_path):
    needs_xattr()
    _, target = built_pair(tmp_path, source_newer=True)
    assert render.built_state(target).stale


def test_a_built_file_whose_source_is_gone(tmp_path):
    needs_xattr()
    source, target = built_pair(tmp_path)
    source.unlink()
    state = render.built_state(target)
    assert state.lost and not state.stale


def test_a_file_not_built_has_no_state(tmp_path):
    (tmp_path / "Brief.pdf").write_text("y")
    assert render.built_state(tmp_path / "Brief.pdf") is None


def test_the_built_files_below_a_folder(tmp_path):
    needs_xattr()
    (tmp_path / "sub").mkdir()
    (tmp_path / ".seiton").mkdir()
    _, a = built_pair(tmp_path, "a")
    _, b = built_pair(tmp_path / "sub", "b", ".docx")
    _, hidden = built_pair(tmp_path / ".seiton", "c")
    (tmp_path / "Brief.pdf").write_text("by hand")
    assert sorted(path for path, _ in render.built_files(tmp_path)) == [a, b]


def test_again_builds_only_what_is_out_of_date(tmp_path):
    needs_xattr()
    _, fresh = built_pair(tmp_path, "fresh")
    _, stale = built_pair(tmp_path, "stale", ".slides.html", source_newer=True)
    pandoc = FakePandoc()
    results = render.render_again(tmp_path, which=which_of("pandoc"), run=pandoc)
    assert [(target, problem) for target, problem in results] == [(stale, None)]
    cmd = pandoc.calls[0][0]
    assert cmd[cmd.index("-o") + 1] == str(stale) and "--to=revealjs" in cmd
    assert render.source_of(stale) == tmp_path / "stale.md"


def test_again_says_where_the_source_is_gone(tmp_path):
    needs_xattr()
    source, target = built_pair(tmp_path, source_newer=True)
    source.unlink()
    results = render.render_again(tmp_path, which=which_of("pandoc"), run=FakePandoc())
    assert results[0][0] == target and "Bericht.md" in results[0][1]


def test_again_goes_on_after_a_problem(tmp_path):
    needs_xattr()
    built_pair(tmp_path, "a", source_newer=True)
    built_pair(tmp_path, "b", ".docx", source_newer=True)
    results = render.render_again(tmp_path, which=which_of("pandoc"), run=FakePandoc())  # no PDF engine
    assert [(t.name, p is None) for t, p in results] == [("a.pdf", False), ("b.docx", True)]


# --- the offers grow with the document (step 3b) ----------------------------------------------

OFFICE = which_of("soffice")


def doc(*sections, title="# Bericht\n\n"):
    return title + "".join(f"## {name}\n\nText.\n\n" for name in sections)


def test_a_short_note_is_printed_and_edited_further_at_once():
    # a letter of ten lines wants out as a PDF, and into Word to be finished there (2026-12-10)
    assert render.offers("Lieber Herr Huber,\n\ndanke.\n", which=OFFICE) == ["pdf", "docx", "odt", "html"]


def test_empty_lines_and_the_front_matter_are_no_text():
    assert render.text_lines("---\ntitle: x\n---\n\nA\n\n\nB\n") == 2


def test_five_sections_make_slides():
    assert render.offers(doc("a", "b", "c", "d", "e"), which=OFFICE) == ["pdf", "docx", "odt", "html", "slides", "pptx", "odp"]


def test_four_sections_do_not_yet():
    assert "slides" not in render.offers(doc("a", "b", "c", "d"))


def test_length_alone_is_no_presentation():
    offered = render.offers("# Roman\n\n" + "Ein langer Satz.\n" * 500)
    assert "slides" not in offered and "pptx" not in offered


def test_the_title_is_no_section():
    assert render.sections("# A\n\n# B\n\n# C\n") == 3
    assert render.sections("# Titel\n\n## A\n\n## B\n") == 2


def test_headings_in_code_and_front_matter_do_not_count():
    text = "---\ntitle: x\n---\n\n```\n## no\n## no\n## no\n```\n## Ja\n"
    assert render.sections(text) == 1


def test_a_table_of_contents_from_five_sections():
    assert not render.toc_fits(doc("a", "b", "c", "d"))
    assert render.toc_fits(doc("a", "b", "c", "d", "e"))


def test_offers_read_a_file(tmp_path):
    (tmp_path / "a.md").write_text(doc("a", "b", "c", "d", "e"), encoding="utf-8")
    assert "slides" in render.offers_for(tmp_path / "a.md")


def test_a_table_of_contents_is_asked_of_pandoc(tmp_path):
    cmd = render.pandoc_command(tmp_path / "a.md", tmp_path / "a.pdf", "pdf", pdf_engine="typst", toc=True)
    assert "--toc" in cmd


def test_again_says_each_file_before_it_waits(tmp_path):
    needs_xattr()
    built_pair(tmp_path, "fresh")
    _, stale = built_pair(tmp_path, "stale", ".docx", source_newer=True)
    started = []
    render.render_again(tmp_path, on_start=started.append, which=which_of("pandoc"), run=FakePandoc())
    assert started == [stale]


# --- A4 unless one lives where Letter is the paper --------------------------------------------

@pytest.mark.parametrize("env, size", [
    ({"LANG": "de_AT.UTF-8"}, "a4"),
    ({"LANG": "en_GB.UTF-8"}, "a4"),
    ({"LANG": "en_US.UTF-8"}, None),  # Pandoc's own: Letter
    ({"LANG": "fr_CA.UTF-8"}, None),
    ({"LANG": "en_US.UTF-8", "LC_PAPER": "de_DE.UTF-8"}, "a4"),  # the paper's own setting wins
    ({"LANG": "de_DE.UTF-8", "LC_ALL": "en_US.UTF-8"}, None),
    ({}, "a4"),
])
def test_the_paper_follows_the_systems_setting(env, size):
    assert render.paper_size(env) == size


def test_a_pdf_is_set_on_that_paper(tmp_path):
    cmd = render.pandoc_command(tmp_path / "a.md", tmp_path / "a.pdf", "pdf", pdf_engine="typst", papersize="a4")
    assert "--variable=papersize:a4" in cmd


def test_other_formats_have_no_paper(tmp_path):
    cmd = render.pandoc_command(tmp_path / "a.md", tmp_path / "a.docx", "docx", papersize="a4")
    assert not any("papersize" in part for part in cmd)


def test_the_projects_pandoc_settings_come_after_and_win(tmp_path, monkeypatch):
    monkeypatch.setenv("LC_PAPER", "de_AT.UTF-8")
    style = make_style(tmp_path, "pandoc.yaml")
    source = tmp_path / "a.md"
    source.write_text("x")
    pandoc = FakePandoc()
    render.render(source, "pdf", which=which_of("pandoc", "typst"), run=pandoc)
    cmd = pandoc.calls[0][0]
    assert cmd.index(f"--defaults={style / 'pandoc.yaml'}") > cmd.index("--variable=papersize:a4")


def test_a_document_that_names_its_paper_keeps_it(tmp_path, monkeypatch):
    monkeypatch.setenv("LC_PAPER", "de_AT.UTF-8")
    source = tmp_path / "a.md"
    source.write_text("---\npapersize: letter\n---\n# A\n")
    pandoc = FakePandoc()
    render.render(source, "pdf", which=which_of("pandoc", "typst"), run=pandoc)
    assert not any("papersize" in part for part in pandoc.calls[0][0])


# --- slides without internet: reveal.js from here (installer --render) ------------------------

@pytest.mark.parametrize("template, major", [
    ('<script src="$revealjs-url$/dist/plugin/notes.js">', 6),  # Pandoc 3.14 and newer
    ('<script src="$revealjs-url$/plugin/notes/notes.js">', 5),  # Pandoc 3.1 (Ubuntu 24.04)
])
def test_which_reveal_js_pandoc_wants(template, major):
    assert render.reveal_major(template) == major


def make_reveal(home, version):
    (home / version / "dist").mkdir(parents=True)
    (home / version / "dist" / "reveal.js").write_text("x")
    return home / version


def test_the_newest_copy_of_the_wanted_major(tmp_path):
    make_reveal(tmp_path, "5.1.0")
    six = make_reveal(tmp_path, "6.0.2")
    make_reveal(tmp_path, "6.0.10")
    (tmp_path / "6.1.0").mkdir()  # no dist/reveal.js: not a copy
    assert render.local_reveal(6, tmp_path) == tmp_path / "6.0.10"
    assert render.local_reveal(5, tmp_path) == tmp_path / "5.1.0"
    assert render.local_reveal(7, tmp_path) is None
    assert render.local_reveal(6, tmp_path / "nowhere") is None
    assert six.exists()


def test_the_copies_lie_in_seitons_data(tmp_path):
    assert render.reveal_home({"XDG_DATA_HOME": str(tmp_path)}) == tmp_path / "seiton" / "reveal.js"
    assert render.reveal_home({"HOME": str(tmp_path)}) == tmp_path / ".local" / "share" / "seiton" / "reveal.js"


def test_render_takes_the_local_copy(tmp_path, monkeypatch):
    needs_xattr()
    home = tmp_path / "data" / "seiton" / "reveal.js"
    six = make_reveal(home, "6.0.2")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    source = tmp_path / "a.md"
    source.write_text("x")
    pandoc = FakePandoc()
    render.render(source, "slides", which=which_of("pandoc"), run=pandoc)
    assert f"--variable=revealjs-url:{six}" in pandoc.calls[-1][0]


def test_without_a_local_copy_pandoc_fetches_it(tmp_path, monkeypatch):
    needs_xattr()
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    source = tmp_path / "a.md"
    source.write_text("x")
    pandoc = FakePandoc()
    render.render(source, "slides", which=which_of("pandoc"), run=pandoc)
    assert not any("revealjs-url" in part for part in pandoc.calls[-1][0])


def test_without_copy_and_without_internet_it_says_how_to_get_one(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    source = tmp_path / "a.md"
    source.write_text("x")
    offline = FakePandoc(fail="[WARNING] Could not fetch resource https://unpkg.com/reveal.js@^6//dist/reveal.js")
    with pytest.raises(RenderError, match="install.sh --render"):
        render.render(source, "slides", which=which_of("pandoc"), run=offline)


# --- LibreOffice: ODT from Pandoc, ODP from Pandoc's PowerPoint through LibreOffice -----------

def test_impress_comes_with_powerpoint():
    assert "odp" not in render.offers(doc("a", "b", "c", "d"), which=OFFICE)
    assert "odp" in render.offers(doc("a", "b", "c", "d", "e"), which=OFFICE)


def test_impress_only_where_libreoffice_is():
    # Pandoc writes ODT itself; ODP needs LibreOffice to turn the PowerPoint
    offered = render.offers(doc("a", "b", "c", "d", "e"), which=which_of())
    assert "pptx" in offered and "odp" not in offered


def test_libreoffice_is_found_by_either_name():
    assert render.office_program(which=which_of("libreoffice")) == "/usr/bin/libreoffice"
    assert render.office_program(which=which_of("soffice", "libreoffice")) == "/usr/bin/soffice"
    assert render.office_program(which=which_of()) is None


def test_the_offers_fall_into_print_edit_further_and_turn_into():
    # PostFix: a button each; Scope: a submenu each (decided 2026-12-10)
    assert render.OFFER_GROUPS == {"print": ("pdf",),
                                   "text": ("docx", "odt", "html", "epub", "email", "email_pdf"),
                                   "transform": ("slides", "pptx", "odp")}
    offered = {f for group in render.OFFER_GROUPS.values() for f in group}
    assert set(render.FORMATS) | set(render.MAILS) == offered
    assert not set(render.FORMATS) & set(render.MAILS)  # a mail lays no file beside the note
    assert render.group_offers(["pdf", "odt", "html", "slides"]) == {
        "print": ["pdf"], "text": ["odt", "html"], "transform": ["slides"]}


def test_the_conversion_uses_a_profile_of_its_own(tmp_path):
    # an open LibreOffice of the user's neither blocks it nor is touched by it
    cmd = render.office_command("/usr/bin/soffice", tmp_path / "a.pptx", "odp", tmp_path / "work")
    assert cmd[0] == "/usr/bin/soffice" and "--headless" in cmd
    assert f"-env:UserInstallation={(tmp_path / 'work' / 'profile').as_uri()}" in cmd
    assert cmd[cmd.index("--convert-to") + 1] == "odp"
    assert cmd[cmd.index("--outdir") + 1] == str(tmp_path / "work")
    assert cmd[-1] == str(tmp_path / "a.pptx")


class FakeOffice(FakePandoc):
    """Pandoc as above; LibreOffice writes the converted file into its --outdir."""

    def __init__(self, office_fails=False):
        super().__init__()
        self.office_fails = office_fails

    def __call__(self, cmd, **kwargs):
        if cmd[0].endswith("soffice"):
            self.calls.append((cmd, kwargs))
            if self.office_fails:
                return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="Error: source file could not be loaded")
            src = Path(cmd[-1])
            out = Path(cmd[cmd.index("--outdir") + 1]) / (src.stem + "." + cmd[cmd.index("--convert-to") + 1])
            out.write_text("converted from " + src.read_text())
            return subprocess.CompletedProcess(cmd, 0, stdout="convert ...", stderr="")
        return super().__call__(cmd, **kwargs)


def test_impress_is_powerpoint_turned_by_libreoffice(tmp_path):
    needs_xattr()
    style = make_style(tmp_path, "reference.pptx")
    source = tmp_path / "Vortrag.md"
    source.write_text("x")
    fake = FakeOffice()
    target = render.render(source, "odp", which=which_of("pandoc", "soffice"), run=fake)
    assert target == tmp_path / "Vortrag.odp" and target.read_text() == "converted from built"
    pandoc_cmd, office_cmd = fake.calls[0][0], fake.calls[1][0]
    middle = Path(pandoc_cmd[pandoc_cmd.index("-o") + 1])
    assert middle.suffix == ".pptx" and middle.parent != tmp_path  # not beside the source
    assert f"--reference-doc={style / 'reference.pptx'}" in pandoc_cmd  # the project's slides look
    assert office_cmd[-1] == str(middle)
    assert render.source_of(target) == source
    assert sorted(p.name for p in tmp_path.iterdir()) == [".seiton", "Vortrag.md", "Vortrag.odp"]


def test_impress_without_libreoffice_says_so(tmp_path):
    source = tmp_path / "Vortrag.md"
    source.write_text("x")
    with pytest.raises(RenderError, match="LibreOffice"):
        render.render(source, "odp", which=which_of("pandoc"), run=FakeOffice())


def test_libreoffices_complaint_is_passed_on(tmp_path):
    source = tmp_path / "Vortrag.md"
    source.write_text("x")
    with pytest.raises(RenderError, match="could not be loaded"):
        render.render(source, "odp", which=which_of("pandoc", "soffice"), run=FakeOffice(office_fails=True))
    assert not (tmp_path / "Vortrag.odp").exists()


@real
def test_real_odt(tmp_path):
    try:
        render.find_pandoc()
    except RenderError as too_old:
        pytest.skip(str(too_old))
    source = tmp_path / "Bericht.md"
    source.write_text("# Bericht\n\nÄpfel und Birnen.\n", encoding="utf-8")
    assert render.render(source, "odt").read_bytes().startswith(b"PK")


@real
@pytest.mark.skipif(render.office_program() is None, reason="no LibreOffice here")
def test_real_odp(tmp_path):
    try:
        render.find_pandoc()
    except RenderError as too_old:
        pytest.skip(str(too_old))
    source = tmp_path / "Vortrag.md"
    source.write_text("# Vortrag\n\n## Eins\n\n- a\n\n## Zwei\n\n- b\n", encoding="utf-8")
    target = render.render(source, "odp")
    data = target.read_bytes()
    assert data.startswith(b"PK") and b"application/vnd.oasis.opendocument.presentation" in data


# --- printing: the PDF of Pandoc, on paper -----------------------------------------------------

def test_a_note_is_printed_as_its_pdf_and_nothing_stays(tmp_path, monkeypatch):
    source = tmp_path / "Umzug.md"
    source.write_text("x")
    sent = []

    def send(pdf, printer, title="", run=None):
        sent.append((Path(pdf).name, Path(pdf).read_text(), printer, title, Path(pdf).parent != tmp_path))
    monkeypatch.setattr("core.printers.send", send)
    render.print_markdown(source, "Brother_HL", which=which_of("pandoc", "typst"), run=FakePandoc())
    assert sent == [("Umzug.pdf", "built", "Brother_HL", "Umzug", True)]  # made apart, not beside
    assert sorted(p.name for p in tmp_path.iterdir()) == ["Umzug.md"]


def test_printing_says_what_pandoc_said(tmp_path, monkeypatch):
    source = tmp_path / "Umzug.md"
    source.write_text("x")
    monkeypatch.setattr("core.printers.send", lambda *a, **k: None)
    with pytest.raises(RenderError, match="typst"):
        render.print_markdown(source, "Brother_HL", which=which_of("pandoc"), run=FakePandoc())


def test_printing_says_what_the_printer_said(tmp_path, monkeypatch):
    from core import printers
    source = tmp_path / "Umzug.md"
    source.write_text("x")

    def refuse(*a, **k):
        raise printers.PrintError("lp: The printer or class does not exist.")
    monkeypatch.setattr("core.printers.send", refuse)
    with pytest.raises(RenderError, match="does not exist"):
        render.print_markdown(source, "Weg", which=which_of("pandoc", "typst"), run=FakePandoc())


def test_printing_is_possible_where_pandoc_and_a_pdf_program_are():
    assert render.can_print(which=which_of("pandoc", "typst"))
    assert not render.can_print(which=which_of("pandoc"))
    assert not render.can_print(which=which_of("typst"))


# --- EPUB from some 20 pages; a mail of the note (core/mail.py) -------------------------------

def test_a_book_from_some_twenty_pages():
    assert render.words("---\ntitle: a b c\n---\nEins zwei\ndrei\n") == 3
    assert "epub" not in render.offers("# Roman\n\n" + "Ein langer Satz.\n" * 2600)
    assert "epub" in render.offers("# Roman\n\n" + "Ein langer Satz.\n" * 2700)


def test_the_book_carries_the_projects_stylesheet(tmp_path):
    (tmp_path / "style.css").write_text("body { }")
    assert render.style_args(tmp_path, "epub", None, tmp_path) == [f"--css={tmp_path / 'style.css'}"]


def test_a_book_is_epub3(tmp_path):
    assert "--to=epub3" in render.pandoc_command(tmp_path / "a.md", tmp_path / "a.epub", "epub")
    assert render.target_for(tmp_path / "a.md", "epub") == tmp_path / "a.epub"


def test_a_mail_where_a_mail_program_or_mailto_is():
    assert "email" in render.offers("Hallo.\n", which=which_of("xdg-open"))
    assert "email" in render.offers("Hallo.\n", which=which_of("thunderbird"))
    assert "email" not in render.offers("Hallo.\n", which=which_of())


def test_the_pdf_attached_needs_thunderbird_and_a_pdf_program():
    assert "email_pdf" in render.offers("Hallo.\n", which=which_of("thunderbird", "typst"))
    assert "email_pdf" not in render.offers("Hallo.\n", which=which_of("thunderbird"))
    assert "email_pdf" not in render.offers("Hallo.\n", which=which_of("xdg-open", "typst"))
