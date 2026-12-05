"""The front matter of a note (examples/PostFix/metadata.py): opening and saving keeps the note's text as
it is ("docs/Prüfung 2026-11-18.md", PF6, PF7) - only the YAML block is written anew."""

from examples.PostFix.metadata import MetadataManager

M = MetadataManager()


def test_the_body_stays_as_it_is():
    for text in ("---\na: 1\n---\n    eingerückter Code\n",
                 "---\na: 1\n---\n\n# Titel\n\nText.\n",
                 "---\na: 1\n---\n# Titel ohne Leerzeile\n",
                 "---\na: 1\n---\nohne letzte Zeilenschaltung"):
        meta, body = M.split_frontmatter(text)
        assert meta == {"a": 1}
        assert M.build_frontmatter(meta, body) == text, repr(text)


def test_a_note_without_front_matter_stays():
    for text in ("# Titel\n\nText.\n", "    code\n", ""):
        meta, body = M.split_frontmatter(text)
        assert meta == {} and body == text
        assert M.build_frontmatter(meta, body) == text


def test_broken_front_matter_is_kept_as_text():
    for text in ("---\na: [kaputt\n---\nText\n", "---\n- eine\n- Liste\n---\nText\n", "---\nnur ein Wort\n---\nText\n"):
        meta, body = M.split_frontmatter(text)
        assert meta == {} and body == text, repr(text)
        assert M.build_frontmatter(meta, body) == text


def test_no_second_block_goes_before_front_matter_that_is_no_yaml():
    # Re-check 2026-11-20: "title: Notiz: Wichtig" is no YAML; the window values went into a
    # second block before it, and the old one became text of the note.
    text = "---\ntitle: Notiz: Wichtig\ntags: [a, b]\n---\n# Titel\n"
    assert M.unreadable_frontmatter(text)
    meta, body = M.split_frontmatter(text)
    assert M.build_frontmatter({"window_width_px": 700}, body) == text
    assert M.update_field(text, "window_width_px", 700) == text


def test_readable_or_missing_front_matter_is_not_unreadable():
    for text in ("---\na: 1\n---\nText\n", "# Titel\n", "", "---\nohne Ende\n", "---\n---\nText\n"):
        assert not M.unreadable_frontmatter(text), repr(text)
    assert M.build_frontmatter({"a": 1}, "# Titel\n") == "---\na: 1\n---\n# Titel\n"
