# render.py - one Markdown source, many formats
#
# docs/Designdokument.md, "One Markdown source, many formats": a Markdown file becomes a PDF, a
# Word or PowerPoint file, a LibreOffice text or presentation, a web page or slides. Pandoc does the work, called as a program of its
# own (its GPL does not reach SEITON this way). The built file remembers its source in an extended
# attribute, so it can be shown as derived and is not overwritten when it was not built from here.
#
# The CLI (cli/seiton_render.py) is the first client; Scope and PostFix follow.

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from dataclasses import dataclass
from typing import Callable, List, Mapping, Optional, Tuple, Union

from core.brand import CONFIG_DIR, META_DIR, XATTR_PREFIX

SOURCE_ATTR = XATTR_PREFIX + "source"
# The project's look: <project>/.seiton/Style/, the nearest above the source wins as a whole
# (a subproject with a look of its own does not mix it with its parent's), as the templates do.
# What it may hold; whatever is missing, Pandoc's own look stands in:
#   reference.docx, reference.pptx   Word and PowerPoint take their styles from these,
#   reference.odt                    LibreOffice's text from this; its presentations are
#                                    PowerPoint turned, so they take reference.pptx
#   style.css                        web pages and slides, carried inside the page
#   pdf.typ / pdf.tex                laid into the head of a PDF set by typst / by LaTeX
#   pandoc.yaml                      Pandoc's own settings (a defaults file), for everything else
STYLE_REL = Path(META_DIR) / "Style"
MIN_PANDOC = (3, 0)  # --embed-resources, the typst engine; distributions ship older ones

# Each format: the ending of the built file, and what Pandoc is told beyond the ending.
FORMATS = {
    "pdf": (".pdf", []),
    "docx": (".docx", []),
    "pptx": (".pptx", []),
    "odt": (".odt", []),
    # Pandoc writes no ODP: it writes PowerPoint, which LibreOffice turns (office_command).
    "odp": (".odp", []),
    "html": (".html", ["--to=html5", "--embed-resources"]),
    # Carried inside too: reveal.js (the slides' program) from a copy here, else fetched by Pandoc
    # while building - never at the projector, where there may be no network.
    "slides": (".slides.html", ["--to=revealjs", "--embed-resources"]),
    # An e-book (EPUB 3), for reading on a reader or sending to a publisher (epubli and the like)
    "epub": (".epub", ["--to=epub3"]),
}
# Offers that make no file beside the note: a new mail in the mail program (core/mail.py), with
# the note as its text, or with the note's PDF attached.
MAILS = ("email", "email_pdf")
# The programs that set a PDF, the best first: typst is small and fast; pdflatex is fast too and
# everywhere, but knows only the characters of Western text; lualatex and xelatex know every
# Unicode character, but take long (lualatex some 17 s for a page with TeX Live 2021). So a PDF
# goes to pdflatex, and only when it meets a character it does not know, to one of those.
PDF_ENGINES = ("typst", "pdflatex", "lualatex", "xelatex")
UNICODE_ENGINES = ("lualatex", "xelatex")

# Where Letter is the paper (the territory of the locale); A4 everywhere else. Pandoc's own is
# Letter, which elsewhere shows only when printing.
LETTER_TERRITORIES = {"US", "CA", "MX", "PH"}

# When a format is offered (docs/Designdokument.md, "The offers grow with the document"), fixed
# here for all projects: per format, the sections (Pandoc makes a slide of each) and the lines of
# text (not empty, not the front matter) a note needs at least. Printed and edited further
# always: a letter of ten lines wants out as a PDF, or into Word to be finished; a presentation
# needs sections.
OFFER_RULES = {
    "pdf": {"sections": 0, "lines": 0},
    # Word and LibreOffice always (2026-12-10): a letter of ten lines is finished there too
    "docx": {"sections": 0, "lines": 0},
    "odt": {"sections": 0, "lines": 0},
    "html": {"sections": 0, "lines": 0},
    "slides": {"sections": 5, "lines": 0},
    "pptx": {"sections": 5, "lines": 0},
    "odp": {"sections": 5, "lines": 0},
    # A book from some 20 pages (2026-12-23): about 400 words to an A4 page
    "epub": {"words": 8000},
    "email": {},
    "email_pdf": {},
}
# What a format needs beyond Pandoc to be offered at all: ODP is turned by LibreOffice.
# A mail needs a mail program (or a mailto handler); a PDF attached, Thunderbird, which takes it,
# and a program that sets the PDF.
OFFER_NEEDS = {"odp": "office", "email": "mail", "email_pdf": "mail_attach"}
# How the offers are shown (decided 2026-12-10; PostFix a button each, Scope a submenu each):
# printed (on paper or as PDF), edited further as text elsewhere (worked on: written on,
# formatted), turned into something else, the text taken much as it is (2026-12-23: the web
# page and the mails there, so a short note has something to turn into too).
OFFER_GROUPS = {"print": ("pdf",), "text": ("docx", "odt", "epub"),
                "transform": ("html", "email", "email_pdf", "slides", "pptx", "odp")}
OFFICE_PROGRAMS = ("soffice", "libreoffice")
# How Pandoc reads the notes: its Markdown, with a list right below its line as Obsidian and
# PostFix write it ("It explains:\n- one"); Pandoc's own wants an empty line before it.
READ_AS = "markdown+lists_without_preceding_blankline"
TOC_FROM = 5  # sections from which a table of contents is worth it

PathLike = Union[str, Path]
Which = Callable[[str], Optional[str]]


class RenderError(Exception):
    """Something the user can act on: the message says what and, where it can, how."""


class NotBuiltHere(RenderError):
    """A file of the target's name exists that was not built from this source; each client says
    in its own way how to overwrite it anyway (the CLI: --force)."""


def find_pandoc(which: Which = shutil.which, run=subprocess.run) -> Tuple[str, Tuple[int, ...]]:
    """Pandoc's path and version, or a RenderError that says how to get a new enough one."""
    path = which("pandoc")
    if path is None:
        raise RenderError("Pandoc is not installed. The current version is at "
                          "https://pandoc.org/installing.html (distributions ship old ones).")
    done = run([path, "--version"], capture_output=True, text=True)
    match = re.match(r"pandoc(?:\.exe)? ([\d.]+)", done.stdout or "")
    if not match:
        raise RenderError(f"{path} gives no version; is it Pandoc?")
    text = match.group(1)
    version = tuple(int(part) for part in text.split(".") if part)
    if version < MIN_PANDOC:
        need = ".".join(map(str, MIN_PANDOC))
        raise RenderError(f"Pandoc {text} is too old, {need} or newer is needed. "
                          "The current version is at https://pandoc.org/installing.html.")
    return path, version


def pdf_engine(which: Which = shutil.which) -> Optional[str]:
    """The best program here that sets a PDF, or None."""
    return next((name for name in PDF_ENGINES if which(name)), None)


def reveal_home(env: Mapping[str, str] = os.environ) -> Path:
    """Where the installer keeps reveal.js, one folder per version (installer --render)."""
    data = env.get("XDG_DATA_HOME") or str(Path(env.get("HOME") or Path.home()) / ".local" / "share")
    return Path(data) / CONFIG_DIR / "reveal.js"


def reveal_major(template: str) -> int:
    """Which reveal.js Pandoc's slide template is written for: 6 keeps its plugins in dist/plugin
    (Pandoc 3.14 and newer), 5 in plugin/ (older ones, Ubuntu 24.04's 3.1)."""
    return 6 if "/dist/plugin/" in template else 5


def local_reveal(major: int, home: Optional[Path] = None) -> Optional[Path]:
    """The newest copy of reveal.js `major` here, or None."""
    home = reveal_home() if home is None else Path(home)
    try:
        found = [d for d in home.iterdir() if (d / "dist" / "reveal.js").is_file()]
    except OSError:
        return None

    def version(folder: Path) -> Tuple[int, ...]:
        try:
            return tuple(int(part) for part in folder.name.split("."))
        except ValueError:
            return ()

    fitting = [d for d in found if version(d)[:1] == (major,)]
    return max(fitting, key=version) if fitting else None


def office_program(which: Which = shutil.which) -> Optional[str]:
    """LibreOffice's program here, or None."""
    return next((path for path in map(which, OFFICE_PROGRAMS) if path), None)


def office_command(office: str, middle: PathLike, fmt: str, work: PathLike) -> list:
    """What LibreOffice is asked to turn `middle` into `fmt`, without a window, into `work`. With a
    profile of its own in `work`: an open LibreOffice would otherwise take the job over (or
    block it), and the user's settings stay untouched."""
    profile = (Path(work) / "profile").absolute().as_uri()
    return [office, f"-env:UserInstallation={profile}", "--headless", "--convert-to", fmt,
            "--outdir", str(work), str(middle)]


def unicode_engine(which: Which = shutil.which) -> Optional[str]:
    """A LaTeX here that knows every Unicode character, or None."""
    return next((name for name in UNICODE_ENGINES if which(name)), None)


def target_for(source: PathLike, fmt: str, out: Optional[PathLike] = None) -> Path:
    """Where the built file goes: beside the source by default; into a folder that exists, with
    the source's name; or to the file named."""
    if fmt not in FORMATS:
        raise RenderError(f"Unknown format '{fmt}'. Known: {', '.join(FORMATS)}.")
    source = Path(source)
    name = source.stem + FORMATS[fmt][0]
    if out is None:
        return source.with_name(name)
    out = Path(out)
    return out / name if out.is_dir() else out


def find_style_dir(start: PathLike) -> Optional[Path]:
    """The look that serves `start` (a file or folder in a project), or None."""
    current = Path(start).expanduser().resolve()
    for folder in (current, *current.parents):
        candidate = folder / STYLE_REL
        if candidate.is_dir():
            return candidate
    return None


def style_args(style: Optional[Path], fmt: str, engine: Optional[str], work: PathLike) -> list:
    """What Pandoc is told of the project's look for `fmt`. A stylesheet is wrapped into a
    header in `work`, a folder that lives as long as the build."""
    if style is None:
        return []
    args = []
    if (style / "pandoc.yaml").is_file():
        args.append(f"--defaults={style / 'pandoc.yaml'}")
    reference = "pptx" if fmt == "odp" else fmt
    if reference in ("docx", "pptx", "odt") and (style / f"reference.{reference}").is_file():
        args.append(f"--reference-doc={style / f'reference.{reference}'}")
    if fmt in ("html", "slides") and (style / "style.css").is_file():
        header = Path(work) / "style.html"
        css = (style / "style.css").read_text(encoding="utf-8")
        header.write_text(f"<style>\n{css}\n</style>\n", encoding="utf-8")
        args.append(f"--include-in-header={header}")
    if fmt == "epub" and (style / "style.css").is_file():
        args.append(f"--css={style / 'style.css'}")  # carried inside the book
    if fmt == "pdf" and engine:
        head = style / ("pdf.typ" if engine == "typst" else "pdf.tex")
        if head.is_file():
            args.append(f"--include-in-header={head}")
    return args


def paper_size(env: Mapping[str, str] = os.environ) -> Optional[str]:
    """The paper for a PDF: "a4", or None where Letter is used (Pandoc's own). Asked as the system
    asks it: LC_ALL, else the paper's own setting LC_PAPER, else LANG; none set: A4."""
    value = env.get("LC_ALL") or env.get("LC_PAPER") or env.get("LANG") or ""
    territory = re.match(r"[a-z]+_([A-Z]+)", value)
    return None if territory and territory.group(1) in LETTER_TERRITORIES else "a4"


def names_its_paper(text: str) -> bool:
    """Whether the text's front matter says its paper (papersize: ...)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return False
    for line in lines[1:]:
        if line.strip() in ("---", "..."):
            return False
        if re.match(r"\s*papersize\s*:", line):
            return True
    return False


def _body_lines(text: str) -> List[str]:
    """The text's lines without its front matter."""
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        end = next((i for i, line in enumerate(lines[1:], 1) if line.strip() in ("---", "...")), 0)
        lines = lines[end + 1:]
    return lines


def text_lines(text: str) -> int:
    """How many lines of text a note has: not the empty ones, not the front matter."""
    return sum(1 for line in _body_lines(text) if line.strip())


def words(text: str) -> int:
    """How many words a note has, without its front matter."""
    return sum(len(line.split()) for line in _body_lines(text))


def sections(text: str) -> int:
    """How many sections a Markdown text has: its headings of the first level when there are
    several, else those of the second (below a title). Headings in code and in the front
    matter do not count."""
    lines = _body_lines(text)
    counts = {1: 0, 2: 0}
    fence = None
    for line in lines:
        stripped = line.lstrip()
        if fence:
            if stripped.startswith(fence):
                fence = None
            continue
        if stripped.startswith(("```", "~~~")):
            fence = stripped[:3]
            continue
        match = re.match(r"(#{1,2})\s+\S", line)
        if match:
            counts[len(match.group(1))] += 1
    return max(counts[1], counts[2]) if counts[1] >= 2 else counts[2]


def offers(text: str, which: Which = shutil.which) -> List[str]:
    """The formats that make sense for this text now (OFFER_RULES); they grow with it. A format
    whose program is missing here (OFFER_NEEDS) is not offered."""
    from core import mail

    have = {"sections": sections(text), "lines": text_lines(text), "words": words(text)}
    present = {"office": lambda: office_program(which=which) is not None,
               "mail": lambda: mail.can_mail(which=which),
               "mail_attach": lambda: mail.can_attach(which=which) and pdf_engine(which=which) is not None}
    return [fmt for fmt, need in OFFER_RULES.items()
            if all(have[measure] >= least for measure, least in need.items())
            and (fmt not in OFFER_NEEDS or present[OFFER_NEEDS[fmt]]())]


def group_offers(formats) -> dict:
    """The offers by OFFER_GROUPS, in their order; a group without offers is left out."""
    grouped = {name: [fmt for fmt in formats if fmt in members] for name, members in OFFER_GROUPS.items()}
    return {name: found for name, found in grouped.items() if found}


def toc_fits(text: str) -> bool:
    """Whether a table of contents is worth offering."""
    return sections(text) >= TOC_FROM


def offers_for(source: PathLike, which: Which = shutil.which) -> List[str]:
    return offers(Path(source).read_text(encoding="utf-8", errors="replace"), which=which)


def pandoc_command(source: PathLike, target: PathLike, fmt: str, *, pandoc: str = "pandoc",
                   pdf_engine: Optional[str] = None, toc: bool = False,
                   papersize: Optional[str] = None, reveal: Optional[Path] = None) -> list:
    """What Pandoc is asked to do. Pictures and other files are looked for beside the source."""
    source = Path(source)
    cmd = [pandoc, str(source), "-o", str(target), "--standalone", f"--from={READ_AS}",
           f"--resource-path={source.parent}"]
    cmd += FORMATS[fmt][1]
    if fmt == "pdf" and pdf_engine:
        cmd.append(f"--pdf-engine={pdf_engine}")
    if fmt == "pdf" and papersize:
        cmd.append(f"--variable=papersize:{papersize}")
    if fmt == "slides" and reveal is not None:
        cmd.append(f"--variable=revealjs-url:{reveal}")
    if toc:
        cmd.append("--toc")
    return cmd


def mark_built(target: PathLike, source: PathLike) -> None:
    """The built file remembers its source, relative to its own folder: it survives moving both."""
    if not hasattr(os, "setxattr"):
        return
    target = Path(target)
    relative = os.path.relpath(Path(source).resolve(), target.resolve().parent)
    try:
        os.setxattr(str(target), SOURCE_ATTR, relative.encode("utf-8"))
    except OSError:
        pass  # a file system without attributes: the file is built all the same


def source_of(target: PathLike) -> Optional[Path]:
    """The source a file was built from, or None for a file not built by SEITON."""
    if not hasattr(os, "getxattr"):
        return None
    target = Path(target)
    try:
        raw = os.getxattr(str(target), SOURCE_ATTR)
    except OSError:
        return None
    return Path(os.path.normpath(target.parent / raw.decode("utf-8")))


def render(source: PathLike, fmt: str, out: Optional[PathLike] = None, *, force: bool = False,
           style: bool = True, toc: bool = False, which: Which = shutil.which,
           run=subprocess.run) -> Path:
    """Build `source` as `fmt` in the project's look (unless not `style`); return the built
    file. A file at the target that was not built from this source is left alone unless `force`."""
    source = Path(source).absolute()
    if not source.is_file():
        raise RenderError(f"{source} does not exist.")
    target = target_for(source, fmt, out).absolute()
    if target.resolve() == source.resolve():
        raise RenderError(f"{target} is the source itself.")
    if target.exists() and not force:
        built_from = source_of(target)
        if built_from is None or built_from.resolve() != source.resolve():
            raise NotBuiltHere(f"{target.name} exists and was not built from {source.name}.")
    pandoc, _version = find_pandoc(which=which, run=run)
    engine = None
    if fmt == "pdf":
        engine = pdf_engine(which=which)
        if engine is None:
            raise RenderError("A PDF needs a program that sets it. Typst is recommended "
                              "(https://typst.app, one file); a LaTeX such as texlive-luatex works too.")
    office = None
    if fmt == "odp":
        office = office_program(which=which)
        if office is None:
            raise RenderError("A LibreOffice presentation needs LibreOffice (libreoffice-impress), "
                              "which turns Pandoc's PowerPoint into it.")
    look = find_style_dir(source.parent) if style else None
    paper = None
    if fmt == "pdf":
        try:
            paper = None if names_its_paper(source.read_text(encoding="utf-8", errors="replace")) else paper_size()
        except OSError:
            paper = paper_size()

    reveal = None
    if fmt == "slides":
        template = run([pandoc, "--print-default-template=revealjs"], capture_output=True, text=True)
        reveal = local_reveal(reveal_major(template.stdout or ""))

    def build(engine):
        # The project's pandoc.yaml comes after (style_args) and wins over the paper.
        with tempfile.TemporaryDirectory(prefix="seiton-render-") as work:
            if fmt != "odp":
                cmd = pandoc_command(source, target, fmt, pandoc=pandoc, pdf_engine=engine, toc=toc,
                                     papersize=paper, reveal=reveal)
                return run(cmd + style_args(look, fmt, engine, work), capture_output=True, text=True,
                           cwd=source.parent)
            # ODP: PowerPoint in the work folder (never beside the source), then LibreOffice
            middle = Path(work) / (source.stem + ".pptx")
            cmd = pandoc_command(source, middle, "pptx", pandoc=pandoc, toc=toc)
            done = run(cmd + style_args(look, fmt, None, work), capture_output=True, text=True,
                       cwd=source.parent)
            if done.returncode != 0:
                return done
            turned = run(office_command(office, middle, fmt, work), capture_output=True, text=True,
                         cwd=work)
            made = Path(work) / (source.stem + ".odp")
            if turned.returncode != 0 or not made.is_file():
                said = (turned.stderr or turned.stdout or "").strip() or "it wrote nothing"
                raise RenderError(f"LibreOffice could not turn {target.name}:\n{said}")
            shutil.move(str(made), str(target))
            return turned

    done = build(engine)
    said = (done.stderr or done.stdout or "").strip()
    unknown = re.search(r"Unicode character (.+?)\s*\n?\s*not set up", said)
    if done.returncode != 0 and engine == "pdflatex" and unknown:
        slower = unicode_engine(which=which)
        if slower is None:
            raise RenderError(f"pdflatex does not know the character {unknown.group(1).strip()}. "
                              "Install texlive-luatex (or Typst, https://typst.app), which know them all.")
        done = build(slower)
        said = (done.stderr or done.stdout or "").strip()
    if done.returncode != 0:
        if fmt == "slides" and reveal is None and "Could not fetch" in said:
            raise RenderError("Slides carry reveal.js inside, and there is no copy here and no "
                              "network to fetch it. ./install.sh --render fetches it once.")
        missing = re.search(r"File `([^']+\.sty)' not found", said)
        if missing:
            raise RenderError(f"The LaTeX here lacks {missing.group(1)}, which Pandoc needs. "
                              "Install texlive-latex-recommended (and texlive-luatex), or Typst "
                              "(https://typst.app, one file), which is preferred when present.")
        raise RenderError(f"Pandoc could not build {target.name}:\n{said}")
    mark_built(target, source)
    return target


def can_print(which: Which = shutil.which) -> bool:
    """Whether a note can be printed as Pandoc's PDF here (else the editor prints it its way)."""
    return which("pandoc") is not None and pdf_engine(which=which) is not None


def print_markdown(source: PathLike, printer: str, *, style: bool = True,
                   which: Which = shutil.which, run=subprocess.run) -> None:
    """Print `source` on `printer` as the PDF "Print -> PDF" makes of it, in the project's look.
    The PDF is made apart and goes once printed: nothing is laid beside the note."""
    from core import printers

    source = Path(source).absolute()
    with tempfile.TemporaryDirectory(prefix="seiton-print-") as work:
        pdf = render(source, "pdf", Path(work) / (source.stem + ".pdf"), style=style, which=which,
                     run=run)
        try:
            printers.send(pdf, printer, title=source.stem)
        except printers.PrintError as problem:
            raise RenderError(f"{printer} did not print {source.name}: {problem}") from problem


# --- built files: from what, and out of date --------------------------------------------------

@dataclass(frozen=True)
class Built:
    """What SEITON knows of a file it built."""
    source: Path
    stale: bool  # the source changed after the build
    lost: bool  # the source is no longer where the mark says


def format_of(target: PathLike) -> Optional[str]:
    """The format a file was built as, from its ending; None for an ending SEITON does not build."""
    name = Path(target).name
    for fmt, (ending, _) in sorted(FORMATS.items(), key=lambda item: -len(item[1][0])):
        if name.endswith(ending) and len(name) > len(ending):
            return fmt
    return None


def built_state(target: PathLike) -> Optional[Built]:
    """From what `target` was built and whether that is still so; None for a file not built."""
    source = source_of(target)
    if source is None:
        return None
    try:
        source_time = source.stat().st_mtime
    except OSError:
        return Built(source, stale=False, lost=True)
    return Built(source, stale=source_time > Path(target).stat().st_mtime, lost=False)


def built_files(folder: PathLike) -> List[Tuple[Path, Built]]:
    """The built files below `folder`, in order. Hidden folders (.seiton among them) are not
    looked into; symlinks are not followed."""
    found = []
    for here, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(files):
            path = Path(here) / name
            if path.is_symlink() or format_of(path) is None:
                continue
            state = built_state(path)
            if state is not None:
                found.append((path, state))
    return found


def render_again(folder: PathLike, *, style: bool = True,
                 on_start: Optional[Callable[[Path], None]] = None, which: Which = shutil.which,
                 run=subprocess.run) -> List[Tuple[Path, Optional[str]]]:
    """Build again what is out of date below `folder`, each in its place and format. For each:
    the built file and None, or what went wrong. on_start hears of each before it is built
    (a PDF takes seconds)."""
    results = []
    for target, state in built_files(folder):
        if state.lost:
            results.append((target, f"its source {state.source} is gone."))
            continue
        if not state.stale:
            continue
        if on_start is not None:
            on_start(target)
        try:
            render(state.source, format_of(target), target, style=style, which=which, run=run)
            results.append((target, None))
        except RenderError as problem:
            results.append((target, str(problem)))
    return results


# --- the note before building: what the built file holds, and who sees where it goes ----------

@dataclass(frozen=True)
class RightsNote:
    """The source is read by fewer people than where its built file goes."""
    groups: List[str]  # the roles that may read the source, as written in ACLs.md
    more: List[str]  # people who may read where the built file goes, but not the source
    outside: bool  # the built file goes where no rules of a project reach


def _readers(view, path) -> set:
    return {user for user in view.policy.users if "read" in view.rights_for_user(user, path)}


def rights_note(source: PathLike, target: PathLike) -> Optional[RightsNote]:
    """The note to show before `source` is built into `target`, or None when there is nothing to
    say: no rules govern the source, or no one reads the target who may not read the source.
    Exporting is not refused (docs/Designdokument.md): this only says what the file holds."""
    from core.acl_view import ACLView  # the rights only when asked: render runs without them

    view = ACLView.for_path(source)
    if view is None:
        return None
    readers = _readers(view, source)
    groups = sorted(p.name for p in view.principals(source) if p.kind == "role" and "read" in p.rights)
    there = ACLView.for_path(Path(target).absolute().parent)
    if there is None:
        if readers >= set(view.policy.users):
            return None  # everyone of the project reads it anyway
        return RightsNote(groups, [], outside=True)
    more = _readers(there, target) - readers
    if not more:
        return None
    return RightsNote(groups, sorted(there.policy.display_name(user) for user in more), outside=False)


def rights_note_text(source: PathLike, target: PathLike) -> Optional[str]:
    """The note in words, or None."""
    note = rights_note(source, target)
    if note is None:
        return None
    source, target = Path(source), Path(target)
    held = (f"{target.name} will contain {source.name}, which only "
            f"{', '.join(note.groups) or 'few'} may read.")
    if note.outside:
        return f"{held} It goes outside the project's rights: whoever gets it can read it."
    return f"{held} Where it goes, {', '.join(note.more)} can read it too."
