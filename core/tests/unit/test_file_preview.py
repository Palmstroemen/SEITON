"""What the preview pane of Scope shows of an entry ("Designdocument File browser.md", step 4):
the kind, the text of text and Markdown files (cut at a limit), the first page of a PDF."""

from __future__ import annotations

from pathlib import Path

from core import file_preview as fp


def test_kinds_by_name_and_content(tmp_path):
    (tmp_path / "Fotos").mkdir()
    files = {
        "a.png": b"\x89PNG\r\n\x1a\n", "b.JPG": b"\xff\xd8", "c.svg": b"<svg/>",
        "d.pdf": b"%PDF-1.4", "e.md": b"# Hallo", "f.markdown": b"x",
        "g.txt": b"text", "h.py": b"print(1)\n", "i.json": b"{}", "Makefile": b"all:\n\techo\n",
        "j.bin": b"\x00\x01\x02", "k.ods": b"PK\x03\x04\x00\x00",
    }
    for name, data in files.items():
        (tmp_path / name).write_bytes(data)
    kinds = {name: fp.kind_of(tmp_path / name) for name in [*files, "Fotos"]}
    assert kinds == {
        "a.png": "image", "b.JPG": "image", "c.svg": "image", "d.pdf": "pdf",
        "e.md": "markdown", "f.markdown": "markdown", "g.txt": "text", "h.py": "text",
        "i.json": "text", "Makefile": "text", "j.bin": "other", "k.ods": "other", "Fotos": "folder",
    }


def test_text_is_read_up_to_the_limit(tmp_path):
    long = tmp_path / "lang.txt"
    long.write_text("ä" * 100, encoding="utf-8")
    text, cut = fp.read_text(long, limit=50)
    assert cut is True
    assert len(text.encode("utf-8")) <= 50 and set(text) == {"ä"}
    short = tmp_path / "kurz.txt"
    short.write_text("Hallo\n", encoding="utf-8")
    assert fp.read_text(short, limit=50) == ("Hallo\n", False)


def test_latin1_text_still_shows(tmp_path):
    old = tmp_path / "alt.txt"
    old.write_bytes("Grüße".encode("latin-1"))
    text, _cut = fp.read_text(old)
    assert text.startswith("Gr") and text.endswith("e")


def test_describe_a_markdown_file(tmp_path):
    note = tmp_path / "Notiz.md"
    note.write_text("# Titel\n\nText", encoding="utf-8")
    info = fp.describe(note)
    assert info["kind"] == "markdown"
    assert info["text"] == "# Titel\n\nText"
    assert info["truncated"] is False
    assert info["name"] == "Notiz.md"
    assert info["path"] == str(note)
    assert info["size"] == note.stat().st_size
    assert info["baseUrl"] == tmp_path.as_uri() + "/"


def test_describe_an_image_gives_its_url(tmp_path):
    pic = tmp_path / "Bild.png"
    pic.write_bytes(b"\x89PNG\r\n\x1a\n")
    info = fp.describe(pic)
    assert info["kind"] == "image" and info["image"] == pic.as_uri()


def test_describe_a_folder_counts_its_entries(tmp_path):
    folder = tmp_path / "Fotos"
    folder.mkdir()
    for name in ("a", "b", ".versteckt"):
        (folder / name).write_text("x")
    info = fp.describe(folder)
    assert info["kind"] == "folder" and info["items"] == 2


def test_describe_a_pdf_renders_its_first_page_once(tmp_path):
    doc = tmp_path / "Brief.pdf"
    doc.write_bytes(b"%PDF-1.4")
    calls = []

    def render(source, target, px):
        calls.append((source, px))
        target.write_bytes(b"png")
        return True

    cache = tmp_path / "cache"
    first = fp.describe(doc, cache_dir=cache, render_pdf=render)
    again = fp.describe(doc, cache_dir=cache, render_pdf=render)
    assert first["kind"] == "pdf"
    assert first["image"].startswith(cache.as_uri()) and first["image"] == again["image"]
    assert calls == [(doc, fp.PDF_PX)]


def test_a_pdf_that_cannot_be_drawn_shows_as_other(tmp_path):
    doc = tmp_path / "Kaputt.pdf"
    doc.write_bytes(b"%PDF")
    info = fp.describe(doc, cache_dir=tmp_path / "c", render_pdf=lambda s, t, px: False)
    assert info["kind"] == "other"


def test_a_missing_entry(tmp_path):
    assert fp.describe(tmp_path / "weg.txt")["kind"] == "missing"
