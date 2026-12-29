"""Generate safe, styled thumbnails for Markdown files."""

from __future__ import annotations

import argparse
import html
import os
import re
from pathlib import Path
from core.brand import META_DIR, NAME, getenv

try:
    from PIL import Image, ImageDraw, ImageFont
except Exception:  # pragma: no cover - runtime optional dependency
    Image = None
    ImageDraw = None
    ImageFont = None


HEX_RE = re.compile(r"^#[0-9a-fA-F]{3}([0-9a-fA-F]{3})?$")
BG_COLOR_LINE_RE = re.compile(r"^\s*background_color\s*:\s*['\"]?(#[0-9a-fA-F]{3,6})['\"]?\s*$")
CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
SCRIPT_TAG_RE = re.compile(r"<\s*script\b[^>]*>.*?<\s*/\s*script\s*>", re.IGNORECASE | re.DOTALL)
HTML_TAG_RE = re.compile(r"<[^>]+>")
MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
AUTO_LINK_RE = re.compile(r"<([^>]+)>")
MD_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
WIKI_LINK_RE = re.compile(r"!?\[\[(?:[^\]|]*\|)?([^\]|]+)\]\]")
# Emphasis: the signs stand at the words' edges (4_Finanz, 2 * 3 keep theirs), not in `code`, and
# close in the same paragraph; the length is limited, or many unclosed ones would take long.
EMPHASIS_RES = [
    re.compile(rf"(?<![\w`{re.escape(sign[0])}]){re.escape(sign)}(?=[^\s{re.escape(sign[0])}])"
               rf"((?:(?!\n[ \t]*\n).){{1,600}}?)(?<=\S){re.escape(sign)}(?![\w`{re.escape(sign[0])}])", re.DOTALL)
    for sign in ("***", "**", "__", "~~", "==", "*", "_")
]
INLINE_CODE_RE = re.compile(r"(?<!`)`([^`\n]+)`(?!`)")
RULE_LINE_RE = re.compile(r"(?:[-*_]\s*){3,}")
STYLE_ALIASES = {
    "postit": "postit",
    "kurznotiz": "postit",
    "sticky": "postit",
    "a4": "sheet",
    "sheet": "sheet",
    "blatt": "sheet",
    "mitschrift": "sheet",
    "notebook": "notebook",
    "heft": "notebook",
    "konzept": "notebook",
    "cloud": "cloud",
    "gedankenskizze": "cloud",
    "chat": "chat",
    "aichat": "chat",
    "sprechblase": "chat",
    "config": "config",
    "konfig": "config",
    "konfiguration": "config",
    "settings": "config",
}
SPEAKER_LINE_RE = re.compile(
    r"^\s*(user|assistant|system|human|ai|prompt|frage|antwort|ich|du|you)\s*[:\-]\s+",
    re.IGNORECASE,
)
SAFE_MAX_INPUT_BYTES = 2_000_000
SAFE_MAX_INPUT_LINES = 5_000
SNIPPET_MAX_CHARS = 8_000  # the text's beginning is all a preview shows; the rest is not searched for signs
SNIPPET_MAX_LINE = 1_000
SAFE_MAX_LINE_LENGTH = 4_000
FALLBACK_PNG_1X1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\x0cIDATx\x9cc```\x00"
    b"\x00\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _debug(message: str) -> None:
    if getenv("THUMBNAILER_DEBUG") == "1":
        print(f"[seiton-md-thumbnailer] {message}", file=os.sys.stderr)


def split_frontmatter(text: str) -> tuple[str, str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return "", text
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            return "\n".join(lines[1:idx]), "\n".join(lines[idx + 1 :])
    return "", text


def _parse_frontmatter(text: str) -> dict[str, str]:
    frontmatter, _ = split_frontmatter(text)
    meta: dict[str, str] = {}
    for line in frontmatter.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        meta[key.strip().lower()] = value.strip().strip("'\"")
    return meta


def normalize_hex_color(color: str, default: str = "#ffffff") -> str:
    value = (color or "").strip()
    if not HEX_RE.fullmatch(value):
        return default
    if len(value) == 4:
        return "#" + "".join(ch * 2 for ch in value[1:]).lower()
    return value.lower()


def _hex_to_rgb(color: str, fallback: tuple[int, int, int] = (255, 255, 255)) -> tuple[int, int, int]:
    normalized = normalize_hex_color(color, default="")
    if not normalized:
        return fallback
    try:
        return (int(normalized[1:3], 16), int(normalized[3:5], 16), int(normalized[5:7], 16))
    except Exception:
        return fallback


def extract_background_color(markdown_text: str, default: str = "#ffffff") -> str:
    frontmatter, body = split_frontmatter(markdown_text)
    for block in (frontmatter, body):
        for line in block.splitlines():
            match = BG_COLOR_LINE_RE.match(line)
            if match:
                return normalize_hex_color(match.group(1), default=default)
    return default


def sanitize_markdown_for_preview(markdown_text: str) -> str:
    text = SCRIPT_TAG_RE.sub("", markdown_text or "")

    def _replace_md_link(match: re.Match) -> str:
        label = match.group(1)
        url = (match.group(2) or "").strip().lower()
        if url.startswith("javascript:") or url.startswith("data:text/html"):
            return label
        return label

    text = MD_LINK_RE.sub(_replace_md_link, text)
    text = AUTO_LINK_RE.sub(lambda m: m.group(1), text)
    text = HTML_TAG_RE.sub("", text)
    text = html.unescape(text)
    text = CONTROL_CHARS_RE.sub("", text)
    return text


def _without_inline_signs(text: str) -> str:
    """The words without the signs of emphasis, code, pictures and links between notes."""
    text = WIKI_LINK_RE.sub(r"\1", text)
    for pattern in EMPHASIS_RES:
        text = pattern.sub(r"\1", text)
    return INLINE_CODE_RE.sub(r"\1", text)


def markdown_to_snippet(markdown_text: str, max_lines: int = 8) -> str:
    _, body = split_frontmatter(markdown_text)
    safe = sanitize_markdown_for_preview(MD_IMAGE_RE.sub(r"\1", body[:SNIPPET_MAX_CHARS]))
    lines: list[str] = []
    found = 0
    in_fence = False
    for raw in safe.splitlines():
        line = raw.strip()
        if line.startswith("```") or line.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if RULE_LINE_RE.fullmatch(line):
            continue
        line = re.sub(r"^(?:>\s*)+", "", line)
        line = re.sub(r"^\s{0,3}#{1,6}\s*", "", line)
        line = re.sub(r"^\s*[-*+]\s+(?:\[[ xX]\]\s+)?", "", line)
        line = re.sub(r"^\s*\d+\.\s+", "", line)
        line = re.sub(r"\s+", " ", line).strip()
        lines.append(line[:SNIPPET_MAX_LINE])  # an empty one, too: it ends a paragraph
        found += bool(line)
        if found >= max_lines:
            break
    shown = _without_inline_signs("\n".join(lines))
    return "\n".join(line for line in shown.splitlines() if line.strip()) or "Markdown note"


def _normalize_style_key(value: str | None) -> str | None:
    if not value:
        return None
    key = re.sub(r"[^a-z0-9]+", "", value.strip().lower())
    if not key:
        return None
    return STYLE_ALIASES.get(key)


def _line_count_for_autodetect(markdown_text: str) -> int:
    _, body = split_frontmatter(markdown_text)
    count = 0
    in_fence = False
    for raw in body.splitlines():
        line = raw.strip()
        if line.startswith("```") or line.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence or not line:
            continue
        count += 1
    return count


def _looks_like_ai_chat(markdown_text: str) -> bool:
    _, body = split_frontmatter(markdown_text)
    nonempty = [ln.strip() for ln in body.splitlines() if ln.strip()]
    if len(nonempty) < 18:
        return False
    speaker_lines = 0
    speakers: set[str] = set()
    for line in nonempty:
        match = SPEAKER_LINE_RE.match(line)
        if not match:
            continue
        speaker_lines += 1
        speakers.add(match.group(1).lower())
    return speaker_lines >= 8 and len(speakers) >= 2


def _is_settings_path(input_path: Path | None) -> bool:
    if not input_path:
        return False

    def _contains_settings_dir(parts: tuple[str, ...]) -> bool:
        return any(part.lower() == META_DIR.lower() for part in parts)

    if _contains_settings_dir(input_path.parts):
        return True
    try:
        return _contains_settings_dir(input_path.resolve(strict=False).parts)
    except Exception:
        return False


def detect_note_style(markdown_text: str, input_path: Path | None = None) -> str:
    """Resolve note style from explicit metadata or conservative autodetect rules."""
    meta = _parse_frontmatter(markdown_text)
    explicit = _normalize_style_key(meta.get("note_style") or meta.get("myos_note_style"))
    if explicit:
        return explicit

    if _is_settings_path(input_path):
        return "config"
    if _looks_like_ai_chat(markdown_text):
        return "chat"

    line_count = _line_count_for_autodetect(markdown_text)
    if line_count < 10:
        return "postit"
    if line_count < 100:
        return "sheet"
    return "notebook"


def _load_font(size: int):
    if ImageFont is None:
        return None
    for candidate in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ):
        try:
            return ImageFont.truetype(candidate, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


def _wrap_to_width(draw, text: str, font, width: float) -> list[str]:
    """text in lines no wider than width as drawn; a word wider than a line is broken."""
    lines: list[str] = []
    line = ""
    for word in text.split():
        joined = f"{line} {word}" if line else word
        if draw.textlength(joined, font=font) <= width:
            line = joined
            continue
        if line:
            lines.append(line)
        while len(word) > 1 and draw.textlength(word, font=font) > width:
            cut = 1
            while draw.textlength(word[:cut + 1], font=font) <= width:
                cut += 1
            lines.append(word[:cut])
            word = word[cut:]
        line = word
    if line:
        lines.append(line)
    return lines


def _draw_paper(draw, size: int, style: str, bg: str) -> tuple[tuple[int, int, int, int], int]:
    if style == "postit":
        x0, y0 = int(size * 0.06), int(size * 0.10)
        x1, y1 = int(size * 0.94), int(size * 0.90)
        draw.rounded_rectangle((x0, y0, x1, y1), radius=int(size * 0.06), fill=bg, outline="#b9ae67", width=2)
        fold = int(size * 0.14)
        draw.polygon([(x1 - fold, y0), (x1, y0), (x1, y0 + fold)], fill="#efe39a", outline="#b9ae67")
        return (x0 + 12, y0 + 18, x1 - 12, y1 - 12), 7
    if style == "sheet":
        x0, y0 = int(size * 0.14), int(size * 0.06)
        x1, y1 = int(size * 0.88), int(size * 0.94)
        draw.rounded_rectangle((x0, y0, x1, y1), radius=int(size * 0.02), fill=bg, outline="#c8c8c8", width=2)
        for i in range(8):
            ly = y0 + int(size * 0.13) + i * int(size * 0.08)
            draw.line((x0 + 12, ly, x1 - 12, ly), fill="#e6e6e6", width=1)
        return (x0 + 14, y0 + 26, x1 - 14, y1 - 12), 10
    if style == "notebook":
        x0, y0 = int(size * 0.10), int(size * 0.06)
        x1, y1 = int(size * 0.92), int(size * 0.94)
        draw.rounded_rectangle((x0, y0, x1, y1), radius=int(size * 0.03), fill=bg, outline="#b6b2a8", width=2)
        bind_x = x0 + int(size * 0.09)
        # Darker textile-like binding strip on the left.
        draw.rectangle((x0, y0, bind_x, y1), fill="#a0a095", outline="#00005f", width=1)
        for rib in range(5):
            lx = x0 + int((bind_x - x0) * (rib + 1) / 6)
            draw.line((lx, y0 + 2, lx, y1 - 2), fill="#7d7263", width=1)
        for i in range(7):
            ly = y0 + int(size * 0.09) + i * int(size * 0.10)
            draw.line((bind_x + 8, ly, x1 - 8, ly), fill="#d8d2c6", width=1)
        return (bind_x + 12, y0 + 16, x1 - 12, y1 - 12), 9
    if style == "cloud":
        x0, y0 = int(size * 0.08), int(size * 0.10)
        x1, y1 = int(size * 0.92), int(size * 0.90)
        cloud_rgb = _hex_to_rgb(bg, fallback=(232, 244, 255))
        bubble_fill = (
            cloud_rgb[0],
            cloud_rgb[1],
            cloud_rgb[2],
            255,
        )
        # Stronger background cloud bubbles (left/right/bottom), without outlines.
        # Keep all circles fully inside the square icon to avoid clipping artifacts.
        bg_bubbles = [
            (x0 + int(size * 0.18), y0 + int(size * 0.42), int(size * 0.26)),
            (x1 - int(size * 0.22), y0 + int(size * 0.40), int(size * 0.30)),
            (x0 + int(size * 0.30), y1 - int(size * 0.12), int(size * 0.21)),
            (x0 + int(size * 0.52), y1 - int(size * 0.11), int(size * 0.23)),
            (x1 - int(size * 0.30), y1 - int(size * 0.12), int(size * 0.21)),
        ]
        for cx, cy, r_bg in bg_bubbles:
            draw.ellipse((cx - r_bg, cy - r_bg, cx + r_bg, cy + r_bg), fill=bubble_fill)

        draw.rounded_rectangle((x0, y0 + int(size * 0.06), x1, y1), radius=int(size * 0.10), fill=bg, outline=bg, width=2)
        r = int(size * 0.115)
        tops = [
            (x0 + int(size * 0.16), y0 + int(size * 0.10)),
            (x0 + int(size * 0.34), y0 + int(size * 0.03)),
            (x0 + int(size * 0.54), y0 + int(size * 0.07)),
            (x0 + int(size * 0.72), y0 + int(size * 0.12)),
        ]
        for cx, cy in tops:
            draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=bg)
        return (x0 + 14, y0 + 40, x1 - 14, y1 - 10), 6
    if style == "config":
        x0, y0 = int(size * 0.16), int(size * 0.14)
        x1, y1 = int(size * 0.84), int(size * 0.86)
        draw.rounded_rectangle((x0, y0, x1, y1), radius=int(size * 0.05), fill=bg, outline="#b0b7bb", width=2)
        # Wrench glyph (no text content for config thumbnails)
        cx, cy = int(size * 0.50), int(size * 0.52)
        head_r = int(size * 0.13)
        draw.ellipse((cx - head_r, cy - head_r, cx + head_r, cy + head_r), fill="#8d9aa3", outline="#66727b", width=2)
        cut_r = int(size * 0.07)
        draw.polygon(
            [
                (cx + int(size * 0.03), cy - int(size * 0.03)),
                (cx + head_r + int(size * 0.03), cy - head_r),
                (cx + head_r, cy),
                (cx + int(size * 0.03), cy + int(size * 0.03)),
            ],
            fill=bg,
            outline=bg,
        )
        draw.rounded_rectangle(
            (cx - int(size * 0.03), cy + int(size * 0.05), cx + int(size * 0.03), cy + int(size * 0.23)),
            radius=int(size * 0.015),
            fill="#8d9aa3",
            outline="#66727b",
            width=2,
        )
        draw.ellipse(
            (cx - int(size * 0.02), cy + int(size * 0.19), cx + int(size * 0.02), cy + int(size * 0.23)),
            fill=bg,
            outline="#66727b",
            width=1,
        )
        return (x0 + 14, y0 + 18, x1 - 14, y0 + 18), 0
    if style == "chat":
        x0, y0 = int(size * 0.08), int(size * 0.20)
        x1, y1 = int(size * 0.92), int(size * 0.72)
        draw.rounded_rectangle((x0, y0, x1, y1), radius=int(size * 0.12), fill=bg, outline="#6f9fc2", width=3)
        tail = [(x0 + int(size * 0.20), y1), (x0 + int(size * 0.34), y1), (x0 + int(size * 0.26), y1 + int(size * 0.12))]
        draw.polygon(tail, fill=bg, outline="#6f9fc2")
        return (x0 + 14, y0 + 14, x1 - 14, y1 - 10), 5

    x0, y0 = int(size * 0.12), int(size * 0.06)
    x1, y1 = int(size * 0.90), int(size * 0.94)
    draw.rounded_rectangle((x0, y0, x1, y1), radius=int(size * 0.03), fill=bg, outline="#b6b2a8", width=2)
    bind_x = x0 + int(size * 0.07)
    draw.rectangle((x0, y0, bind_x, y1), fill="#ddd8cb")
    for i in range(7):
        ly = y0 + int(size * 0.09) + i * int(size * 0.10)
        draw.line((bind_x + 8, ly, x1 - 8, ly), fill="#d8d2c6", width=1)
    return (bind_x + 12, y0 + 16, x1 - 12, y1 - 12), 9


def render_note_thumbnail(markdown_text: str, output_path: Path, size: int = 256, input_path: Path | None = None) -> None:
    if Image is None:
        raise RuntimeError("Pillow is not available. Install `Pillow` or `python3-pil`.")

    style = detect_note_style(markdown_text, input_path=input_path)
    default_bg = {
        "postit": "#fff59d",
        "sheet": "#ffffff",
        "notebook": "#f4f1e8",
        "cloud": "#e8f4ff",
        "chat": "#d7efff",
        "config": "#eceff1",
    }.get(style, "#f4f1e8")
    bg = extract_background_color(markdown_text, default=default_bg)
    snippet = markdown_to_snippet(markdown_text, max_lines=12)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    text_box, max_lines = _draw_paper(draw, size, style, bg)
    font = _load_font(max(12, int(size * 0.070)))
    width = text_box[2] - text_box[0]
    line_height = max(14, int(size * 0.085))
    glyphs = draw.textbbox((0, 0), "Äg", font=font)[3]  # how far a line reaches down
    max_lines = min(max_lines, max(0, 1 + (text_box[3] - text_box[1] - glyphs) // line_height))
    lines: list[str] = []
    for paragraph in snippet.splitlines():
        # Enough of a very long line: a letter is hardly ever narrower than two pixels.
        lines.extend(_wrap_to_width(draw, paragraph[: width * max_lines], font, width))
        if len(lines) > max_lines:
            break
    if max_lines == 0:
        lines = []  # too small for a line, or a config card: the paper alone
    elif len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and draw.textlength(last + "…", font=font) > width:
            last = last[:-1]
        lines[-1] = last.rstrip() + "…"

    y = text_box[1]
    for line in lines:
        draw.text((text_box[0], y), line, fill="#2f2f2f", font=font)
        y += line_height
    img.save(output_path, format="PNG")


def _read_markdown_safely(input_file: Path) -> tuple[str, bool]:
    with input_file.open("rb") as handle:
        raw = handle.read(SAFE_MAX_INPUT_BYTES + 1)
    truncated = len(raw) > SAFE_MAX_INPUT_BYTES
    if truncated:
        raw = raw[:SAFE_MAX_INPUT_BYTES]
        _debug(f"Input truncated to {SAFE_MAX_INPUT_BYTES} bytes: {input_file}")
    text = raw.decode("utf-8", errors="replace")

    cleaned_lines: list[str] = []
    for idx, line in enumerate(text.splitlines()):
        if idx >= SAFE_MAX_INPUT_LINES:
            truncated = True
            _debug(f"Input line-count clipped at {SAFE_MAX_INPUT_LINES}: {input_file}")
            break
        if len(line) > SAFE_MAX_LINE_LENGTH:
            truncated = True
            line = line[: SAFE_MAX_LINE_LENGTH - 1] + "…"
        cleaned_lines.append(line)
    return "\n".join(cleaned_lines), truncated


def _write_fallback_png(output_file: Path) -> None:
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_bytes(FALLBACK_PNG_1X1)


def generate_thumbnail(input_file: Path, output_file: Path, size: int) -> int:
    requested = max(64, min(1024, int(size)))
    try:
        text, truncated = _read_markdown_safely(input_file)
        if Image is None:
            _debug("Pillow missing, writing fallback PNG")
            _write_fallback_png(output_file)
            return 0
        render_note_thumbnail(text, output_file, size=requested, input_path=input_file)
        if truncated:
            _debug("Rendered from truncated input to enforce safety limits")
        return 0
    except Exception as exc:
        _debug(f"Render failed for {input_file}: {exc!r}")
        return 1


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=f"Generate {NAME} markdown thumbnail")
    parser.add_argument("input_file", type=Path, help="Input markdown file path")
    parser.add_argument("output_file", type=Path, help="Output PNG path")
    parser.add_argument("size", nargs="?", default="256", help="Thumbnail size (px)")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        size = int(args.size)
    except ValueError:
        size = 256
    return generate_thumbnail(args.input_file, args.output_file, size)

