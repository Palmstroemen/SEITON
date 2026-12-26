# time_buffer.py - the buffer and Freizeit ("Designdocument Time.md", 4.7)
#
# Time with input but without a sure project (the active project stopped holding: no sign of
# work in it for a while) is not guessed into a project: the clock books it to Puffer. The time
# screen asks afterwards, gathered, where it belongs - a project, or Freizeit, a project like any
# other that is never on an invoice. Moving a stretch turns it "korrigiert".
#
# Both are made by the clock's launcher, outside the sandbox (the clock may only write time
# files), and by the time screen, with the person's own rights.

from __future__ import annotations

import dataclasses
import re
from pathlib import Path
from typing import List, Optional, Tuple, Union

from core import time_log as tl
from core.perspective_session import is_project

BUFFER = "Puffer"
LEISURE = "Freizeit"
DOCUMENTS = "Dokumente"
MOVED_NOTE = "aus dem Puffer"
_ACTIVE = re.compile(r"^aktiv: (.+)$")  # core.clock.BUFFER_NOTE


def places(home: Union[str, Path]) -> Optional[Tuple[Path, Path]]:
    """Where Puffer and Freizeit lie: in the root where a Puffer project already is (it may have
    been moved, 2026-12-26), else in ~/Dokumente when it is a root, else in the first root below
    the home; None without any."""
    from core.scope_api import roots_below  # late: heavy

    home = Path(home)
    roots = roots_below(home)
    if not roots:
        return None
    base = next((root for root in roots if is_project(root / BUFFER)), None)
    if base is None:
        base = next((root for root in roots if root.name == DOCUMENTS), roots[0])
    return base / BUFFER, base / LEISURE


def ensure(project: Path) -> bool:
    """Make the folder a project unless it is one; True when it is one."""
    from core.project import ProjectConfig  # late: heavy

    project = Path(project)
    if is_project(project):
        return True
    project.mkdir(parents=True, exist_ok=True)
    return bool(ProjectConfig.make_project(project)) and is_project(project)


def waiting(buffer: Path, person: str) -> List[tl.Stretch]:
    """The stretches waiting in the buffer, oldest first."""
    path = tl.time_file(buffer, person)
    if not path.is_file():
        return []
    return sorted(tl.read(path).stretches, key=lambda s: (s.day, s.start is None, s.start))


def was_active(stretch: tl.Stretch) -> str:
    """The name of the project that was active when the stretch came to the buffer, or ""."""
    match = _ACTIVE.match(stretch.note or "")
    return match.group(1) if match else ""


def move(buffer: Path, person: str, stretch: tl.Stretch, target: Path, *, language: str,
         to_person: Optional[str] = None) -> bool:
    """Move a stretch out of the buffer into target, as "korrigiert" (in target the person may
    have another name: to_person). Written there first, then taken out: a failure in between
    leaves it twice, never lost."""
    buffer, target = Path(buffer), Path(target)
    if not is_project(target) or target == buffer:
        return False
    source = tl.time_file(buffer, person)
    if stretch not in tl.read(source).stretches:
        return False
    moved = dataclasses.replace(stretch, kind="corrected", note=MOVED_NOTE)
    tl.add(target, to_person or person, moved, language=language, join=False)
    return tl.remove(source, stretch)
