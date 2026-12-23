"""PostFix's "Make into" (examples/PostFix/window_render.py): the note is saved, the note about
rights comes first when there is one, the build runs in the background, the made file opens."""

from pathlib import Path

from examples.PostFix.window_render import WindowRenderMixin


class _Editor:
    def __init__(self, path):
        self.current_path = path


class _Toolbar:
    def __init__(self):
        self.making, self.formats = [], []

    def set_making(self, text, fmt=""):
        self.making.append(text)
        self.formats.append(fmt)


class _Window(WindowRenderMixin):
    def __init__(self, path, answer=True, note=None):
        self.editor = _Editor(path)
        self.bottom_toolbar = _Toolbar()
        self.saved = 0
        self.asked, self.started, self.opened, self.told = [], [], [], []
        self._answer, self._note = answer, note

    def tr(self, text):
        return text

    def _save_current_document(self):
        self.saved += 1
        return True

    # the seams: the dialog, the thread, opening, the rights
    def _render_ask(self, note):
        self.asked.append(note)
        return self._answer

    def _render_start(self, source, fmt):
        self.started.append((Path(source), fmt))

    def _render_open(self, path):
        self.opened.append(path)

    def _render_tell(self, text):
        self.told.append(text)

    def _render_note(self, source, fmt):
        return self._note


def test_make_saves_first_and_builds_in_the_background(tmp_path):
    note = tmp_path / "Umzug.md"
    note.write_text("x")
    w = _Window(note)
    w.make_into("pdf")
    assert w.saved == 1 and w.started == [(note, "pdf")] and not w.asked
    assert w.bottom_toolbar.making == ["Umzug.pdf is being made – one moment"]
    assert w.bottom_toolbar.formats == ["pdf"]  # its button turns


def test_the_note_about_rights_comes_first(tmp_path):
    note = tmp_path / "Umzug.md"
    note.write_text("x")
    w = _Window(note, answer=False, note="Umzug.pdf will contain …")
    w.make_into("pdf")
    assert w.asked == ["Umzug.pdf will contain …"] and not w.started


def test_once_made_it_opens_and_the_button_rests(tmp_path):
    w = _Window(tmp_path / "Umzug.md")
    w._render_done(True, str(tmp_path / "Umzug.pdf"), "")
    assert w.opened == [str(tmp_path / "Umzug.pdf")] and w.bottom_toolbar.making == [""]


def test_what_went_wrong_is_said(tmp_path):
    w = _Window(tmp_path / "Umzug.md")
    w._render_done(False, "", "The LaTeX here lacks xcolor.sty …")
    assert w.told == ["The LaTeX here lacks xcolor.sty …"] and not w.opened


def test_a_note_without_a_file_is_not_made(tmp_path):
    w = _Window(None)
    w.make_into("pdf")
    assert not w.started and w.told


def test_offers_follow_the_saved_note(tmp_path, monkeypatch):
    note = tmp_path / "Umzug.md"
    note.write_text("# U\n\n" + "".join(f"## {s}\n\nx\n\n" for s in "abcde"))
    w = _Window(note)
    monkeypatch.setattr("examples.PostFix.window_render.shutil.which", lambda name: "/usr/bin/pandoc")
    assert "slides" in w._render_offers()
    monkeypatch.setattr("examples.PostFix.window_render.shutil.which", lambda name: None)
    assert w._render_offers() == []


# --- printing on paper: Pandoc's PDF, the editor's way without it ------------------------------

class _PrintingWindow(_Window):
    def __init__(self, path, can=True):
        super().__init__(path)
        self.printed_qt, self.print_started, self._can = [], [], can

    def print_to_printer(self, printer_name):
        self.printed_qt.append(printer_name)

    def _render_can_print(self):
        return self._can

    def _render_start(self, source, fmt, printer=""):
        self.print_started.append((Path(source), fmt, printer))


def test_a_printer_gets_pandocs_pdf_in_the_background(tmp_path):
    note = tmp_path / "Umzug.md"
    note.write_text("x")
    w = _PrintingWindow(note)
    w.print_on("Brother_HL")
    assert w.saved == 1 and w.print_started == [(note, "pdf", "Brother_HL")] and not w.printed_qt
    assert w.bottom_toolbar.making == ["Umzug.md is being printed – one moment"]
    assert w.bottom_toolbar.formats == ["pdf"]  # the print button turns
    assert not w.asked  # paper is no file that others read: no note about rights


def test_without_pandoc_the_editor_prints(tmp_path):
    note = tmp_path / "Umzug.md"
    note.write_text("x")
    w = _PrintingWindow(note, can=False)
    w.print_on("Brother_HL")
    assert w.printed_qt == ["Brother_HL"] and not w.print_started


def test_the_editors_pdf_stays_the_editors(tmp_path):
    # "PDF" from the print button without Pandoc: as before
    w = _PrintingWindow(tmp_path / "Umzug.md")
    w.print_on("PDF")
    assert w.printed_qt == ["PDF"]


def test_once_printed_nothing_opens(tmp_path):
    w = _Window(tmp_path / "Umzug.md")
    w._render_done(True, "", "")
    assert w.opened == [] and w.bottom_toolbar.making == [""]


# --- a new mail: the note as its text, or its PDF attached (core/mail.py) -----------------------

def test_a_mail_is_prepared_in_the_background_without_a_note_about_rights(tmp_path):
    note = tmp_path / "Umzug.md"
    note.write_text("x")
    w = _Window(note, note="would ask")
    w.make_into("email_pdf")
    assert w.saved == 1 and w.started == [(note, "email_pdf")] and not w.asked
    assert w.bottom_toolbar.making == ["Umzug.md goes into a new mail – one moment"]
    assert w.bottom_toolbar.formats == ["email_pdf"]


def test_the_job_hands_the_note_to_the_mail_program(tmp_path, monkeypatch):
    from examples.PostFix.window_render import _RenderJob, _RenderSignals
    note = tmp_path / "Umzug.md"
    note.write_text("x")
    asked, done = [], []
    monkeypatch.setattr("core.mail.mail_note", lambda source, attach_pdf: asked.append((source, attach_pdf)))
    signals = _RenderSignals()
    signals.done.connect(lambda *args: done.append(args))
    _RenderJob(note, "email", signals).run()
    _RenderJob(note, "email_pdf", signals).run()
    assert asked == [(note, False), (note, True)]
    assert done == [(True, "", ""), (True, "", "")]  # nothing to open
