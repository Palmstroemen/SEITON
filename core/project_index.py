# project_index.py - finding projects by name (the Headline's magnifier, 2026-12-13)
#
# Folders only, never files: the project folders (.seiton/Project.md) under every root below the
# home - the top projects one or two levels down, as ~/Dokumente or ~/Development/Tesserakt.
# Hidden folders, ballast (node_modules, virtual environments, build output) and SEITON's test
# playground are not searched. A walk over them takes a tenth of a second; it is kept a minute.

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional

from core.brand import META_DIR, NAME

# The test playground in the repository (SEITON_Test) is no one's work.
SKIP = {"node_modules", "__pycache__", "venv", "site-packages", "build", "dist", "target", f"{NAME}_Test"}
DEPTH = 8  # below a root
LIMIT = 12


def _is_project(folder: Path) -> bool:
    return (folder / META_DIR / "Project.md").is_file()


def _folders(path: Path) -> List[Path]:
    try:
        return sorted((Path(e.path) for e in os.scandir(path)
                       if e.is_dir(follow_symlinks=False) and not e.name.startswith(".")), key=lambda p: p.name)
    except OSError:
        return []


def search_roots(home: Path) -> List[Path]:
    """The top projects below the home: its folders that are projects, else theirs."""
    roots = []
    for child in _folders(Path(home)):
        if _is_project(child):
            roots.append(child)
        else:
            roots += [grandchild for grandchild in _folders(child) if _is_project(grandchild)]
    return sorted(roots, key=lambda p: str(p))


def projects_below(root: Path, depth: int = DEPTH) -> List[Path]:
    found = []
    stack = [(Path(root), 0)]
    while stack:
        folder, level = stack.pop()
        if _is_project(folder):
            found.append(folder)
        if level < depth:
            stack += [(child, level + 1) for child in _folders(folder) if child.name not in SKIP]
    return found


def ranked(projects: List[Path], query: str, *, home: Path, limit: int = LIMIT) -> List[Dict[str, str]]:
    """The projects whose name holds query: those beginning with it first, then those with a word
    beginning with it, then the rest; shallower ones first."""
    wanted = query.strip().lower()
    if not wanted:
        return []
    scored = []
    for path in projects:
        name = path.name.lower()
        if wanted not in name:
            continue
        words = name.replace("_", " ").replace("-", " ").split()
        rank = 0 if name.startswith(wanted) else 1 if any(w.startswith(wanted) for w in words) else 2
        scored.append((rank, len(path.parts), name, path))
    scored.sort(key=lambda item: item[:3])
    result = []
    for _rank, _depth, _name, path in scored[:limit]:
        try:
            way = str(path.parent.relative_to(home)).replace(os.sep, " › ")
        except ValueError:
            way = str(path.parent)
        result.append({"name": path.name, "path": str(path), "way": "" if way == "." else way})
    return result


class ProjectIndex:
    def __init__(self, home: Optional[Path] = None, max_age: float = 60.0,
                 now: Callable[[], float] = time.monotonic) -> None:
        self.home = Path(home) if home is not None else Path.home()
        self.max_age = max_age
        self.now = now
        self._read_at: Optional[float] = None
        self._projects: List[Path] = []

    def projects(self) -> List[Path]:
        if self._read_at is None or self.now() - self._read_at > self.max_age:
            self._projects = [p for root in search_roots(self.home) for p in projects_below(root)]
            self._read_at = self.now()
        return self._projects

    def search(self, query: str, limit: int = LIMIT) -> List[Dict[str, str]]:
        if not query.strip():
            return []
        return ranked(self.projects(), query, home=self.home, limit=limit)
