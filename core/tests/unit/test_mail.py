"""A note as a new mail (core/mail.py; "Edit further as -> E-Mail", 2026-12-23): its text, or its
PDF attached. Nothing is sent, nothing is laid beside the note, no real mail program is started."""

import os
import subprocess
from pathlib import Path
from urllib.parse import unquote

import pytest

from core import mail
from core.render import RenderError
from core.tests.unit.test_render import FakePandoc, which_of


class Starts:
    """Takes the place of Popen: remembers what would have been started."""

    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def __call__(self, cmd, **kwargs):
        if self.fail:
            raise FileNotFoundError(2, "No such file", cmd[0])
        self.calls.append((cmd, kwargs))


def note(tmp_path, text="# Umzug\n\nKisten packen.\n", name="Umzug.md"):
    source = tmp_path / "Projekt" / name
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text(text, encoding="utf-8")
    return source


def test_the_subject_is_the_title_then_the_heading_then_the_name():
    assert mail.subject_of("---\ntitle: \"Der Umzug\"\n---\n# Anders\n", "u") == "Der Umzug"
    assert mail.subject_of("Vorweg.\n\n## Kisten packen ##\n", "u") == "Kisten packen"
    assert mail.subject_of("Nur Text.\n", "Umzug") == "Umzug"


def test_the_plain_text_leaves_out_the_front_matter():
    assert mail.plain_body("---\ntitle: x\n---\n\n# A\n\nB\n") == "# A\n\nB\n"


def test_mail_and_attachment_need_thunderbird_or_a_mailto_handler():
    assert mail.can_mail(which=which_of("thunderbird"))
    assert mail.can_mail(which=which_of("xdg-open"))
    assert not mail.can_mail(which=which_of())
    assert mail.can_attach(which=which_of("thunderbird"))
    assert not mail.can_attach(which=which_of("xdg-open"))


def test_the_files_wait_in_seitons_cache():
    from core.brand import CONFIG_DIR
    assert mail.mail_home({"XDG_CACHE_HOME": "/c"}) == Path("/c") / CONFIG_DIR / "mail"
    assert mail.mail_home({"HOME": "/h"}) == Path("/h/.cache") / CONFIG_DIR / "mail"


def test_thunderbird_gets_the_page_as_formatted_text(tmp_path):
    source = note(tmp_path)
    starts, pandoc = Starts(), FakePandoc()
    mail.mail_note(source, which=which_of("pandoc", "thunderbird"), run=pandoc, start=starts,
                   home=tmp_path / "cache")
    cmd, kwargs = starts.calls[0]
    assert cmd[:2] == ["/usr/bin/thunderbird", "-compose"]
    assert "subject='Umzug'" in cmd[2] and "format=html" in cmd[2]
    page = Path(cmd[2].split("message='")[1].split("'")[0])
    assert page.parent.parent == tmp_path / "cache" and page.read_text() == "built"
    assert "--to=html5" in pandoc.calls[0][0]
    assert kwargs["start_new_session"]
    assert sorted(p.name for p in source.parent.iterdir()) == ["Umzug.md"]  # nothing beside it


def test_thunderbird_gets_the_pdf_attached(tmp_path):
    source = note(tmp_path)
    starts = Starts()
    mail.mail_note(source, attach_pdf=True, which=which_of("pandoc", "typst", "thunderbird"),
                   run=FakePandoc(), start=starts, home=tmp_path / "cache")
    arg = starts.calls[0][0][2]
    assert "message=" not in arg
    attached = Path(unquote(arg.split("attachment='file://")[1].split("'")[0]))
    assert attached.name == "Umzug.pdf" and attached.is_relative_to(tmp_path / "cache")


def test_a_quote_in_the_subject_does_not_end_the_value(tmp_path):
    cmd = mail.compose_command("tb", "Peter's Umzug, Teil 2", message=tmp_path / "a.html")
    assert "subject='Peter’s Umzug, Teil 2'" in cmd[2]


def test_without_thunderbird_the_text_goes_to_mailto(tmp_path):
    source = note(tmp_path, "---\ntitle: Umzug\n---\nKisten & Kartons?\n")
    starts = Starts()
    mail.mail_note(source, which=which_of("xdg-open"), start=starts, home=tmp_path / "cache")
    opener, url = starts.calls[0][0]
    assert opener == "/usr/bin/xdg-open"
    assert url.startswith("mailto:?subject=Umzug&body=")
    assert unquote(url.split("body=")[1]) == "Kisten & Kartons?\n"
    assert not (tmp_path / "cache").exists()


def test_without_thunderbird_no_attachment(tmp_path):
    with pytest.raises(RenderError, match="Thunderbird"):
        mail.mail_note(note(tmp_path), attach_pdf=True, which=which_of("xdg-open"), start=Starts())


def test_without_any_mail_program_it_says_so(tmp_path):
    with pytest.raises(RenderError, match="mail program"):
        mail.mail_note(note(tmp_path), which=which_of(), start=Starts())


def test_a_mail_program_that_does_not_start_is_said(tmp_path):
    with pytest.raises(RenderError, match="did not start"):
        mail.mail_note(note(tmp_path), which=which_of("xdg-open"), start=Starts(fail=True))


def test_what_pandoc_said_comes_through(tmp_path):
    with pytest.raises(RenderError, match="kaputt"):
        mail.mail_note(note(tmp_path), which=which_of("pandoc", "thunderbird"),
                       run=FakePandoc(fail="kaputt"), start=Starts(), home=tmp_path / "cache")


def test_old_mails_leave_the_cache_new_ones_stay(tmp_path):
    home = tmp_path / "cache"
    old, fresh = home / "mail-old", home / "mail-fresh"
    old.mkdir(parents=True)
    fresh.mkdir()
    os.utime(old, (1000, 1000))
    os.utime(fresh, (1000 + mail.KEEP_SECONDS, 1000 + mail.KEEP_SECONDS))
    mail.mail_note(note(tmp_path), which=which_of("pandoc", "thunderbird"), run=FakePandoc(),
                   start=Starts(), home=home, now=lambda: 1000 + mail.KEEP_SECONDS + 10)
    assert not old.exists() and fresh.exists()
