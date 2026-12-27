"""Which SEITON runs (docs/Designdokument.md, "Installation: where SEITON lives"): an installed
version, laid down by the installer below ~/.local/share/seiton/app/<version>/ with its
.seiton-version beside the code, or the repository itself (the development mode)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Union

from core.brand import META_DIR

CODE = Path(__file__).resolve().parents[1]  # resolved: through the link current to the version
VERSION_FILE = f"{META_DIR}-version"  # beside a version's code: its name and commit


def describe(code: Union[str, Path] = CODE) -> Dict[str, str]:
    """{"mode": "installed" or "development", "version": its name ("" in the development mode),
    "commit": the commit it was laid down from}."""
    try:
        told = json.loads((Path(code) / VERSION_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"mode": "development", "version": "", "commit": ""}
    return {"mode": "installed", "version": str(told.get("version", "")), "commit": str(told.get("commit", ""))}
