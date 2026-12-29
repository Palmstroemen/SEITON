"""Copy, paste, the Clipboard history and undo in ScopeApi (core/scope_transfer.py)."""
from pathlib import Path

from core.acl import ACLAuthorizer, ACLPolicy, PermissionRule
from core.acl_enforcement import ACLEnforcementService
from core.brand import META_DIR
from core.scope_api import ScopeApi


def _project(root: Path) -> Path:
    (root / META_DIR).mkdir(parents=True, exist_ok=True)
    (root / META_DIR / "Project.md").write_text("# SEITON Project\n", encoding="utf-8")
    return root


def _enforce(api: ScopeApi, user: str = "bertha") -> None:
    policy = ACLPolicy(
        roles={"admin", "finance"},
        permissions={
            "admin": [PermissionRule(path="/*", rights={"*"})],
            "finance": [PermissionRule(path="/Finanz/**", rights={"read", "write"})],
        },
        users={"alfred": {"admin"}, "bertha": {"finance"}},
    )
    api.set_acl_enforcement(ACLEnforcementService(ACLAuthorizer(policy, backend="legacy"), mode="enforce"), user=user)


def _setup(tmp_path):
    root = _project(tmp_path / "lab")
    (root / "A").mkdir()
    (root / "B").mkdir()
    (root / "A" / "doc.txt").write_text("hallo")
    return root, ScopeApi(str(root))


def test_copy_leaves_the_source_and_can_be_undone(tmp_path):
    root, api = _setup(tmp_path)
    result = api.copy_entries([str(root / "A" / "doc.txt")], str(root / "B"))
    assert result["ok"]
    assert (root / "B" / "doc.txt").read_text() == "hallo"
    assert (root / "A" / "doc.txt").exists()
    undone = api.undo(result["undo"])
    assert undone["ok"]
    assert not (root / "B" / "doc.txt").exists()
    assert (root / "A" / "doc.txt").exists()


def test_copy_needs_read_at_the_source(tmp_path):
    root, api = _setup(tmp_path)
    (root / "Finanz").mkdir()
    _enforce(api)
    result = api.copy_entries([str(root / "A" / "doc.txt")], str(root / "Finanz"))
    assert not result["ok"]
    assert result["errors"][0]["reason"] == "acl_denied_source"
    assert not (root / "Finanz" / "doc.txt").exists()


def test_copy_needs_write_at_the_target(tmp_path):
    root, api = _setup(tmp_path)
    (root / "Finanz").mkdir()
    (root / "Finanz" / "f.txt").write_text("1")
    _enforce(api)
    result = api.copy_entries([str(root / "Finanz" / "f.txt")], str(root / "B"))
    assert result["errors"][0]["reason"] == "acl_denied_target"
    assert not (root / "B" / "f.txt").exists()


def test_parts_one_may_not_read_are_left_out(tmp_path):
    root, api = _setup(tmp_path)
    (root / "Finanz" / "Sub").mkdir(parents=True)
    (root / "Finanz" / "ok.txt").write_text("1")
    _enforce(api, user="alfred")
    # alfred reads everything: the whole folder comes along
    result = api.copy_entries([str(root / "Finanz")], str(root / "B"))
    assert (root / "B" / "Finanz" / "ok.txt").exists()
    assert result["left_out"] == []


def test_conflicts_are_listed_and_ask_changes_nothing(tmp_path):
    root, api = _setup(tmp_path)
    (root / "B" / "doc.txt").write_text("old")
    assert api.transfer_conflicts([str(root / "A" / "doc.txt")], str(root / "B")) == ["doc.txt"]
    result = api.copy_entries([str(root / "A" / "doc.txt")], str(root / "B"), on_conflict="ask")
    assert result["conflicts"] == ["doc.txt"]
    assert (root / "B" / "doc.txt").read_text() == "old"


def test_keep_both_skip_and_replace(tmp_path):
    root, api = _setup(tmp_path)
    (root / "B" / "doc.txt").write_text("old")
    src = [str(root / "A" / "doc.txt")]
    api.copy_entries(src, str(root / "B"), on_conflict="skip")
    assert (root / "B" / "doc.txt").read_text() == "old"
    api.copy_entries(src, str(root / "B"), on_conflict="keep_both")
    assert (root / "B" / "doc (2).txt").read_text() == "hallo"
    result = api.copy_entries(src, str(root / "B"), on_conflict="replace")
    assert (root / "B" / "doc.txt").read_text() == "hallo"
    assert result["replaced"] == [str(root / "B" / "doc.txt")]
    # the old one went into the project trash, and undo brings it back
    api.undo(result["undo"])
    assert (root / "B" / "doc.txt").read_text() == "old"


def test_paste_into_the_same_folder_keeps_both(tmp_path):
    root, api = _setup(tmp_path)
    api.copy_entries([str(root / "A" / "doc.txt")], str(root / "A"))
    assert (root / "A" / "doc (2).txt").exists()


def test_duplicate_names_the_copy(tmp_path):
    root, api = _setup(tmp_path)
    api.duplicate_entries([str(root / "A" / "doc.txt")])
    assert (root / "A" / "doc (copy).txt").read_text() == "hallo"


def test_a_copy_does_not_take_acl_rules_along(tmp_path):
    root, api = _setup(tmp_path)
    acls = root / META_DIR / "ACLs.md"
    acls.write_text("# ACLs\n\n## Rules\n- /A/doc.txt: everyone read\n", encoding="utf-8")
    before = acls.read_text()
    api.copy_entries([str(root / "A" / "doc.txt")], str(root / "B"))
    assert acls.read_text() == before


def test_move_with_conflicts_and_undo(tmp_path):
    root, api = _setup(tmp_path)
    (root / "B" / "doc.txt").write_text("old")
    result = api.transfer_entries([str(root / "A" / "doc.txt")], str(root / "B"), on_conflict="keep_both")
    assert (root / "B" / "doc (2).txt").read_text() == "hallo"
    assert not (root / "A" / "doc.txt").exists()
    api.undo(result["undo"])
    assert (root / "A" / "doc.txt").read_text() == "hallo"
    assert not (root / "B" / "doc (2).txt").exists()


def test_cancel_reports_and_keeps_what_was_complete(tmp_path):
    root, api = _setup(tmp_path)
    (root / "A" / "two.txt").write_text("2")
    calls = []
    result = api.copy_entries([str(root / "A" / "doc.txt"), str(root / "A" / "two.txt")], str(root / "B"),
                              cancelled=lambda: calls.append(1) or len(calls) > 4)
    assert result["cancelled"] and not result["ok"]
    for f in (root / "B").iterdir():
        assert not f.name.endswith(".part")


def test_clipboard_copy_and_paste_newest_first(tmp_path):
    root, api = _setup(tmp_path)
    clip = tmp_path / "Clipboard"
    (root / "A" / "two.txt").write_text("2")
    api.clip_put([str(root / "A" / "doc.txt")], str(clip), cut=False)
    api.clip_put([str(root / "A" / "two.txt")], str(clip), cut=False)
    assert (root / "A" / "doc.txt").exists()
    first = api.clip_paste(str(clip), 0, str(root / "B"))
    assert (root / "B" / "two.txt").exists() and not (root / "B" / "doc.txt").exists()
    api.clip_paste(str(clip), 1, str(root / "B"))
    assert (root / "B" / "doc.txt").exists()
    assert (clip / "doc.txt").exists() and (clip / "two.txt").exists()  # copies stay
    assert first["batch"]["cut"] is False


def test_clipboard_cut_moves_in_and_out(tmp_path):
    root, api = _setup(tmp_path)
    clip = tmp_path / "Clipboard"
    api.clip_put([str(root / "A" / "doc.txt")], str(clip), cut=True)
    assert not (root / "A" / "doc.txt").exists() and (clip / "doc.txt").exists()
    api.clip_paste(str(clip), 0, str(root / "B"))
    assert (root / "B" / "doc.txt").exists() and not (clip / "doc.txt").exists()
    assert api.clip_batches(str(clip)) == []


def test_undo_of_a_rename_and_of_a_delete(tmp_path):
    root, api = _setup(tmp_path)
    new = api.rename_entry(str(root / "A" / "doc.txt"), "brief.txt")
    api.undo({"steps": [{"kind": "renamed", "from": str(root / "A" / "doc.txt"), "to": new}]})
    assert (root / "A" / "doc.txt").exists()
    gone = api.delete_entries([str(root / "A" / "doc.txt")])
    assert not (root / "A" / "doc.txt").exists()
    api.undo({"steps": [{"kind": "delete", **t} for t in gone["trashed"]]})
    assert (root / "A" / "doc.txt").read_text() == "hallo"


def test_undo_says_what_it_could_not_take_back(tmp_path):
    root, api = _setup(tmp_path)
    result = api.transfer_entries([str(root / "A" / "doc.txt")], str(root / "B"))
    (root / "A" / "doc.txt").write_text("someone else")
    undone = api.undo(result["undo"])
    assert not undone["ok"] and undone["failed"][0]["kind"] == "moved"
    assert (root / "A" / "doc.txt").read_text() == "someone else"


def test_undo_of_a_new_folder_only_while_it_is_empty(tmp_path):
    root, api = _setup(tmp_path)
    (root / "A" / "Neu").mkdir()
    assert api.undo({"steps": [{"kind": "new_folder", "path": str(root / "A" / "Neu")}]})["ok"]
    assert not (root / "A" / "Neu").exists()
    (root / "A" / "Voll").mkdir()
    (root / "A" / "Voll" / "x").write_text("1")
    assert not api.undo({"steps": [{"kind": "new_folder", "path": str(root / "A" / "Voll")}]})["ok"]
    assert (root / "A" / "Voll" / "x").exists()
