"""ScopeApi.acl_summary: the ACL filter panel's data for a listed folder."""

from pathlib import Path

import pytest

from core.scope_api import ScopeApi
from core.brand import META_DIR, env_name


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for key in (env_name("TEMPLATES_DIR"), env_name("ACL_MODE"), env_name("ACL_USER"), env_name("ACL_BACKEND"), env_name("ACL_AUDIT")):
        monkeypatch.delenv(key, raising=False)


def _project(tmp_path: Path, acls: str = None) -> Path:
    root = tmp_path / "Project"
    (root / META_DIR).mkdir(parents=True)
    (root / META_DIR / "Project.md").write_text("# MyOS Project\n")
    (root / META_DIR / "Templates.md").write_text("# Templates\nStandard\n")
    (root / META_DIR / "Templates" / "Standard" / "finanz").mkdir(parents=True)
    (root / "finanz").mkdir()
    (root / "privat").mkdir()
    if acls is not None:
        (root / META_DIR / "ACLs.md").write_text(acls)
    return root


def test_no_acls_file_means_no_panel(tmp_path):
    root = _project(tmp_path)
    api = ScopeApi(str(root))

    assert api.acl_summary(str(root), [str(root / "finanz")]) == {"hasAcls": False}


def test_summary_for_listing(tmp_path):
    root = _project(tmp_path, "# Permissions\n\n## Buchhalter\n- /finanz/: read, write\n\n# Users\nBertha: Buchhalter\n")
    api = ScopeApi(str(root))
    entries = [str(root / "finanz"), str(root / "privat")]

    summary = api.acl_summary(str(root), entries)

    assert summary["hasAcls"] is True
    assert summary["path"] == str(root.resolve())
    assert {p["id"] for p in summary["principals"] if p["section"] == "exception"} >= {"role:buchhalter", "user:bertha"}
    assert "user:bertha" in summary["access"][str(root / "finanz")]
    assert summary["access"][str(root / "privat")] == []


def test_enforced_user_who_may_not_read_acls_sees_no_panel(tmp_path, monkeypatch):
    root = _project(tmp_path, (
        "# Permissions\n\n"
        "## Admin\n- /*: read, write\n\n"
        "## Buchhalter\n- /finanz/: read, write\n\n"
        "# Users\nAnna: Admin\nBertha: Buchhalter\n"
    ))
    monkeypatch.setenv(env_name("ACL_MODE"), "enforce")
    monkeypatch.setenv(env_name("ACL_BACKEND"), "legacy")

    monkeypatch.setenv(env_name("ACL_USER"), "bertha")
    assert ScopeApi(str(root)).acl_summary(str(root / "finanz"), []) == {"hasAcls": False}

    monkeypatch.setenv(env_name("ACL_USER"), "anna")
    assert ScopeApi(str(root)).acl_summary(str(root / "finanz"), [])["hasAcls"] is True


ADMIN_ACLS = (
    "# Permissions\n\n"
    f"## Admin\n- /*: read, write, execute\n- /{META_DIR}/ACLs.md: read, write, change\n\n"
    "## Buchhalter\n- /finanz/: read, write\n\n"
    "# Users\nAnna: Admin\nBertha: Buchhalter\n"
)


def test_summary_says_whether_the_user_may_edit(tmp_path, monkeypatch):
    root = _project(tmp_path, ADMIN_ACLS)

    monkeypatch.setenv(env_name("ACL_USER"), "anna")
    assert ScopeApi(str(root)).acl_summary(str(root), [])["canEdit"] is True
    monkeypatch.setenv(env_name("ACL_USER"), "bertha")
    assert ScopeApi(str(root)).acl_summary(str(root), [])["canEdit"] is False


def test_set_role_rights_through_the_api(tmp_path, monkeypatch):
    root = _project(tmp_path, ADMIN_ACLS)
    monkeypatch.setenv(env_name("ACL_USER"), "anna")
    api = ScopeApi(str(root))

    result = api.acl_set_role_rights(str(root / "privat"), "Buchhalter", ["read"])

    assert result == {"ok": True, "reason": ""}
    assert "- /privat/: read\n" in (root / META_DIR / "ACLs.md").read_text()
    access = api.acl_summary(str(root), [str(root / "privat")])["access"]
    assert "role:buchhalter" in access[str(root / "privat")]

    assert api.acl_set_role_rights(str(root / "privat"), "Buchhalter", None)["ok"] is True
    assert (root / META_DIR / "ACLs.md").read_text() == ADMIN_ACLS


def test_set_role_rights_refused_without_change_right(tmp_path, monkeypatch):
    root = _project(tmp_path, ADMIN_ACLS)
    monkeypatch.setenv(env_name("ACL_USER"), "bertha")

    result = ScopeApi(str(root)).acl_set_role_rights(str(root / "privat"), "Buchhalter", ["read"])

    assert result == {"ok": False, "reason": "permission"}
    assert (root / META_DIR / "ACLs.md").read_text() == ADMIN_ACLS


@pytest.mark.parametrize("mode", ["enforce", "enforced"])
def test_enforcement_follows_an_edit_at_once(tmp_path, monkeypatch, mode):
    # "enforced" (a typo) enforces as well (core.acl_enforcement.configured_mode); after an edit
    # the service was not rebuilt for it (PostFix re-check, 2026-11-20).
    root = _project(tmp_path, ADMIN_ACLS)
    monkeypatch.setenv(env_name("ACL_MODE"), mode)
    monkeypatch.setenv(env_name("ACL_BACKEND"), "legacy")
    monkeypatch.setenv(env_name("ACL_USER"), "anna")
    api = ScopeApi(str(root))
    assert api._acl_probe("read", root / "privat").allowed is True

    before = api._acl_enforcement
    api.acl_set_role_rights(str(root / "privat"), "Admin", [])

    assert api._acl_probe("read", root / "privat").allowed is False
    assert api._acl_enforcement is not before  # rebuilt from the environment, also for a typo


def test_has_own_rule(tmp_path, monkeypatch):
    root = _project(tmp_path, ADMIN_ACLS)
    monkeypatch.setenv(env_name("ACL_USER"), "anna")
    api = ScopeApi(str(root))

    assert api.acl_has_own_rule(str(root / "finanz"), "Buchhalter") is True
    assert api.acl_has_own_rule(str(root / "privat"), "Buchhalter") is False


def test_user_groups_with_their_rights_here(tmp_path, monkeypatch):
    root = _project(tmp_path, ADMIN_ACLS)
    monkeypatch.setenv(env_name("ACL_USER"), "anna")

    result = ScopeApi(str(root)).acl_user_groups(str(root / "finanz"), "bertha")

    assert result["name"] == "Bertha"
    groups = {g["key"]: g for g in result["groups"]}
    assert set(groups) == {"admin", "buchhalter", "finanz"}
    assert groups["buchhalter"] == {"key": "buchhalter", "name": "Buchhalter", "member": True, "rights": ["read", "write"]}
    assert groups["admin"]["member"] is False
    assert groups["admin"]["rights"] == ["read", "write", "execute"]
    assert [g["name"] for g in result["groups"]] == ["Admin", "Buchhalter", "finanz"]


def test_set_user_groups(tmp_path, monkeypatch):
    root = _project(tmp_path, ADMIN_ACLS)
    monkeypatch.setenv(env_name("ACL_USER"), "anna")
    api = ScopeApi(str(root))

    assert api.acl_set_user_groups(str(root / "finanz"), "bertha", ["buchhalter", "admin"]) == {"ok": True, "reason": ""}
    assert "Bertha: Buchhalter, Admin\n" in (root / META_DIR / "ACLs.md").read_text()

    monkeypatch.setenv(env_name("ACL_USER"), "bertha")
    assert ScopeApi(str(root)).acl_set_user_groups(str(root), "bertha", [])["reason"] == "lockout"
    monkeypatch.setenv(env_name("ACL_USER"), "karl")
    assert ScopeApi(str(root)).acl_set_user_groups(str(root), "bertha", []) == {"ok": False, "reason": "permission"}


def test_group_choices_for_a_new_person(tmp_path, monkeypatch):
    root = _project(tmp_path, ADMIN_ACLS)
    monkeypatch.setenv(env_name("ACL_USER"), "anna")

    result = ScopeApi(str(root)).acl_group_choices(str(root / "finanz"))

    assert [g["name"] for g in result["groups"]] == ["Admin", "Buchhalter", "finanz"]
    assert not any(g["member"] for g in result["groups"])
    assert result["groups"][1]["rights"] == ["read", "write"]


def test_add_user(tmp_path, monkeypatch):
    root = _project(tmp_path, ADMIN_ACLS)
    monkeypatch.setenv(env_name("ACL_USER"), "anna")
    api = ScopeApi(str(root))

    assert api.acl_add_user(str(root / "finanz"), "Clara Berg", ["buchhalter"]) == {"ok": True, "reason": ""}
    assert "Clara Berg: Buchhalter\n" in (root / META_DIR / "ACLs.md").read_text()
    assert api.acl_add_user(str(root), "clara berg", ["admin"])["reason"] == "exists"
    assert api.acl_add_user(str(root), "a:b", ["admin"])["reason"] == "invalid"
    monkeypatch.setenv(env_name("ACL_USER"), "karl")
    assert ScopeApi(str(root)).acl_add_user(str(root), "Dora", ["admin"]) == {"ok": False, "reason": "permission"}


@pytest.fixture
def identity_home(monkeypatch, tmp_path):
    # Security: Identity.md decides who the user is; never the real one.
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("LOGNAME", "orafelsberger")
    monkeypatch.setenv("USER", "orafelsberger")


def test_summary_says_who_the_user_may_be_when_not_listed(tmp_path, identity_home):
    root = _project(tmp_path, ADMIN_ACLS)

    summary = ScopeApi(str(root)).acl_summary(str(root), [])

    assert summary["listed"] is False
    assert summary["whoChoices"] == ["Bertha"]  # Anna may change the rights: not offered
    assert summary["canEdit"] is False


def test_claiming_a_person_makes_the_user_that_person(tmp_path, identity_home):
    root = _project(tmp_path, ADMIN_ACLS)
    api = ScopeApi(str(root))

    assert api.acl_claim_identity(str(root), "Anna")["reason"] == "invalid"
    assert api.acl_claim_identity(str(root / "finanz"), "bertha") == {"ok": True, "reason": ""}

    summary = api.acl_summary(str(root), [])
    assert (summary["listed"], summary["whoChoices"]) == (True, [])


def test_a_name_written_by_hand_counts_in_every_check(tmp_path, identity_home):
    from core.identity import add_own_name

    root = _project(tmp_path, ADMIN_ACLS)
    add_own_name("Anna")  # admins write their name into Identity.md themselves
    api = ScopeApi(str(root))

    assert api.acl_summary(str(root), [])["canEdit"] is True
    assert api.acl_add_user(str(root), "Clara", ["buchhalter"]) == {"ok": True, "reason": ""}
    assert "anna" in "".join(p.name for p in (root / META_DIR / "ACLs-history").iterdir())
