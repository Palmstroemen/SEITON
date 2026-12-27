"""SEITON's programs as entry points (cli/entry.py; docs/Designdokument.md, "Installation:
where SEITON lives", stage 2): each runs its script as a script."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from cli import entry  # noqa: E402

REPO = Path(__file__).resolve().parents[2]


def test_every_entry_point_has_its_script():
    for program, script in entry.SCRIPTS.items():
        assert (REPO / script).is_file(), program
        assert callable(getattr(entry, program))


def test_the_entry_points_are_the_package_s(tmp_path):
    """setup.cfg names one entry point per program, each a function here."""
    import configparser
    cfg = configparser.ConfigParser()
    cfg.read(REPO / "setup.cfg")
    lines = [line.strip() for line in cfg["options.entry_points"]["console_scripts"].splitlines() if line.strip()]
    targets = dict(line.split(" = ") for line in lines)
    assert sorted(targets.values()) == sorted(f"cli.entry:{program}" for program in entry.SCRIPTS)
    from core.brand import file_name
    assert sorted(targets) == sorted(program if program == entry.COMMAND else file_name(program)
                                     for program in entry.SCRIPTS)


def test_a_program_runs_as_its_script(tmp_path, monkeypatch):
    """Its folder first on the path, its file as argv[0], __name__ "__main__": it finds its
    neighbours as when started by path."""
    (tmp_path / "apps" / "X").mkdir(parents=True)
    (tmp_path / "apps" / "X" / "neighbour.py").write_text("WHO = 'neighbour'\n")
    (tmp_path / "apps" / "X" / "X.py").write_text(
        "import sys, neighbour\n"
        "RESULT.update(name=__name__, argv0=sys.argv[0], path0=sys.path[0], who=neighbour.WHO)\n")
    result = {}
    monkeypatch.setattr(entry, "CODE", tmp_path)
    monkeypatch.setitem(entry.SCRIPTS, "x", "apps/X/X.py")
    monkeypatch.setattr(sys, "argv", ["/v/bin/seiton-x"])
    monkeypatch.setattr(sys, "path", list(sys.path))
    import builtins
    monkeypatch.setattr(builtins, "RESULT", result, raising=False)
    monkeypatch.delitem(sys.modules, "neighbour", raising=False)
    entry.run("x")
    assert result == {"name": "__main__", "argv0": str(tmp_path / "apps/X/X.py"),
                      "path0": str(tmp_path / "apps" / "X"), "who": "neighbour"}
