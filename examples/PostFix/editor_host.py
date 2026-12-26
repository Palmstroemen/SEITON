"""The one editor of a PostFix: CodeMirror with a live preview like Obsidian's (examples/PostFix/codemirror)
in a QtWebEngine page, moved into the note being edited. A page costs about 300 MB; one page for
all notes of a PostFix keeps that once. Every note keeps its own text, cursor, selection and undo
history in it; the other notes show their light rendering meanwhile.

The note's window gives the editor its body (front matter stays with PostFix) and gets each
change back through `changed`; links come back through `linkClicked`.
"""

import atexit
import json
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QElapsedTimer, QEvent, QEventLoop, QObject, QRectF, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QConicalGradient, QPainter, QPen
from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineWidgets import QWebEngineView
import shiboken6

BUNDLE = Path(__file__).resolve().parent / "codemirror" / "dist" / "editor.bundle.js"

PAGE = """<!doctype html><html><head><meta charset="utf-8">
<style>
:root { --fg: #1f2330; --muted: #6b7083; --accent: #5b4fd6; --quote: #d5d8e2; --code-bg: rgba(0,0,0,0.05);
        --bg: #ffffff; --body: "Inter", "Segoe UI", system-ui, sans-serif; --mono: "JetBrains Mono", monospace; }
html, body { margin: 0; height: 100%; background: var(--bg); }
#editor { height: 100%; }
/* The scroll bar of PostFix's rendering (smart_editor.py), as wide: both lay out alike. */
::-webkit-scrollbar { width: 11px; }
::-webkit-scrollbar-track { background: rgba(0,0,0,0.047); border-radius: 5px; margin: 2px 0;
  border-right: 2px solid transparent; background-clip: padding-box; }
::-webkit-scrollbar-thumb { background: rgba(40,40,40,0.43); border-radius: 5px; min-height: 22px;
  border-right: 2px solid transparent; background-clip: padding-box; }
::-webkit-scrollbar-thumb:hover { background-color: rgba(40,40,40,0.57); }
</style>
<script src="qrc:///qtwebchannel/qwebchannel.js"></script>
<script>__BUNDLE__</script>
</head><body><div id="editor"></div>
<script>
new QWebChannel(qt.webChannelTransport, (channel) => {
  const bridge = channel.objects.bridge;
  window.host = PostFixEditor.createHost(document.getElementById("editor"), {
    onChange: (note, text) => bridge.changed(note, text),
    onLink: (note, href) => bridge.link(note, href),
    onScroll: (note, line, offset) => bridge.scrolled(note, line, offset),
  });
  // Two frames after a note came in, it is on screen: PostFix shows the editor only then.
  window.painted = (n) => requestAnimationFrame(() => requestAnimationFrame(() => bridge.painted(n)));
  bridge.ready();
});
</script></body></html>"""


class _Bridge(QObject):
    def __init__(self, host):
        super().__init__()
        self._host = host

    @Slot(str, str)
    def changed(self, note: str, text: str):
        self._host.changed.emit(note, text)

    @Slot(str, str)
    def link(self, note: str, href: str):
        self._host.linkClicked.emit(note, href)

    @Slot(str, int, float)
    def scrolled(self, note: str, line: int, offset: float):
        self._host._tops[note] = (line, offset)

    @Slot()
    def ready(self):
        self._host._on_ready()

    @Slot(int)
    def painted(self, n: int):
        self._host._on_painted(n)


class _Dim(QWidget):
    """A shade over the note while the editor loads, with a spinner in its middle as Scope
    shows something being made (Qt's Fusion look: an arc with a fading tail, once round a
    second). The spinner goes by the clock, not by frames: the first editor stalls the program
    for a moment, and after that it stands where it would have turned to."""

    SIZE = 48  # px, the spinner's width
    TURN_MS = 1000

    def __init__(self, parent, area):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(area)
        self._clock = QElapsedTimer()
        self._clock.start()
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self.update)
        self._timer.start()
        self.show()
        self.raise_()

    def angle(self) -> float:
        """Where the spinner stands, in degrees."""
        return (self._clock.elapsed() % self.TURN_MS) * 360.0 / self.TURN_MS

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(30, 30, 40, 70))
        painter.setRenderHint(QPainter.Antialiasing)
        # A light disc under it, as Scope's spinner sits on its pill: readable over any text.
        disc = QRectF(0, 0, self.SIZE + 20, self.SIZE + 20)
        disc.moveCenter(QRectF(self.rect()).center())
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 255, 255, 225))
        painter.drawEllipse(disc)
        width = max(3.0, self.SIZE / 8)
        ring = QRectF(0, 0, self.SIZE - width, self.SIZE - width)
        ring.moveCenter(disc.center())
        head = -self.angle()  # turning clockwise; the tail lies behind, counter-clockwise
        tail = QConicalGradient(ring.center(), head)
        color = QColor(40, 40, 50)
        tail.setColorAt(0.0, color)
        color.setAlpha(0)
        tail.setColorAt(0.8, color)
        pen = QPen(tail, width)
        pen.setCapStyle(Qt.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawArc(ring, int(head * 16), int(290 * 16))
        painter.end()


_dim: Optional[_Dim] = None


def dim(widget, area):
    """Shade area of widget until undim(), on screen at once (the first editor stalls the
    program for a moment after this)."""
    global _dim
    if _dim is not None and _dim.parent() is widget:
        return
    undim()
    _dim = _Dim(widget, area)
    _dim.repaint()
    QApplication.processEvents(QEventLoop.ExcludeUserInputEvents)


def undim():
    global _dim
    if _dim is not None:
        _dim.hide()
        _dim.deleteLater()
        _dim = None


class EditorHost(QObject):
    """One editor page for all notes; attach() moves it into the note being edited."""

    changed = Signal(str, str)      # note, its body as typed
    linkClicked = Signal(str, str)  # note, the link's target as written

    def __init__(self, parent=None):
        super().__init__(parent)
        self.ready = False
        self._pending = []
        self._owner = None
        self._watched = set()
        self._tops: dict = {}  # note -> (first line in view, its offset), as the page reports
        self._on_leave: Optional[Callable[[], None]] = None
        self._shows = 0        # attach() count: which note the page reports painted
        self._waiting = False  # the busy cursor is up until the editor is on screen
        self.view = QWebEngineView()
        self.view.hide()
        self._bridge = _Bridge(self)
        self._channel = QWebChannel(self)
        self._channel.registerObject("bridge", self._bridge)
        self.view.page().setWebChannel(self._channel)
        bundle = BUNDLE.read_text(encoding="utf-8").replace("</script", "<\\/script")
        self.view.setHtml(PAGE.replace("__BUNDLE__", bundle), QUrl.fromLocalFile(str(BUNDLE.parent) + "/"))
        # The fonts the light rendering uses too (light_view.fonts), so both look the same.
        try:
            from . import light_view
        except ImportError:  # run as a script from PostFix/ (cli.py, the desktop entries)
            import light_view
        body, mono = light_view.fonts()
        self._run(f"document.documentElement.style.setProperty('--body', {json.dumps(json.dumps(body))});"
                  f"document.documentElement.style.setProperty('--mono', {json.dumps(json.dumps(mono))})")

    # --- talking to the page ------------------------------------------------------------------

    def _on_ready(self):
        self.ready = True
        for code in self._pending:
            self.view.page().runJavaScript(code)
        self._pending = []

    def _run(self, code: str):
        if self.ready:
            self.view.page().runJavaScript(code)
        else:
            self._pending.append(code)

    # --- notes ----------------------------------------------------------------------------------

    def attach(self, widget, note: str, body: str, base_dir, on_leave: Optional[Callable[[], None]] = None,
               background: Optional[str] = None, place: Optional[dict] = None):
        """Show note's body in the editor, laid over widget (the note's rendering). place: where
        the rendering was - {line, offset} of its first line in view, {x, y} of a click (in
        widget's coordinates) for the cursor, text typed meanwhile."""
        if self._owner is not None and self._owner is not widget:
            self._let_go(self._owner)
            if self._on_leave is not None:
                self._on_leave()  # the note it leaves shows its rendering again
        if self._owner is not widget:
            # A note (or its window) deleted with the editor still in it would take the editor
            # along: it leaves when the deletion is due (a QWidget deletes its children before it
            # says destroyed - too late).
            self._watched = {widget, widget.window()}
            for watched in self._watched:
                watched.installEventFilter(self)
        self._owner = widget
        self._on_leave = on_leave
        self.view.setParent(widget)
        self.view.setGeometry(self._area(widget))
        # Shown, but below the note's rendering until the page has painted the note: a page
        # still loading (the first click, a slow machine) would show white for a second or two.
        self.view.show()
        self.view.lower()
        self._shows += 1
        shows = self._shows
        if not self._waiting:
            self._waiting = True
            QApplication.setOverrideCursor(Qt.BusyCursor)
        if not self.ready:  # the page still loads: a while on a slow machine, shown as a shade
            dim(widget, self._area(widget))
        base = QUrl.fromLocalFile(str(Path(base_dir).resolve()) + "/").toString()
        if background:
            self._run(f"document.documentElement.style.setProperty('--bg', {json.dumps(background)})")
        self._run(f"window.host.show({json.dumps(note)}, {json.dumps(body)}, {json.dumps(base)}, "
                  f"{json.dumps(place)}); window.host.focus(); window.painted({shows})")
        self.view.setFocus()
        QTimer.singleShot(10000, lambda: self._on_painted(shows))  # a page that never says so

    def _on_painted(self, shows: int):
        """The note of attach() number shows is on screen: the editor comes up over the rendering."""
        if shows != self._shows or shows == getattr(self, "_painted", 0):
            return  # a later attach() waits for its own note; the fallback after the page said so
        self._painted = shows
        if self._owner is not None and self.view is not None:
            self.view.raise_()
            self.view.setFocus()
        self._end_wait()

    def _end_wait(self):
        undim()
        if self._waiting:
            self._waiting = False
            QApplication.restoreOverrideCursor()

    def owner(self):
        return self._owner

    @staticmethod
    def _area(widget):
        # The part of the note the editor covers: its rendering when the note says so.
        area = getattr(widget, "editor_area", None)
        return area() if callable(area) else widget.rect()

    def top_of(self, note: str):
        """(first line in view, its offset) of note in the editor, as last reported, or None."""
        return self._tops.get(note)

    def set_doc(self, note: str, body: str):
        """A change from outside (the file, a merge): into the note's state, not reported back."""
        self._run(f"window.host.setDoc({json.dumps(note)}, {json.dumps(body)})")

    def rename(self, old: str, new: str):
        """The same note under a new name (renamed): its text, cursor and undo history go along -
        shown anew it would be a note new to the editor, the cursor at its end."""
        if old in self._tops:
            self._tops[new] = self._tops.pop(old)
        self._run(f"window.host.rename({json.dumps(old)}, {json.dumps(new)})")

    def drop(self, note: str):
        self._tops.pop(note, None)
        self._run(f"window.host.drop({json.dumps(note)})")

    def release(self, widget):
        """widget goes away (its window closes): the editor leaves it first, so it lives on."""
        if self._owner is not widget:
            return
        self._let_go(widget)
        self._end_wait()
        self.view.hide()
        self.view.setParent(None)
        self._owner = None
        self._on_leave = None

    def _let_go(self, widget):
        for watched in self._watched:
            watched.removeEventFilter(self)
        self._watched = set()

    def eventFilter(self, watched, event):
        if watched is self._owner and event.type() in (QEvent.Resize, QEvent.LayoutRequest):
            self.view.setGeometry(self._area(watched))
        elif event.type() == QEvent.DeferredDelete and watched in self._watched:
            self.release(self._owner)
        return False

    def shutdown(self):
        """Delete the page now: one still alive when Qt ends crashes the program on exit."""
        if self.view is None:
            return
        if self._owner is not None:
            self.release(self._owner)
        shiboken6.delete(self.view)
        self.view = None


_shared: Optional[EditorHost] = None


def shared() -> EditorHost:
    """The editor of this PostFix, made when the first note wants it."""
    global _shared
    if _shared is None:
        _shared = EditorHost()
        if not _retired:
            atexit.register(_shutdown_shared)
    return _shared


_retired: list = []


def _shutdown_shared():
    global _shared
    for host in [_shared] + _retired:
        if host is not None:
            host.shutdown()
    _shared = None
    _retired.clear()


def forget_shared():
    """Tests: start over as a PostFix that has not edited yet. The page is put aside, deleted
    on exit: pages deleted one after another while Qt runs crash QtWebEngine (measured)."""
    global _shared
    if _shared is not None:
        if _shared.owner() is not None:
            _shared.release(_shared.owner())
        _retired.append(_shared)
        _shared = None
        if len(_retired) == 1:
            atexit.register(_shutdown_shared)
