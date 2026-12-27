"""SEITON's programs as the package's entry points (setup.cfg, console_scripts;
docs/Designdokument.md, "Installation: where SEITON lives", stage 2).

Each runs its script as a script: with its folder first on the path and its own file as
argv[0], so it finds its neighbours (idle_report, instance, ...) and its files beside itself
as when it is started by path. CODE is the installed version's folder, or the repository in
the development mode (pip install -e).
"""

import runpy
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
if str(CODE) not in sys.path:
    sys.path.insert(0, str(CODE))
from core.brand import COMMAND  # noqa: E402

# program -> its script below CODE; the entry point's name is core.brand.file_name(program),
# the one command's COMMAND
SCRIPTS = {
    COMMAND: "cli/seiton.py",
    "headline": "apps/Headline/Headline.py",
    "time": "apps/Time/TimeScreen.py",
    "clock": "cli/seiton_clock.py",
    "postfix": "examples/PostFix/cli.py",
}


def run(program: str) -> None:
    script = CODE / SCRIPTS[program]
    sys.argv[0] = str(script)
    sys.path.insert(0, str(script.parent))
    if str(CODE) not in sys.path:
        sys.path.insert(1, str(CODE))
    runpy.run_path(str(script), run_name="__main__")


def seiton() -> None:
    run(COMMAND)


def headline() -> None:
    run("headline")


def time() -> None:
    run("time")


def clock() -> None:
    run("clock")


def postfix() -> None:
    run("postfix")
