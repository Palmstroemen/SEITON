#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
seiton time - time tracking from the command line.

    seiton time backfill                  what the Claude transcripts would add, as a list
    seiton time backfill --since 2026-11-01 --hold 4
    seiton time backfill --moved ~/Dokumente/MyOS=~/Dokumente/SEITON
    seiton time backfill --write          the same, and the rows are written
    seiton time reassign ~/Dokumente/DesertGreener --since 2026-11-17 --until 2026-11-19
                                          the clock's minutes there, given to the projects
                                          the transcripts show (--write to write)

backfill adds the past roughly (Designdocument Time.md, 4.9): the time between two of one's own
prompts goes to the project of the second, at most the hold time (5 minutes); one row per day and
project, kind "nachgetragen", note "aus Claude-Protokollen, geschätzt". Stretches the time files
already hold with a From (the clock's) are left out. Only the time and the folder of a prompt are
read, never its text. It lists; with --write it adds the rows to the persons' time files, each
into its nearest project (a parent collects its children). Writing again adds nothing.
"""

import argparse
import json
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from core.brand import COMMAND  # noqa: E402


def _hm(duration: timedelta) -> str:
    minutes = int(duration.total_seconds() // 60)
    return f"{minutes // 60}:{minutes % 60:02d}"


def _moved(values):
    moved = {}
    for value in values or ():
        old, sep, new = value.partition("=")
        if not sep or not old or not new:
            raise argparse.ArgumentTypeError(f"--moved {value!r}: OLD=NEW")
        moved[Path(old).expanduser()] = Path(new).expanduser()
    return moved


def _ledger_projects(path: Path):
    """The projects the clock has counted into: their files may hold time already."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [Path(p) for p in (data.get("projects") or {}) if Path(p).is_dir()]


def parse_args(args=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog=f"{COMMAND} time", description="Time tracking.")
    sub = parser.add_subparsers(dest="command", required=True)
    back = sub.add_parser("backfill", help="add the past from the Claude transcripts")
    back.add_argument("--hold", type=int, default=5, metavar="MIN",
                      help="at most this many minutes before a prompt count (default 5)")
    back.add_argument("--since", type=date.fromisoformat, metavar="DATE")
    back.add_argument("--until", type=date.fromisoformat, metavar="DATE")
    back.add_argument("--moved", action="append", metavar="OLD=NEW",
                      help="a folder that moved or was renamed; repeatable")
    back.add_argument("--write", action="store_true",
                      help="write the rows into the time files (without: only list them)")
    back.add_argument("--language", default="de", choices=("de", "en"),
                      help="language of a time file begun anew (default de)")
    back.add_argument("--claude", type=Path, metavar="FOLDER", help=argparse.SUPPRESS)
    back.add_argument("--ledger", type=Path, metavar="FILE", help=argparse.SUPPRESS)
    give = sub.add_parser("reassign", help="give the clock's minutes in a project to the projects "
                                           "the Claude transcripts show")
    give.add_argument("project", type=Path, help="the project the clock counted into")
    give.add_argument("--hold", type=int, default=5, metavar="MIN",
                      help="a trace holds this many minutes before a prompt (default 5)")
    give.add_argument("--since", type=date.fromisoformat, metavar="DATE")
    give.add_argument("--until", type=date.fromisoformat, metavar="DATE")
    give.add_argument("--moved", action="append", metavar="OLD=NEW",
                      help="a folder that moved or was renamed; repeatable")
    give.add_argument("--write", action="store_true", help="write (without: only list)")
    give.add_argument("--language", default="de", choices=("de", "en"),
                      help="language of a time file begun anew (default de)")
    give.add_argument("--person", help=argparse.SUPPRESS)
    give.add_argument("--claude", type=Path, metavar="FOLDER", help=argparse.SUPPRESS)
    return parser.parse_args(args)


def backfill(args) -> int:
    from core import time_traces
    from core.clock import default_store
    from core.identity import person_for

    if args.hold < 1:
        print("Error: --hold must be at least 1 minute", file=sys.stderr)
        return 2
    try:
        moved = _moved(args.moved)
    except argparse.ArgumentTypeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    prompts = time_traces.claude_prompts(args.claude or time_traces.CLAUDE_ROOT)
    ledger = args.ledger or default_store().with_name("ledger.json")
    plan = time_traces.plan(prompts, person_of=person_for, hold=timedelta(minutes=args.hold),
                            moved=moved, also=_ledger_projects(ledger),
                            since=args.since, until=args.until)

    note = "" if args.write else " Nothing is written."
    print(f"From {len(prompts)} prompts, at most {args.hold} min before each.{note}")
    print()
    if plan.rows:
        width = max(len(str(r.project)) for r in plan.rows)
        for row in plan.rows:
            print(f"{row.day}  {_hm(row.duration):>5}  {str(row.project).ljust(width)}  {row.person}")
        print()
        totals = defaultdict(timedelta)
        for row in plan.rows:
            totals[row.project] += row.duration
        print("Per project:")
        for project, total in sorted(totals.items(), key=lambda item: -item[1]):
            print(f"  {_hm(total):>6}  {project}")
        print(f"  {_hm(sum(totals.values(), timedelta(0))):>6}  all")
    else:
        print("Nothing to add.")
    if plan.counted_already:
        print(f"\nAlready counted in the time files (the clock's stretches): {_hm(plan.counted_already)}")
    if plan.added_already:
        print(f"Days added from the transcripts before, left out: {len(plan.added_already)}")
    if plan.without_project:
        print("\nIn no project (make them projects, or --moved OLD=NEW):")
        for folder, total in sorted(plan.without_project.items(), key=lambda item: -item[1]):
            print(f"  {_hm(total):>6}  {folder}")
    if args.write and plan.rows:
        written = time_traces.write(plan, language=args.language)
        rows = len(plan.rows)
        print(f"\nWritten: {rows} row{'s' if rows != 1 else ''} into {len(written)} "
              f"file{'s' if len(written) != 1 else ''}:")
        for path in written:
            print(f"  {path}")
    return 0


def reassign(args) -> int:
    from core import time_traces
    from core.identity import person_for

    if args.hold < 1:
        print("Error: --hold must be at least 1 minute", file=sys.stderr)
        return 2
    try:
        moved = _moved(args.moved)
    except argparse.ArgumentTypeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    source = args.project.expanduser().resolve()
    person_of = (lambda project: args.person) if args.person else person_for
    prompts = time_traces.claude_prompts(args.claude or time_traces.CLAUDE_ROOT)
    plan = time_traces.regive(prompts, source, person_of=person_of,
                              hold=timedelta(minutes=args.hold), moved=moved,
                              since=args.since, until=args.until)
    note = "" if args.write else " Nothing is written."
    print(f"The clock's rows in {source}, given by the traces (at most {args.hold} min before "
          f"each prompt).{note}")
    if not plan:
        print("\nNothing to give anew.")
        return 0
    totals = defaultdict(timedelta)
    for item in plan:
        old = item.old
        print(f"\n{old.day}  {old.start:%H:%M}  {_hm(old.duration):>5}")
        for project, stretch in item.parts:
            mark = "  stays" if project == source else ""
            print(f"    {stretch.start:%H:%M}  {_hm(stretch.duration):>5}  {project}{mark}")
            if project != source:
                totals[project] += stretch.duration
    print("\nGiven to:")
    for project, total in sorted(totals.items(), key=lambda item: -item[1]):
        print(f"  {_hm(total):>6}  {project}")
    print(f"  {_hm(sum(totals.values(), timedelta(0))):>6}  all, from {source}")
    if args.write:
        written = time_traces.write_regiven(plan, language=args.language)
        print(f"\nWritten: {len(written)} file{'s' if len(written) != 1 else ''}:")
        for path in written:
            print(f"  {path}")
    return 0


def main(argv=None) -> None:
    args = parse_args(argv)
    if args.command == "backfill":
        sys.exit(backfill(args))
    if args.command == "reassign":
        sys.exit(reassign(args))


if __name__ == "__main__":
    main()
