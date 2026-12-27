"""The installed versions (docs/Designdokument.md, "Installation: where SEITON lives", stage 1):
installing copies a committed state below ~/.local/share/seiton/app/<version>/, the launchers
start it through the link current, the last three stay, --back goes to the one before,
--dev starts the repository. Every place lies in tmp_path; the repository is a small git
folder made here."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from installer import seiton_install as inst  # noqa: E402

FILES = {
    "cli/seiton.py": "print('seiton')\n", "cli/seiton_clock.py": "", "apps/Headline/Headline.py": "",
    "apps/Time/TimeScreen.py": "", "examples/PostFix/cli.py": "", "core/thing.py": "X = 1\n",
    "core/tests/test_thing.py": "", "apps/Headline/tests/test_x.py": "",
    "installer/requirements.txt": "", "installer/requirements-nodeps.txt": "",
    "scripts/seiton_md_thumbnailer.py": "", "templates/Firma/.gitkeep": "",
    "docs/Designdokument.md": "# doc\n", "assets/brand/seiton-icon.svg": "<svg/>",
    "assets/brand/seiton-scope.svg": "<svg/>", "assets/icons/emblems/emblem-seiton-x.svg": "<svg/>", "SEITON_Test/Projekte/a.md": "", "README.md": "",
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
    return inst.Places.from_env(repo, env)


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
    for launcher, script in (("seiton", "cli/seiton.py"), ("seiton-clock", "cli/seiton_clock.py"),
                             ("seiton-headline", "apps/Headline/Headline.py")):
        text = (places.bin / launcher).read_text()
        assert f'"{places.current / script}"' in text  # through the link: a switch needs no new launchers
        assert str(repo) not in text
    # the packages the version names, compiled once laid down
    requirements = [c for c in runner.commands if "-r" in c]
    assert all(str(places.versions / name / "installer") in c[-1] for c in requirements)
    assert any(c[1:4] == ["-m", "compileall", "-q"] and c[-1] == str(places.versions / name) for c in runner.commands)


def test_the_development_mode_starts_the_repository(repo, places):
    _install(places, dev=True)
    assert str(repo / "cli" / "seiton.py") in (places.bin / "seiton").read_text()
    assert inst.current_version(places) is None and not places.versions.exists()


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


def test_back_without_an_earlier_version(repo, places):
    _install(places)
    assert inst.back(places, ask=lambda q: False, which=lambda n: None, programs=FakePrograms()) == 1


def test_back_leaves_the_development_mode(repo, places):
    _install(places)
    (repo / "core" / "thing.py").write_text("X = 9\n")
    _commit(repo, day="2026-12-28T10:00:00")
    _install(places)
    _install(places, dev=True)
    inst.back(places, ask=lambda q: False, which=lambda n: None, programs=FakePrograms())
    assert f'"{places.current / "cli" / "seiton.py"}"' in (places.bin / "seiton").read_text()


def test_the_switch_is_one_step(repo, places):
    """current is swapped in by a rename: a program started meanwhile sees one version whole."""
    _install(places)
    assert places.current.is_symlink() and not os.path.isabs(os.readlink(places.current))
    assert not list(places.versions.glob(".current.new"))


def test_uninstalling_takes_the_versions(repo, places):
    _install(places)
    inst.uninstall(places, run=Runner(), which=lambda name: None)
    assert not places.versions.exists()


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
