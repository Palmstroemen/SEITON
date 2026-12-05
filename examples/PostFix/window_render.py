"""Make into: the note as PDF, Word, slides ... for PostFixWindow (seiton render, core/render.py).

The bottom toolbar's "Make into" offers the formats that fit the note now (render.offers: they
grow with it). The note is saved first; when the result goes where more people read than the
note, the note about rights comes first (a note, one click goes on). Pandoc runs in the
background, the button turns meanwhile, and the made file opens. "Print -> PDF" stays as it is:
quick, without Pandoc.
"""

import shutil
import subprocess
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from core import render as core_render
from core.acl_enforcement import allowed_at


class _RenderSignals(QObject):
    done = Signal(bool, str, str)  # ok, the made file, what went wrong


class _RenderJob(QRunnable):
    def __init__(self, source: Path, fmt: str, signals: _RenderSignals):
        super().__init__()
        self._source, self._fmt, self._signals = source, fmt, signals

    def run(self):
        try:
            target = core_render.render(self._source, self._fmt)
        except core_render.RenderError as problem:
            self._signals.done.emit(False, "", str(problem))
            return
        except Exception as problem:  # noqa: BLE001 - said to the user, never lost in a thread
            self._signals.done.emit(False, "", str(problem))
            return
        self._signals.done.emit(True, str(target), "")


class WindowRenderMixin:
    # --- what is offered ------------------------------------------------------------------------

    def _render_offers(self) -> list:
        """The formats that fit the note now; [] without Pandoc or without a file."""
        path = getattr(self.editor, "current_path", None)
        if not path or shutil.which("pandoc") is None:
            return []
        get_text = getattr(self.editor, "get_markdown", None)
        try:
            text = get_text() if callable(get_text) else Path(path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return []
        return core_render.offers(text)

    def _init_render(self):
        """The toolbar's "Make into", when Pandoc is here."""
        if shutil.which("pandoc") is None:
            return
        self.bottom_toolbar.set_offers_provider(self._render_offers)
        self.bottom_toolbar.makeRequested.connect(self.make_into)

    # --- making ---------------------------------------------------------------------------------

    def make_into(self, fmt: str):
        path = getattr(self.editor, "current_path", None)
        if not path:
            self._render_tell(self.tr("Save the note first: it is made from its file."))
            return
        self._save_current_document()  # made from the file: what was typed goes in
        source = Path(path)
        if not allowed_at(source.parent, "write"):
            self._render_tell(self.tr("You may not write in this folder."))
            return
        note = self._render_note(source, fmt)
        if note and not self._render_ask(note):
            return
        name = core_render.target_for(source, fmt).name
        self.bottom_toolbar.set_making(self.tr("%1 is being made – one moment").replace("%1", name))
        self._render_start(source, fmt)

    def _render_done(self, ok: bool, made: str, message: str):
        self.bottom_toolbar.set_making("")
        if ok:
            self._render_open(made)
        else:
            self._render_tell(message)

    # --- the seams (replaced in tests) ------------------------------------------------------------

    def _render_note(self, source: Path, fmt: str):
        try:
            return core_render.rights_note_text(source, core_render.target_for(source, fmt))
        except Exception:  # noqa: BLE001 - no note is better than no build
            return None

    def _render_ask(self, note: str) -> bool:
        from PySide6.QtWidgets import QMessageBox

        box = QMessageBox(self)
        box.setWindowTitle(self.tr("Before it is made"))
        box.setText(note)
        anyway = box.addButton(self.tr("Make it anyway"), QMessageBox.AcceptRole)
        box.addButton(self.tr("Cancel"), QMessageBox.RejectRole)
        box.exec()
        return box.clickedButton() is anyway

    def _render_start(self, source: Path, fmt: str):
        if not hasattr(self, "_render_signals"):
            self._render_signals = _RenderSignals()
            self._render_signals.done.connect(self._render_done)
            self._render_pool = QThreadPool()
            self._render_pool.setMaxThreadCount(1)
        self._render_pool.start(_RenderJob(source, fmt, self._render_signals))

    def _render_open(self, path: str):
        subprocess.Popen(["xdg-open", path])

    def _render_tell(self, text: str):
        from PySide6.QtWidgets import QMessageBox

        QMessageBox.warning(self, self.tr("Not made"), text)
