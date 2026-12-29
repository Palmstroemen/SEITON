import pytest

import core.thumbnailer.markdown_thumbnailer as thumb
from core.thumbnailer.markdown_thumbnailer import (
    SAFE_MAX_INPUT_BYTES,
    SAFE_MAX_INPUT_LINES,
    SAFE_MAX_LINE_LENGTH,
    _read_markdown_safely,
    detect_note_style,
    extract_background_color,
    markdown_to_snippet,
    normalize_hex_color,
    sanitize_markdown_for_preview,
)
from core.brand import META_DIR


def test_normalize_hex_color():
    assert normalize_hex_color("#abc") == "#aabbcc"
    assert normalize_hex_color("#A1B2C3") == "#a1b2c3"
    assert normalize_hex_color("evil", default="#ffffff") == "#ffffff"


def test_extract_background_color_frontmatter():
    md = """---
background_color: "#FFEEAA"
---
# Note
text
"""
    assert extract_background_color(md) == "#ffeeaa"


def test_extract_background_color_body_fallback():
    md = """
title: test
background_color: #ccdd11
text
"""
    assert extract_background_color(md) == "#ccdd11"


def test_sanitize_markdown_for_preview_removes_script_and_controls():
    raw = "<script>alert(1)</script>\x00Hello [x](javascript:alert(1))"
    clean = sanitize_markdown_for_preview(raw)
    assert "<script>" not in clean.lower()
    assert "\x00" not in clean
    assert "Hello" in clean
    assert "javascript:" not in clean.lower()


def test_markdown_to_snippet_strips_markup():
    md = """---
background_color: #ffeecc
---
# Heading
- item 1
1. item 2
Paragraph line.
"""
    snippet = markdown_to_snippet(md)
    assert "Heading" in snippet
    assert "item 1" in snippet
    assert "Paragraph line." in snippet


def test_detect_note_style_uses_line_thresholds():
    short = "\n".join(f"line {i}" for i in range(9))
    medium = "\n".join(f"line {i}" for i in range(10))
    medium_high = "\n".join(f"line {i}" for i in range(99))
    long_note = "\n".join(f"line {i}" for i in range(100))
    assert detect_note_style(short) == "postit"
    assert detect_note_style(medium) == "sheet"
    assert detect_note_style(medium_high) == "sheet"
    assert detect_note_style(long_note) == "notebook"


def test_detect_note_style_prefers_config_inside_settings_folder(tmp_path):
    path = tmp_path / "Project" / META_DIR / "Manifest.md"
    path.parent.mkdir(parents=True)
    text = "\n".join(f"line {i}" for i in range(50))
    assert detect_note_style(text, input_path=path) == "config"


def test_detect_note_style_prefers_config_inside_other_case_settings_folder(tmp_path):
    path = tmp_path / "Project" / META_DIR.upper() / "Manifest.md"
    path.parent.mkdir(parents=True)
    text = "\n".join(f"line {i}" for i in range(50))
    assert detect_note_style(text, input_path=path) == "config"


def test_detect_note_style_detects_long_structured_ai_chat():
    lines = []
    for i in range(10):
        lines.append(f"User: question {i}")
        lines.append(f"Assistant: answer {i}")
    md = "\n".join(lines)
    assert detect_note_style(md) == "chat"


def test_detect_note_style_chat_not_triggered_for_single_speaker():
    lines = [f"User: question {i}" for i in range(20)]
    md = "\n".join(lines)
    assert detect_note_style(md) == "sheet"


def test_detect_note_style_explicit_style_overrides_autodetect_and_path(tmp_path):
    path = tmp_path / "Project" / META_DIR / "Templates.md"
    path.parent.mkdir(parents=True)
    md = """---
note_style: postit
---
line a
line b
line c
"""
    assert detect_note_style(md, input_path=path) == "postit"


def test_read_markdown_safely_clips_bytes_lines_and_line_length(tmp_path):
    source = tmp_path / "big.md"
    giant_line = "x" * (SAFE_MAX_LINE_LENGTH + 300)
    many_lines = [f"line {i}" for i in range(SAFE_MAX_INPUT_LINES + 500)]
    data = ("header\n" + giant_line + "\n" + "\n".join(many_lines)).encode("utf-8")
    # Force byte clipping too.
    source.write_bytes(data + (b"z" * SAFE_MAX_INPUT_BYTES))

    text, truncated = _read_markdown_safely(source)
    assert truncated is True
    lines = text.splitlines()
    assert len(lines) <= SAFE_MAX_INPUT_LINES
    assert max(len(line) for line in lines) <= SAFE_MAX_LINE_LENGTH


def test_generate_thumbnail_writes_fallback_png_when_pillow_missing(tmp_path, monkeypatch):
    src = tmp_path / "note.md"
    out = tmp_path / "thumb.png"
    src.write_text("tiny note", encoding="utf-8")

    monkeypatch.setattr(thumb, "Image", None)
    monkeypatch.setattr(thumb, "ImageDraw", None)
    monkeypatch.setattr(thumb, "ImageFont", None)

    code = thumb.generate_thumbnail(src, out, 256)
    assert code == 0
    assert out.exists()
    assert out.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")


def test_generate_thumbnail_returns_error_for_missing_input_file(tmp_path):
    missing = tmp_path / "does-not-exist.md"
    out = tmp_path / "thumb.png"
    code = thumb.generate_thumbnail(missing, out, 256)
    assert code == 1
    assert not out.exists()


@pytest.mark.parametrize("markdown, shown", [
    ("**A structure for your files.**", "A structure for your files."),
    ("**Bold over\ntwo lines** here", "Bold over\ntwo lines here"),
    ("an *important* and _quiet_ ~~old~~ ==new== word", "an important and quiet old new word"),
    ("***both***, `code` and `__init__`", "both, code and __init__"),
    ("![Logo](logo.png) and [[Notes/Plan|the plan]] or [[Plan]]", "Logo and the plan or Plan"),
    ("> quoted\n- [ ] open\n- [x] done\n\n---\nend", "quoted\nopen\ndone\nend"),
])
def test_the_snippet_shows_the_words_without_markdown_signs(markdown, shown):
    assert markdown_to_snippet(markdown) == shown


@pytest.mark.parametrize("text", [
    "4_Finanz and my_file_name.md", "2 * 3 * 4 = 24", "SEITON_Test/1_Projekt_A", "a ** b", "**never closed",
])
def test_names_and_sums_keep_their_signs(text):
    assert markdown_to_snippet(text) == text


@pytest.mark.parametrize("style", ["postit", "sheet", "notebook", "cloud", "chat"])
@pytest.mark.parametrize("size", [64, 128, 256, 512])
@pytest.mark.parametrize("words", [
    "and they only appear when you need them. ", "WWWW MMMM ", "Donaudampfschifffahrtsgesellschaftskapitän ", "iiii "])
def test_the_text_stays_on_the_paper(tmp_path, monkeypatch, style, size, words):
    """2026-12-29: the lines were broken by a count of letters and ran over the sheet's edge."""
    pytest.importorskip("PIL")
    from PIL import Image, ImageDraw
    boxes, drawn = [], []
    paper, text = thumb._draw_paper, ImageDraw.ImageDraw.text

    def note_paper(*args):
        boxes.append(paper(*args)[0])
        return paper(*args)

    def note_text(self, xy, line, **rest):
        drawn.append(self.textbbox(xy, line, font=rest["font"]))
        return text(self, xy, line, **rest)

    monkeypatch.setattr(thumb, "_draw_paper", note_paper)
    monkeypatch.setattr(ImageDraw.ImageDraw, "text", note_text)
    out = tmp_path / "thumb.png"
    thumb.render_note_thumbnail(f"---\nnote_style: {style}\n---\n" + words * 40, out, size=size)
    assert Image.open(out).size == (size, size)
    left, _top, right, bottom = boxes[0]
    assert drawn or size == 64  # there a cloud and a bubble have no room for a line
    assert all(box[0] >= left - 1 and box[2] <= right + 1 and box[3] <= bottom + 1 for box in drawn)


def test_only_a_text_that_goes_on_ends_with_dots(tmp_path, monkeypatch):
    pytest.importorskip("PIL")
    from PIL import ImageDraw
    drawn = []
    monkeypatch.setattr(ImageDraw.ImageDraw, "text", lambda self, xy, line, **rest: drawn.append(line))
    thumb.render_note_thumbnail("\n".join("abcdefg"), tmp_path / "a.png")  # seven lines: a full Post-it
    assert drawn == list("abcdefg")
    drawn.clear()
    thumb.render_note_thumbnail("\n".join("abcdefgh"), tmp_path / "b.png")
    assert drawn == [*"abcdef", "g…"]


@pytest.mark.parametrize("piece", ["**a ", "_a ", "`a", "[[", "![", "<", "* * ", "> "])
def test_a_text_full_of_unclosed_signs_does_not_take_long(piece):
    """The file browsers run this on any note, also on one from somebody else."""
    import time
    start = time.monotonic()
    markdown_to_snippet(piece * (2_000_000 // len(piece)), max_lines=12)
    assert time.monotonic() - start < 5
