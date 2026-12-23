#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
seiton render - a Markdown file as PDF, Word, PowerPoint, web page or slides.

Pandoc does the work (core/render.py). The result lies beside the source unless --out says
otherwise, and remembers its source: building again overwrites it, a file of the same name that
was not built from this source is left alone (--force overwrites it). When the result goes
where people read it who may not read its source, a note says so first (--quiet: none). The look is the
project's: the nearest .seiton/Style above the source (reference.docx, reference.pptx,
style.css, pdf.typ or pdf.tex, pandoc.yaml); --no-style leaves it out.

    seiton render Bericht.md                  Bericht.pdf
    seiton render Bericht.md --to docx,slides Bericht.docx, Bericht.slides.html
    seiton render *.md --out Ausgang          each as PDF into Ausgang/
    seiton render --again [FOLDER]            build again what is out of date below FOLDER
    seiton render --offers Bericht.md         the formats that fit the file now (they grow with it)
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from core.brand import COMMAND  # noqa: E402
from core.render import (FORMATS, STYLE_REL, NotBuiltHere, RenderError, offers_for, render, render_again,  # noqa: E402
                         rights_note_text, target_for)


def parse_args(args=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog=f"{COMMAND} render",
        description="Build a Markdown file as PDF, Word, PowerPoint, web page or slides (with Pandoc).",
    )
    parser.add_argument("sources", nargs="*", metavar="FILE",
                        help="the Markdown file(s); with --again the folder(s), here by default")
    parser.add_argument("--again", action="store_true",
                        help="build again every built file below the folder(s) whose source is newer")
    parser.add_argument("--to", action="append", metavar="FORMAT",
                        help=f"{', '.join(FORMATS)}; several with commas or repeated (default: pdf)")
    parser.add_argument("--out", metavar="PATH",
                        help="a folder for the results, or the file for a single one (default: beside the source)")
    parser.add_argument("--force", action="store_true",
                        help="overwrite a file of the same name that was not built from this source")
    parser.add_argument("--offers", action="store_true",
                        help="only list the formats that fit the file now, one per line")
    parser.add_argument("--toc", action="store_true", help="with a table of contents")
    parser.add_argument("--quiet", action="store_true",
                        help="no note when the result goes where more people read it than its source")
    parser.add_argument("--no-style", dest="style", action="store_false",
                        help=f"Pandoc's own look instead of the project's ({STYLE_REL})")
    parsed = parser.parse_args(args)
    if not parsed.sources and not parsed.again:
        parser.error("a Markdown file is needed (or --again)")
    return parsed


def again(folders, style: bool) -> int:
    failed = built = False
    for folder in folders or ["."]:
        def making(target):
            print(f"Making {Path(target).name} …", file=sys.stderr, flush=True)

        for target, problem in render_again(folder, style=style, on_start=making):
            if problem:
                print(f"{COMMAND} render: {target}: {problem}", file=sys.stderr)
                failed = True
            else:
                print(target)
                built = True
    if not failed and not built:
        print("Nothing is out of date.")
    return 1 if failed else 0


def formats_of(given) -> list:
    """The formats asked for, in order, each once."""
    wanted = [part.strip() for item in (given or ["pdf"]) for part in item.split(",") if part.strip()]
    return list(dict.fromkeys(wanted))


def main(argv=None) -> int:
    args = parse_args(argv)
    if args.again:
        return again(args.sources, args.style)
    if args.offers:
        for source in args.sources:
            try:
                # what render builds; a mail of the note is the programs' (core/mail.py)
                print("\n".join(fmt for fmt in offers_for(source) if fmt in FORMATS))
            except OSError as problem:
                print(f"{COMMAND} render: {problem}", file=sys.stderr)
                return 1
        return 0
    formats = formats_of(args.to)
    unknown = [fmt for fmt in formats if fmt not in FORMATS]
    if unknown:
        print(f"{COMMAND} render: unknown format {', '.join(unknown)}. Known: {', '.join(FORMATS)}.",
              file=sys.stderr)
        return 2
    many = len(args.sources) * len(formats) > 1
    if many and args.out and not Path(args.out).is_dir():
        print(f"{COMMAND} render: several results need a folder for --out, not a file.", file=sys.stderr)
        return 2
    failed = False
    for source in args.sources:
        for fmt in formats:
            try:
                target = target_for(source, fmt, args.out)
                if not args.quiet:
                    note = rights_note_text(source, target)
                    if note:
                        print(f"Note: {note}", file=sys.stderr)
                # Pandoc takes seconds (a PDF with LaTeX up to 20): say what is waited for.
                print(f"Making {target.name} …", file=sys.stderr, flush=True)
                print(render(source, fmt, args.out, force=args.force, style=args.style, toc=args.toc))
            except RenderError as problem:
                hint = " --force overwrites it." if isinstance(problem, NotBuiltHere) else ""
                print(f"{COMMAND} render: {problem}{hint}", file=sys.stderr)
                failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
