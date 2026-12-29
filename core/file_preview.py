"""What Scope's preview pane shows of one entry ("Designdocument File browser.md", step 4).

`describe(path)` says what kind the entry is and brings what the pane needs: the text of a
text or Markdown file (up to TEXT_LIMIT bytes), the URL of a picture, the first page of a PDF
drawn as a picture (pdftoppm, kept in a cache), the number of entries in a folder. It reads
files, so Scope calls it in the background.
"""

from __future__ import annotations

import hashlib
import mimetypes
import os
import shutil
import subprocess
from pathlib import Path
from typing import Callable

TEXT_LIMIT = 64 * 1024
PDF_PX = 1200  # the longer side of a drawn PDF page

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".svg", ".svgz", ".ico",
                  ".tif", ".tiff", ".ppm", ".pgm", ".pbm", ".xpm", ".xbm"}
MARKDOWN_SUFFIXES = {".md", ".markdown", ".mdown", ".mkd"}
TEXT_MIMES = {"application/json", "application/xml", "application/javascript",
              "application/x-sh", "application/x-shellscript", "application/toml",
              "application/x-yaml", "application/yaml", "application/sql"}
SNIFF_BYTES = 8192


def kind_of(path: Path) -> str:
    """folder, image, pdf, markdown, text or other."""
    path = Path(path)
    if path.is_dir():
        return "folder"
    suffix = path.suffix.lower()
    if suffix in IMAGE_SUFFIXES:
        return "image"
    if suffix == ".pdf":
        return "pdf"
    if suffix in MARKDOWN_SUFFIXES:
        return "markdown"
    mime, _ = mimetypes.guess_type(path.name)
    mime = mime or ""
    if mime.startswith("image/"):
        return "image"
    if mime.startswith("text/") or mime in TEXT_MIMES:
        return "text"
    if mime:  # known and neither: an office file, an archive, a video ...
        return "other"
    return "text" if _looks_like_text(path) else "other"


def _looks_like_text(path: Path) -> bool:
    try:
        with open(path, "rb") as handle:
            head = handle.read(SNIFF_BYTES)
    except OSError:
        return False
    if b"\x00" in head:
        return False
    try:
        head.decode("utf-8")
    except UnicodeDecodeError as error:
        # A character cut at the end of the sniffed bytes is still text.
        return error.start >= len(head) - 3
    return True


def read_text(path: Path, limit: int = TEXT_LIMIT) -> tuple[str, bool]:
    """The file's text up to limit bytes, and whether it was cut. UTF-8, else Latin-1."""
    with open(path, "rb") as handle:
        data = handle.read(limit + 1)
    cut = len(data) > limit
    data = data[:limit]
    try:
        return data.decode("utf-8"), cut
    except UnicodeDecodeError as error:
        if cut and error.start >= len(data) - 3:
            return data[:error.start].decode("utf-8"), cut
        return data.decode("latin-1"), cut


def _pdftoppm(source: Path, target: Path, px: int) -> bool:
    tool = shutil.which("pdftoppm")
    if not tool:
        return False
    base = target.with_suffix("")
    result = subprocess.run(
        [tool, "-f", "1", "-l", "1", "-singlefile", "-png", "-scale-to", str(px), str(source), str(base)],
        check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
    return result.returncode == 0 and target.exists()


def default_cache_dir() -> Path:
    home = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache").expanduser()
    return home / "seiton" / "preview"


def _pdf_page(path: Path, cache_dir: Path, render: Callable[[Path, Path, int], bool]) -> str:
    stat = path.stat()
    key = hashlib.md5(f"{path.resolve()}|{stat.st_mtime_ns}|{stat.st_size}|{PDF_PX}".encode()).hexdigest()
    target = cache_dir / f"{key}.png"
    if target.exists():
        return target.as_uri()
    cache_dir.mkdir(parents=True, exist_ok=True)
    try:
        ok = render(path, target, PDF_PX)
    except (OSError, subprocess.SubprocessError):
        ok = False
    return target.as_uri() if ok and target.exists() else ""


def describe(path, *, cache_dir: Path | None = None,
             render_pdf: Callable[[Path, Path, int], bool] = _pdftoppm) -> dict:
    """What the preview pane shows of path (see the module text)."""
    path = Path(path)
    info = {"path": str(path), "name": path.name, "kind": "missing", "text": "", "truncated": False,
            "image": "", "size": -1, "items": -1, "baseUrl": path.parent.as_uri() + "/"}
    try:
        stat = path.stat()
    except OSError:
        return info
    kind = kind_of(path)
    info["kind"] = kind
    try:
        if kind == "folder":
            info["items"] = sum(1 for entry in os.scandir(path) if not entry.name.startswith("."))
            return info
        info["size"] = stat.st_size
        if kind == "image":
            info["image"] = path.as_uri()
        elif kind == "pdf":
            info["image"] = _pdf_page(path, cache_dir or default_cache_dir(), render_pdf)
            if not info["image"]:
                info["kind"] = "other"
        elif kind in ("markdown", "text"):
            info["text"], info["truncated"] = read_text(path)
    except OSError:
        info["kind"] = "other"
    return info
