# render.py - one Markdown source, many formats
#
# docs/Designdokument.md, "One Markdown source, many formats": a Markdown file becomes a PDF, a
# Word or PowerPoint file, a web page or slides. Pandoc does the work, called as a program of its
# own (its GPL does not reach SEITON this way). The built file remembers its source in an extended
# attribute, so it can be shown as derived and is not overwritten when it was not built from here.
#
# The CLI (cli/seiton_render.py) is the first client; Scope and PostFix follow.

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Callable, Optional, Tuple, Union

from core.brand import XATTR_PREFIX

SOURCE_ATTR = XATTR_PREFIX + "source"
MIN_PANDOC = (3, 0)  # --embed-resources, the typst engine; distributions ship older ones

# Each format: the ending of the built file, and what Pandoc is told beyond the ending.
FORMATS = {
    "pdf": (".pdf", []),
    "docx": (".docx", []),
    "pptx": (".pptx", []),
    "html": (".html", ["--to=html5", "--embed-resources"]),
    "slides": (".slides.html", ["--to=revealjs"]),
}
# The programs that set a PDF, the best first: typst is small and fast, lualatex and xelatex
# know Unicode fonts, pdflatex is everywhere.
PDF_ENGINES = ("typst", "lualatex", "xelatex", "pdflatex")

PathLike = Union[str, Path]
Which = Callable[[str], Optional[str]]


class RenderError(Exception):
    """Something the user can act on: the message says what and, where it can, how."""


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


def pandoc_command(source: PathLike, target: PathLike, fmt: str, *, pandoc: str = "pandoc",
                   pdf_engine: Optional[str] = None) -> list:
    """What Pandoc is asked to do. Pictures and other files are looked for beside the source."""
    source = Path(source)
    cmd = [pandoc, str(source), "-o", str(target), "--standalone",
           f"--resource-path={source.parent}"]
    cmd += FORMATS[fmt][1]
    if fmt == "pdf" and pdf_engine:
        cmd.append(f"--pdf-engine={pdf_engine}")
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
           which: Which = shutil.which, run=subprocess.run) -> Path:
    """Build `source` as `fmt`; return the built file. A file at the target that was not built
    from this source is left alone unless `force`."""
    source = Path(source).absolute()
    if not source.is_file():
        raise RenderError(f"{source} does not exist.")
    target = target_for(source, fmt, out).absolute()
    if target.resolve() == source.resolve():
        raise RenderError(f"{target} is the source itself.")
    if target.exists() and not force:
        built_from = source_of(target)
        if built_from is None or built_from.resolve() != source.resolve():
            raise RenderError(f"{target} exists and was not built from {source.name}. "
                              "--force overwrites it.")
    pandoc, _version = find_pandoc(which=which, run=run)
    engine = None
    if fmt == "pdf":
        engine = pdf_engine(which=which)
        if engine is None:
            raise RenderError("A PDF needs a program that sets it. Typst is recommended "
                              "(https://typst.app, one file); a LaTeX such as texlive-luatex works too.")
    cmd = pandoc_command(source, target, fmt, pandoc=pandoc, pdf_engine=engine)
    done = run(cmd, capture_output=True, text=True, cwd=source.parent)
    if done.returncode != 0:
        said = (done.stderr or done.stdout or "").strip()
        missing = re.search(r"File `([^']+\.sty)' not found", said)
        if missing:
            raise RenderError(f"The LaTeX here lacks {missing.group(1)}, which Pandoc needs. "
                              "Install texlive-latex-recommended (and texlive-luatex), or Typst "
                              "(https://typst.app, one file), which is preferred when present.")
        raise RenderError(f"Pandoc could not build {target.name}:\n{said}")
    mark_built(target, source)
    return target
