"""The properties dialog: facts from the file system (core.entry_properties) and what SEITON
adds (ScopeApi.entry_properties), Linux rights changed by the owner (ScopeApi.set_linux_mode)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from core import entry_properties as ep
from core.acl import ACLAuthorizer, ACLPolicy, PermissionRule
from core.acl_enforcement import ACLEnforcementService
from core.brand import META_DIR, env_name
from core.scope_api import ScopeApi


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for key in ("TEMPLATES_DIR", "ACL_MODE", "ACL_USER", "ACL_BACKEND", "ACL_AUDIT"):
        monkeypatch.delenv(env_name(key), raising=False)


MOUNTS = (
    "22 1 8:2 / / rw,relatime shared:1 - ext4 /dev/sda2 rw\n"
    "90 22 8:17 / /media/oliver/USB\\040STICK rw,nosuid shared:50 - vfat /dev/sdb1 rw,uid=1000\n"
    "91 22 0:50 / /mnt/share rw shared:51 - cifs //nas/share rw\n"
)


def _no_helpers(args):
    return ""


# --- the drive ----------------------------------------------------------------------------

def test_mount_type_takes_the_deepest_mount():
    assert ep.mount_type(Path("/home/x/a.md"), MOUNTS) == "ext4"
    assert ep.mount_type(Path("/media/oliver/USB STICK/a.md"), MOUNTS) == "vfat"
    assert ep.mount_type(Path("/mnt/share"), MOUNTS) == "cifs"
    assert ep.mount_type(Path("/mnt/shared/x"), MOUNTS) == "ext4"


def test_fat_and_network_shares_have_no_linux_rights():
    assert ep.has_linux_rights("ext4")
    assert ep.has_linux_rights("btrfs")
    for kind in ("vfat", "exfat", "ntfs3", "fuseblk", "cifs"):
        assert not ep.has_linux_rights(kind)


def test_mode_text():
    assert ep.mode_text(0o100754) == "rwxr-xr--"
    assert ep.mode_text(0o40700) == "rwx------"


# --- the default program --------------------------------------------------------------------

def test_default_app_reads_the_name_of_its_desktop_file(tmp_path):
    apps = tmp_path / "applications"
    apps.mkdir()
    (apps / "org.example.Writer.desktop").write_text(
        "[Desktop Entry]\nName=Writer\nExec=writer %f\n", encoding="utf-8")

    def run(args):
        return "org.example.Writer.desktop" if args[:3] == ["xdg-mime", "query", "default"] else ""

    assert ep.default_app("text/markdown", run, [tmp_path]) == {
        "id": "org.example.Writer.desktop", "name": "Writer"}
    assert ep.default_app("text/markdown", _no_helpers, [tmp_path]) == {"id": "", "name": ""}


# --- the facts ---------------------------------------------------------------------------

def test_facts_of_a_file(tmp_path):
    note = tmp_path / "Notiz.md"
    note.write_text("12345", encoding="utf-8")
    os.chmod(note, 0o640)

    facts = ep.facts(note, _no_helpers, MOUNTS)

    assert facts["name"] == "Notiz.md"
    assert facts["location"] == str(tmp_path)
    assert facts["isDir"] is False
    assert facts["size"] == 5
    assert facts["mime"] == "text/markdown"
    assert facts["modeText"] == "rw-r-----"
    assert facts["mode"] == 0o640
    assert facts["isOwner"] is True
    assert facts["linuxRights"] is True
    assert facts["created"] == ""  # stat could not say (no helper here)
    assert facts["modified"]


def test_facts_of_a_link_do_not_follow_it(tmp_path):
    (tmp_path / "real").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "real")

    facts = ep.facts(tmp_path / "link", _no_helpers, MOUNTS)

    assert facts["isLink"] is True
    assert facts["isDir"] is False
    assert facts["linkTarget"] == str(tmp_path / "real")


def test_created_from_stat(tmp_path):
    assert ep.created(tmp_path, lambda args: "1700000000").startswith("2023-11-")
    assert ep.created(tmp_path, lambda args: "0") == ""


# --- what SEITON adds --------------------------------------------------------------------

def _project(tmp_path: Path, acls: str = None) -> Path:
    root = tmp_path / "Garten"
    (root / META_DIR).mkdir(parents=True)
    (root / META_DIR / "Project.md").write_text("# SEITON Project\n")
    (root / "finanz").mkdir()
    (root / "finanz" / "Rechnung.md").write_text("x")
    if acls is not None:
        (root / META_DIR / "ACLs.md").write_text(acls)
    return root


def test_properties_name_the_project_and_its_tags(tmp_path):
    root = _project(tmp_path)
    api = ScopeApi(str(root))
    api.set_folder_tags(str(root / "finanz"), ["Steuer"])

    props = api.entry_properties(str(root / "finanz"))

    assert props["ok"] is True
    assert props["isDir"] is True
    assert props["project"] == {"root": str(root), "name": "Garten"}
    assert props["tags"] == ["Steuer"]
    assert props["acl"] == {"hasAcls": False}


def test_properties_outside_a_project(tmp_path):
    loose = tmp_path / "lose.txt"
    loose.write_text("x")

    props = ScopeApi(str(tmp_path)).entry_properties(str(loose))

    assert props["ok"] is True
    assert props["project"] is None
    assert props["tags"] == []


def test_properties_say_who_may_do_what(tmp_path):
    root = _project(tmp_path, "# Permissions\n\n## Buchhalter\n- /finanz/: read, write\n\n"
                              "# Users\nBertha: Buchhalter\n")
    api = ScopeApi(str(root))

    acl = api.entry_properties(str(root / "finanz" / "Rechnung.md"))["acl"]

    assert acl["hasAcls"] is True
    names = {(p["name"], p["kind"]): p["rights"] for p in acl["principals"]}
    assert names[("Buchhalter", "role")] == ["read", "write"]
    assert names[("Bertha", "user")] == ["read", "write"]
    keys = {p["key"] for p in acl["principals"]}
    assert "buchhalter" in keys and "bertha" in keys
    assert "mine" in acl and "canEdit" in acl


def test_properties_are_refused_where_the_folder_may_not_be_read(tmp_path):
    root = tmp_path / "lab"
    (root / "HR").mkdir(parents=True)
    (root / "HR" / "a.md").write_text("x")
    policy = ACLPolicy(roles={"finance"},
                       permissions={"finance": [PermissionRule(path="/Finanz/**", rights={"read"})]},
                       users={"bertha": {"finance"}})
    api = ScopeApi(str(root))
    api.set_acl_enforcement(ACLEnforcementService(ACLAuthorizer(policy, backend="legacy"), mode="enforce"),
                            user="bertha")

    assert api.entry_properties(str(root / "HR" / "a.md")) == {"ok": False, "reason": "permission"}


def test_properties_of_something_missing(tmp_path):
    assert ScopeApi(str(tmp_path)).entry_properties(str(tmp_path / "nope")) == {
        "ok": False, "reason": "missing"}


# --- changing the Linux rights -------------------------------------------------------------

def test_the_owner_changes_the_linux_rights(tmp_path):
    note = tmp_path / "a.md"
    note.write_text("x")
    os.chmod(note, 0o600)

    done = ScopeApi(str(tmp_path)).set_linux_mode(str(note), 0o644)

    assert done == {"ok": True, "reason": "", "mode": 0o644, "modeText": "rw-r--r--"}
    assert (note.stat().st_mode & 0o777) == 0o644


def test_only_the_nine_bits_change(tmp_path):
    folder = tmp_path / "shared"
    folder.mkdir()
    os.chmod(folder, 0o2770)  # setgid stays

    ScopeApi(str(tmp_path)).set_linux_mode(str(folder), 0o750)

    assert (folder.stat().st_mode & 0o7777) == 0o2750


def test_not_the_owner_changes_nothing(tmp_path, monkeypatch):
    note = tmp_path / "a.md"
    note.write_text("x")
    os.chmod(note, 0o600)
    monkeypatch.setattr(os, "getuid", lambda: note.stat().st_uid + 1)

    assert ScopeApi(str(tmp_path)).set_linux_mode(str(note), 0o644)["reason"] == "not_owner"
    assert (note.stat().st_mode & 0o777) == 0o600


def test_a_drive_without_linux_rights_changes_nothing(tmp_path, monkeypatch):
    note = tmp_path / "a.md"
    note.write_text("x")
    os.chmod(note, 0o600)
    monkeypatch.setattr(ep, "mount_type", lambda path, mountinfo=None: "vfat")

    assert ScopeApi(str(tmp_path)).set_linux_mode(str(note), 0o644)["reason"] == "no_linux_rights"
    assert ScopeApi(str(tmp_path)).entry_properties(str(note))["linuxRights"] is False
    assert (note.stat().st_mode & 0o777) == 0o600


def test_the_acls_must_allow_writing(tmp_path):
    root = tmp_path / "lab"
    (root / "Finanz").mkdir(parents=True)
    note = root / "Finanz" / "a.md"
    note.write_text("x")
    os.chmod(note, 0o600)
    policy = ACLPolicy(roles={"finance"},
                       permissions={"finance": [PermissionRule(path="/Finanz/**", rights={"read"})]},
                       users={"bertha": {"finance"}})
    api = ScopeApi(str(root))
    api.set_acl_enforcement(ACLEnforcementService(ACLAuthorizer(policy, backend="legacy"), mode="enforce"),
                            user="bertha")

    assert api.set_linux_mode(str(note), 0o644)["reason"] == "permission"
    assert (note.stat().st_mode & 0o777) == 0o600


def test_folder_contents_counts_files_folders_and_bytes(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "b").mkdir()
    (tmp_path / "a" / "x.md").write_text("123")
    (tmp_path / "a" / "b" / "y.md").write_text("4567")
    (tmp_path / "a" / "link").symlink_to(tmp_path / "a" / "b")

    assert ep.folder_contents(tmp_path / "a") == {"bytes": 7, "files": 3, "folders": 1, "complete": True}


def test_folder_contents_can_be_stopped(tmp_path):
    for i in range(600):
        (tmp_path / f"{i}.txt").write_text("x")

    found = ep.folder_contents(tmp_path, lambda: False)

    assert found["complete"] is False
    assert found["files"] < 600


# --- programs ------------------------------------------------------------------------------

def _apps(tmp_path, monkeypatch):
    data = tmp_path / "data"
    (data / "applications").mkdir(parents=True)
    (data / "applications" / "writer.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=Writer\nExec=writer %f\nMimeType=text/markdown;\n")
    monkeypatch.setenv("XDG_DATA_HOME", str(data))
    monkeypatch.setenv("XDG_DATA_DIRS", str(tmp_path / "none"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_CONFIG_DIRS", str(tmp_path / "none"))
    # without the system's mime database xdg-mime cannot tell; the kind is not the point here
    monkeypatch.setattr(ep, "mime_type", lambda path, run=None: "text/markdown")


def test_open_with_a_program_runs_its_exec_line(tmp_path, monkeypatch):
    _apps(tmp_path, monkeypatch)
    note = tmp_path / "a.md"
    note.write_text("x")
    started = []
    monkeypatch.setattr(ScopeApi, "_spawn", staticmethod(started.append))

    api = ScopeApi(str(tmp_path))
    assert api.open_with_app(str(note), "writer.desktop") == {"ok": True, "reason": ""}
    assert started == [["writer", str(note)]]
    assert api.open_with_app(str(note), "nope.desktop")["reason"] == "unknown"


def test_open_with_needs_the_right_to_read(tmp_path, monkeypatch):
    _apps(tmp_path, monkeypatch)
    root = tmp_path / "lab"
    (root / "HR").mkdir(parents=True)
    note = root / "HR" / "a.md"
    note.write_text("x")
    started = []
    monkeypatch.setattr(ScopeApi, "_spawn", staticmethod(started.append))
    policy = ACLPolicy(roles={"finance"},
                       permissions={"finance": [PermissionRule(path="/Finanz/**", rights={"read"})]},
                       users={"bertha": {"finance"}})
    api = ScopeApi(str(root))
    api.set_acl_enforcement(ACLEnforcementService(ACLAuthorizer(policy, backend="legacy"), mode="enforce"),
                            user="bertha")

    assert api.open_with_app(str(note), "writer.desktop")["reason"] == "permission"
    assert started == []


def test_programs_for_a_file_and_setting_the_default(tmp_path, monkeypatch):
    _apps(tmp_path, monkeypatch)
    note = tmp_path / "a.md"
    note.write_text("x")
    asked = []
    monkeypatch.setattr("core.mime_apps.set_default", lambda mime, app: asked.append((mime, app)) or True)

    api = ScopeApi(str(tmp_path))
    found = api.apps_for_entry(str(note))
    assert found["mime"] == "text/markdown"
    assert [a["id"] for a in found["apps"]] == ["writer.desktop"]
    assert api.set_default_app(str(note), "writer.desktop") == {"ok": True, "reason": "", "mime": "text/markdown"}
    assert asked == [("text/markdown", "writer.desktop")]
    assert api.set_default_app(str(note), "nope.desktop")["reason"] == "unknown"
