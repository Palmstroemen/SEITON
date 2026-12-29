"""The installed versions (docs/Designdokument.md, "Installation: where SEITON lives", stage 1):
installing copies a committed state below ~/.local/share/seiton/app/<version>/, the launchers
start it through the link current, the last three stay, --back goes to the one before,
--dev starts the repository. Every place lies in tmp_path; the repository is a small git
folder made here."""

import json
import dataclasses
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from installer import seiton_install as inst  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
REAL_BUILD = inst.pip_build  # before the guard (conftest.py) puts its stand-in in

FILES = {
    "cli/seiton.py": "print('seiton')\n", "cli/seiton_clock.py": "", "apps/Headline/Headline.py": "",
    "apps/Time/TimeScreen.py": "", "examples/PostFix/cli.py": "", "core/thing.py": "X = 1\n",
    "core/tests/test_thing.py": "", "apps/Headline/tests/test_x.py": "",
    "installer/requirements.txt": "", "installer/requirements-nodeps.txt": "",
    "installer/seiton-md.thumbnailer": (REPO / "installer" / "seiton-md.thumbnailer").read_text(),
    "installer/seiton-md-system.thumbnailer": "", "core/__init__.py": "", "core/brand.py": "",
    "core/thumbnailer/__init__.py": "",
    "scripts/seiton_md_thumbnailer.py": "", "templates/Firma/.gitkeep": "",
    "docs/Designdokument.md": "# doc\n", "assets/brand/seiton-icon.svg": "<svg/>",
    "assets/brand/seiton-scope.svg": "<svg/>", "assets/icons/emblems/emblem-seiton-x.svg": "<svg/>", "SEITON_Test/Projekte/a.md": "", "README.md": "",
    "cli/entry.py": "", "daemon/__init__.py": "",
    # what makes it a package (stage 2): the repository's own files
    **{name: (REPO / name).read_text() for name in inst.PACKAGE_FILES},
}


def _git(repo, *args, day="2026-12-27T10:00:00"):
    env = {**os.environ, "GIT_AUTHOR_DATE": day, "GIT_COMMITTER_DATE": day,
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True, env=env).stdout


def _commit(repo, message="c", day="2026-12-27T10:00:00"):
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message, day=day)
    return _git(repo, "rev-parse", "HEAD").strip()


@pytest.fixture
def repo(tmp_path):
    repo = tmp_path / "repo"
    for name, text in FILES.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text)
    _git(repo, "init", "-q")
    _commit(repo)
    return repo


@pytest.fixture
def places(tmp_path, repo):
    env = {"HOME": str(tmp_path / "home"), "XDG_DATA_HOME": str(tmp_path / "data"),
           "XDG_CONFIG_HOME": str(tmp_path / "config")}
    return dataclasses.replace(inst.Places.from_env(repo, env), system=tmp_path / "usr-local")


class Runner:
    def __init__(self):
        self.commands = []

    def __call__(self, command, quiet=False):
        self.commands.append([str(c) for c in command])
        if command[1:3] == ["-m", "venv"]:
            for name in ("python", "pip"):
                made = Path(command[-1]) / "bin" / name
                made.parent.mkdir(parents=True, exist_ok=True)
                made.write_text("")
        return 0


class FakePrograms(inst.Programs):
    def __init__(self, running=()):
        self.found = list(running)
        self.stopped, self.started = [], []

    def running(self):
        return self.found

    def stop(self, pid, wait=15.0):
        self.stopped.append(pid)
        return True

    def start(self, launcher, which):
        self.started.append(Path(launcher).name)


def _install(places, ask=lambda question: False, programs=None, **options):
    runner = Runner()
    inst.install(places, inst.Options(system_packages=False, **options), run=runner, ask=ask,
                 which=lambda name: None, programs=programs or FakePrograms())
    return runner


# --- laying a version down ------------------------------------------------------------------

def test_a_version_is_named_by_the_commit_s_day_and_id(repo):
    commit = _git(repo, "rev-parse", "HEAD").strip()
    version = inst.version_of(repo)
    assert version == inst.Version(name=f"2026-12-27-{commit[:7]}", commit=commit, dirty=False)


def test_a_tag_names_the_version(repo):
    _git(repo, "tag", "v0.1")
    assert inst.version_of(repo).name == "v0.1"


def test_uncommitted_changes_are_said_and_stay_behind(repo, places):
    (repo / "core" / "thing.py").write_text("X = 2  # not committed\n")
    (repo / "core" / "new.py").write_text("")
    version = inst.version_of(repo)
    assert version.dirty
    folder = inst.lay_down(places, version)
    assert (folder / "core" / "thing.py").read_text() == "X = 1\n"  # the commit, not the working tree
    assert not (folder / "core" / "new.py").exists()


def test_the_copy_holds_the_programs_without_tests_docs_and_test_data(repo, places):
    folder = inst.lay_down(places, inst.version_of(repo))
    assert folder.parent == places.versions
    for name in ("cli/seiton.py", "apps/Headline/Headline.py", "scripts/seiton_md_thumbnailer.py",
                 "installer/requirements.txt", "templates/Firma/.gitkeep"):
        assert (folder / name).is_file(), name
    for name in ("core/tests", "apps/Headline/tests", "docs", "SEITON_Test", "README.md", ".git"):
        assert not (folder / name).exists(), name
    told = json.loads((folder / inst.VERSION_FILE).read_text())
    assert told == {"version": folder.name, "commit": _git(repo, "rev-parse", "HEAD").strip()}


def test_the_same_commit_again_keeps_its_folder(repo, places):
    version = inst.version_of(repo)
    folder = inst.lay_down(places, version)
    (folder / "marker").write_text("")
    assert inst.lay_down(places, version) == folder and (folder / "marker").exists()


def test_a_half_copy_is_never_a_version(repo, places, monkeypatch):
    version = inst.version_of(repo)
    monkeypatch.setattr(inst.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1, b"", b"broken"))
    monkeypatch.setattr(inst, "git_output", lambda repo, *args: "cli\ncore")
    with pytest.raises(SystemExit):
        inst.lay_down(places, version, git=lambda repo, *args: "cli\ncore")
    assert not (places.versions / version.name).exists()
    assert not list(places.versions.glob(".*.new"))


def test_without_git_the_folder_is_copied(tmp_path):
    source = tmp_path / "download"
    for name, text in FILES.items():
        (source / name).parent.mkdir(parents=True, exist_ok=True)
        (source / name).write_text(text)
    places = inst.Places.from_env(source, {"HOME": str(tmp_path / "h"), "XDG_DATA_HOME": str(tmp_path / "d")})
    version = inst.version_of(source, git=lambda repo, *args: None)
    assert version.commit == "" and version.name.endswith("-unversioned")
    folder = inst.lay_down(places, version)
    assert (folder / "cli" / "seiton.py").is_file() and not (folder / "core" / "tests").exists()


# --- installing: the launchers go through current -------------------------------------------

def test_installing_puts_the_version_in_force_and_the_launchers_start_it(repo, places):
    runner = _install(places)
    name = inst.current_version(places)
    assert name == inst.version_of(repo).name
    assert (places.current / "cli" / "seiton.py").is_file()
    for launcher in ("seiton", "seiton-clock", "seiton-headline", "seiton-time", "seiton-postfix"):
        text = (places.bin / launcher).read_text()
        # the version's entry point, through the link: a switch needs no new launchers
        assert f'app="{places.current}"\n' in text and f'exec "$app/bin/{launcher}" "$@"' in text
        assert str(repo) not in text
    # the packages the version names, compiled once laid down
    requirements = [c for c in runner.commands if "-r" in c]
    assert all(str(places.versions / name / "installer") in c[-1] for c in requirements)
    assert any(c[1:4] == ["-m", "compileall", "-q"] and c[-1] == str(places.versions / name) for c in runner.commands)


def test_the_development_mode_starts_the_repository(repo, places):
    runner = _install(places, dev=True)
    assert f'exec "{places.venv / "bin" / "seiton"}" "$@"' in (places.bin / "seiton").read_text()
    assert inst.current_version(places) is None and not places.versions.exists()
    editable = [c for c in runner.commands if "--editable" in c]
    assert editable and editable[0][-1] == str(repo) and "--no-deps" in editable[0]


def test_an_update_keeps_three_versions_and_back_goes_to_the_one_before(repo, places):
    names = []
    for day in range(2, 7):  # X = 1 is the first commit
        (repo / "core" / "thing.py").write_text(f"X = {day}\n")
        _commit(repo, day=f"2026-12-2{day}T10:00:00")
        _install(places)
        names.append(inst.current_version(places))
    assert inst.history(places) == names[-3:]
    assert sorted(p.name for p in places.versions.iterdir() if not p.name.startswith(".")
                  and p.name not in (inst.CURRENT, inst.HISTORY)) == sorted(names[-3:])
    assert inst.back(places, ask=lambda q: False, which=lambda n: None, programs=FakePrograms()) == 0
    assert inst.current_version(places) == names[-2]
    assert (places.current / "core" / "thing.py").read_text() == "X = 5\n"


def test_a_launcher_starts_the_real_version_folder(repo, places):
    """Not the link: the running program then says which version it is (versions_in_use)."""
    _install(places)
    name = inst.current_version(places)
    entry = places.current / "bin" / "seiton-headline"
    entry.parent.mkdir(exist_ok=True)
    entry.write_text('#!/bin/sh\necho "$0|$1|$2"\n')
    entry.chmod(0o755)
    said = subprocess.run([str(places.bin / "seiton-headline"), "--panel", "a b"], capture_output=True, text=True)
    real = os.path.realpath(places.versions / name)
    assert said.stdout == f"{real}/bin/seiton-headline|--panel|a b\n" and said.returncode == 0


def _process(proc, pid, args, cwd="/"):
    (proc / str(pid)).mkdir(parents=True)
    (proc / str(pid) / "cmdline").write_bytes(b"\0".join(a.encode() for a in args) + b"\0")
    (proc / str(pid) / "cwd").symlink_to(cwd)


def test_a_version_a_program_runs_from_stays_until_it_ends(places, tmp_path):
    # 2026-12-29: the Headline ran since the login, three updates later its folder was gone
    # and light / dark had no effect: the colours were no longer there.
    for name in ("v1", "v2", "v3", "v4", "v5", "v6"):
        (places.versions / name).mkdir(parents=True)
        (places.versions / name / inst.VERSION_FILE).write_text("{}")
    (places.versions / inst.HISTORY).write_text("v1\nv2\nv3\nv4\nv5\nv6\n")
    places.current.symlink_to("v6")
    proc = tmp_path / "proc"
    _process(proc, 11, ["/v/bin/python", f"{places.versions}/v1/bin/seiton-headline"])
    _process(proc, 12, ["/v/bin/python", "-m", "daemon"], cwd=places.versions / "v2")
    _process(proc, 13, ["/usr/bin/less", "/elsewhere/v3/README.md"])
    assert inst.versions_in_use(places, proc) == {"v1", "v2"}
    inst.prune(places, proc)
    assert inst.history(places) == ["v1", "v2", "v4", "v5", "v6"]
    assert (places.versions / "v1").is_dir() and not (places.versions / "v3").exists()
    inst.prune(places, tmp_path / "no-proc")  # both ended
    assert inst.history(places) == ["v4", "v5", "v6"] and not (places.versions / "v1").exists()


def test_back_without_an_earlier_version(repo, places):
    _install(places)
    assert inst.back(places, ask=lambda q: False, which=lambda n: None, programs=FakePrograms()) == 1


def test_back_leaves_the_development_mode(repo, places):
    _install(places)
    (repo / "core" / "thing.py").write_text("X = 9\n")
    _commit(repo, day="2026-12-28T10:00:00")
    _install(places)
    _install(places, dev=True)
    places.site_packages.mkdir(parents=True, exist_ok=True)
    (places.site_packages / "__editable__.seiton-0.2.0.pth").write_text("")  # what pip install -e left
    runner = Runner()
    inst.back(places, ask=lambda q: False, which=lambda n: None, programs=FakePrograms(), run=runner)
    assert f'app="{places.current}"\n' in (places.bin / "seiton").read_text()
    assert any(c[1:5] == ["-m", "pip", "uninstall", "--quiet"] for c in runner.commands)
    assert (places.site_packages / inst.VERSION_PATH).read_text() == f"{places.current}\n"


def test_the_switch_is_one_step(repo, places):
    """current is swapped in by a rename: a program started meanwhile sees one version whole."""
    _install(places)
    assert places.current.is_symlink() and not os.path.isabs(os.readlink(places.current))
    assert not list(places.versions.glob(".current.new"))


def test_uninstalling_takes_the_versions(repo, places):
    _install(places)
    inst.uninstall(places, run=Runner(), which=lambda name: None)
    assert not places.versions.exists()


# --- stage 2: the version is SEITON's package -----------------------------------------------

def test_a_version_is_the_package_built_by_pip(repo, places):
    """The real build (pip install --target, with this python): the modules and everything
    MANIFEST.in carries, the entry points in bin, without tests, docs and test data."""
    version = inst.version_of(repo)
    folder = inst.lay_down(places, version, build=lambda python, source, target:
                           REAL_BUILD(Path(sys.executable), source, target))
    for point in inst.ENTRY_POINTS.values():
        script = folder / "bin" / point
        assert script.is_file() and "from cli.entry import" in script.read_text()
    for name in ("cli/seiton.py", "apps/Headline/Headline.py", "templates/Firma/.gitkeep",
                 "assets/brand/seiton-icon.svg", "installer/requirements.txt"):
        assert (folder / name).is_file(), name
    assert not list(folder.rglob("tests")) and not (folder / "docs").exists()
    assert not (folder / "SEITON_Test").exists()
    assert not list(places.versions.glob(".*.source"))  # the build's scratch is gone


def test_the_repository_s_files_all_go_into_the_package():
    """Every file of the parts as git has it, nothing left behind by MANIFEST.in."""
    places = inst.Places(repo=REPO, home=Path("/nonexistent"), data=Path("/nonexistent"), config=Path("/nonexistent"))
    files = (inst.git_output(REPO, "ls-files", "--", *inst.APP_PARTS) or "").splitlines()
    wanted = {name for name in files if not inst._left_behind(name)}
    import tempfile
    with tempfile.TemporaryDirectory() as scratch:
        source, target = Path(scratch) / "source", Path(scratch) / "target"
        source.mkdir()
        for name in [*wanted, *inst.PACKAGE_FILES]:
            if (REPO / name).is_file():
                (source / name).parent.mkdir(parents=True, exist_ok=True)
                (source / name).write_bytes((REPO / name).read_bytes())
        REAL_BUILD(Path(sys.executable), source, target)
        built = {str(path.relative_to(target)) for path in target.rglob("*") if path.is_file()
                 and "__pycache__" not in path.parts and path.parts[len(target.parts)] != "bin"
                 and not path.parts[len(target.parts)].endswith(".dist-info")}
    present = {name for name in wanted if (REPO / name).is_file()}
    assert present - built == set()


def test_a_commit_without_the_package_files_is_no_version(repo, places):
    for name in inst.PACKAGE_FILES:
        (repo / name).unlink()
    _commit(repo, day="2026-12-28T10:00:00")
    with pytest.raises(SystemExit, match="no package yet"):
        inst.lay_down(places, inst.version_of(repo))
    assert not [p for p in places.versions.iterdir() if p.name.startswith(".")]


def test_the_version_in_force_is_on_the_venv_s_path(repo, places):
    """A path file puts app/current on the venv's path: the entry points import cli.entry from
    the version in force, and a switch of current switches them too."""
    _install(places)
    assert (places.site_packages / inst.VERSION_PATH).read_text() == f"{places.current}\n"


def test_the_development_mode_takes_the_version_off_the_path_first(repo, places):
    """Else pip install -e would take the installed version for the one to replace."""
    _install(places)
    seen = []

    class Watching(Runner):
        def __call__(self, command, quiet=False):
            if "--editable" in command:
                seen.append((places.site_packages / inst.VERSION_PATH).exists())
            return super().__call__(command, quiet)

    inst.install(places, inst.Options(system_packages=False, dev=True), run=Watching(), ask=lambda q: False,
                 which=lambda name: None, programs=FakePrograms())
    assert seen == [False]


def test_a_version_after_the_development_mode_uninstalls_the_editable_repository_first(repo, places):
    places.site_packages.mkdir(parents=True)
    (places.site_packages / "__editable__.seiton-0.2.0.pth").write_text("")
    (places.site_packages / inst.VERSION_PATH).write_text("stale\n")
    seen = []

    class Watching(Runner):
        def __call__(self, command, quiet=False):
            if "uninstall" in command:
                seen.append((places.site_packages / inst.VERSION_PATH).exists())
            return super().__call__(command, quiet)

    inst.install(places, inst.Options(system_packages=False), run=Watching(), ask=lambda q: False,
                 which=lambda name: None, programs=FakePrograms())
    assert seen == [False]  # without the path file pip sees only the editable repository
    assert (places.site_packages / inst.VERSION_PATH).read_text() == f"{places.current}\n"


def test_the_venv_gets_a_setuptools_for_the_development_mode(repo, places):
    runner = _install(places)
    assert any(c[1:4] == ["-m", "pip", "install"] and "setuptools>=70.1" in c for c in runner.commands)


# --- the programs that still run the old version --------------------------------------------

def test_after_an_update_the_running_programs_are_said_and_restarted_only_when_asked(repo, places, capsys):
    _install(places)
    (repo / "core" / "thing.py").write_text("X = 7\n")
    _commit(repo, day="2026-12-28T10:00:00")
    programs = FakePrograms(running=[(11, "headline"), (12, "clock"), (13, "seiton")])
    _install(places, programs=programs)
    out = capsys.readouterr().out
    assert "clock, headline, seiton" in out and "Close and open again: seiton" in out
    assert programs.stopped == [] and programs.started == []  # not asked yes: nothing restarted

    (repo / "core" / "thing.py").write_text("X = 8\n")
    _commit(repo, day="2026-12-29T10:00:00")
    programs = FakePrograms(running=[(11, "headline"), (12, "clock"), (13, "seiton")])
    _install(places, ask=lambda question: "Restart" in question, programs=programs)
    assert programs.stopped == [12, 11]  # the clock first: it writes its running stretch
    assert programs.started == ["seiton-clock", "seiton-headline"]  # Scope is not touched


def test_the_same_version_again_restarts_nothing(repo, places):
    _install(places)
    programs = FakePrograms(running=[(12, "clock")])
    _install(places, ask=lambda question: True, programs=programs)
    assert programs.stopped == []


def test_the_running_programs_are_found_by_their_script(tmp_path):
    proc = tmp_path / "proc"
    for pid, args in ((101, ["/v/bin/python", "/x/app/current/cli/seiton_clock.py"]),
                      (102, ["/v/bin/python", "/r/apps/Headline/Headline.py", "--panel"]),
                      (103, ["/usr/bin/bash", "/r/cli/seiton.py"]), (104, ["/v/bin/python", "/r/other.py"])):
        (proc / str(pid)).mkdir(parents=True)
        (proc / str(pid) / "cmdline").write_bytes(b"\0".join(a.encode() for a in args) + b"\0")
    assert sorted(inst.find_programs(proc)) == [(101, "clock"), (102, "headline")]


def test_the_running_programs_are_found_by_their_entry_point(tmp_path):
    """Started through a launcher (stage 2): python runs app/<version>/bin/<entry point>."""
    proc = tmp_path / "proc"
    for pid, args in ((201, ["/v/bin/python", "/d/seiton/app/current/bin/seiton-clock"]),
                      (202, ["/v/bin/python3", "/d/seiton/venv/bin/seiton-headline", "--panel"]),
                      (203, ["/v/bin/python", "/d/seiton/app/current/bin/seiton"]),
                      (204, ["/v/bin/python", "/elsewhere/seiton-clock"])):
        (proc / str(pid)).mkdir(parents=True)
        (proc / str(pid) / "cmdline").write_bytes(b"\0".join(a.encode() for a in args) + b"\0")
    assert sorted(inst.find_programs(proc)) == [(201, "clock"), (202, "headline"), (203, "seiton")]
