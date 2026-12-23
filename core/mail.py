# mail.py - a note as a new mail: as its text, or as a PDF attached
#
# "Edit further as -> E-Mail" (core/render.py MAILS, decided 2026-12-23): the mail program opens a
# new mail, nothing is sent. With Thunderbird the note comes as formatted text (Pandoc's web page
# of it) or as its PDF attached. Without it, the system's mailto handler (a mail program, or
# webmail in the browser) gets the note as plain text; mailto carries no attachment.
#
# Thunderbird reads the files after its command has returned (a running one is only handed the
# mail), so they lie in SEITON's cache, not in a folder that goes at once; a day later they go.

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Callable, Mapping, Optional, Union
from urllib.parse import quote

from core import render
from core.brand import CONFIG_DIR
from core.render import RenderError

MAIL_PROGRAMS = ("thunderbird",)  # take a new mail with formatted text and attachments
KEEP_SECONDS = 24 * 3600  # how long a mail's files stay in the cache

PathLike = Union[str, Path]
Which = Callable[[str], Optional[str]]


def mail_program(which: Which = shutil.which) -> Optional[str]:
    """The mail program here that takes formatted text and attachments, or None."""
    return next((path for path in map(which, MAIL_PROGRAMS) if path), None)


def can_mail(which: Which = shutil.which) -> bool:
    """Whether a new mail can be opened here at all: by the mail program or the mailto handler."""
    return mail_program(which=which) is not None or which("xdg-open") is not None


def can_attach(which: Which = shutil.which) -> bool:
    """Whether a mail here can carry the note's PDF."""
    return mail_program(which=which) is not None


def mail_home(env: Mapping[str, str] = os.environ) -> Path:
    """Where the files of new mails wait for the mail program."""
    cache = env.get("XDG_CACHE_HOME") or str(Path(env.get("HOME") or Path.home()) / ".cache")
    return Path(cache) / CONFIG_DIR / "mail"


def subject_of(text: str, stem: str) -> str:
    """The mail's subject: the title of the front matter, else the first heading, else the name."""
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        for line in lines[1:]:
            if line.strip() in ("---", "..."):
                break
            match = re.match(r"title:\s*(.+)", line)
            if match:
                return match.group(1).strip().strip("\"'") or stem
    for line in render._body_lines(text):
        match = re.match(r"#{1,6}\s+(.+?)\s*#*\s*$", line)
        if match:
            return match.group(1)
    return stem


def plain_body(text: str) -> str:
    """The note as the plain text of a mail: without its front matter."""
    return "\n".join(render._body_lines(text)).strip() + "\n"


def compose_command(program: str, subject: str, *, message: Optional[PathLike] = None,
                    attachment: Optional[PathLike] = None) -> list:
    """What Thunderbird is asked to open: a new mail with `subject`, the web page `message` as
    its formatted text, `attachment` attached. Its values are quoted in ' (they may hold commas),
    so a ' in the subject becomes a ’."""
    parts = [f"subject='{subject.replace(chr(39), '’')}'"]
    if message is not None:
        parts += ["format=html", f"message='{Path(message)}'"]
    if attachment is not None:
        parts.append(f"attachment='{Path(attachment).absolute().as_uri()}'")
    return [program, "-compose", ",".join(parts)]


def mailto_url(subject: str, body: str) -> str:
    """A mailto address that opens a new mail with `subject` and the plain text `body`."""
    return f"mailto:?subject={quote(subject, safe='')}&body={quote(body, safe='')}"


def _clear_old(home: Path, now: float) -> None:
    if not home.is_dir():
        return
    for folder in home.iterdir():
        try:
            if folder.is_dir() and now - folder.stat().st_mtime > KEEP_SECONDS:
                shutil.rmtree(folder, ignore_errors=True)
        except OSError:
            pass


def mail_note(source: PathLike, *, attach_pdf: bool = False, style: bool = True,
              which: Which = shutil.which, run=subprocess.run, start=subprocess.Popen,
              home: Optional[Path] = None, now: Callable[[], float] = time.time) -> None:
    """Open a new mail of `source` in the mail program: its text (formatted with Thunderbird,
    plain through mailto), or with `attach_pdf` its PDF attached and the text left to the user.
    Nothing is sent and nothing is laid beside the note."""
    source = Path(source).absolute()
    try:
        text = source.read_text(encoding="utf-8", errors="replace")
    except OSError as problem:
        raise RenderError(f"{source.name} cannot be read: {problem}") from problem
    subject = subject_of(text, source.stem)
    program = mail_program(which=which)

    if program is None:
        if attach_pdf:
            raise RenderError("A mail with the PDF attached needs Thunderbird; the mail program "
                              "behind mailto (webmail too) takes no attachment.")
        opener = which("xdg-open")
        if opener is None:
            raise RenderError("There is no mail program here (Thunderbird) and nothing that opens "
                              "a mailto address.")
        command = [opener, mailto_url(subject, plain_body(text))]
    else:
        home = home or mail_home()
        home.mkdir(parents=True, exist_ok=True)
        _clear_old(home, now())
        work = Path(tempfile.mkdtemp(prefix="mail-", dir=home))
        if attach_pdf:
            pdf = render.render(source, "pdf", work / (source.stem + ".pdf"), style=style,
                                which=which, run=run)
            command = compose_command(program, subject, attachment=pdf)
        else:
            page = render.render(source, "html", work / (source.stem + ".html"), style=style,
                                 which=which, run=run)
            command = compose_command(program, subject, message=page)
    try:
        start(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
              stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as problem:
        raise RenderError(f"The mail program did not start: {problem}") from problem
