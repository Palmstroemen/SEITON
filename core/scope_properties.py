"""
The properties dialog of Scope ("apps/Scope/Designdocument File browser.md", step 2). A mixin
of core.scope_api.ScopeApi: the facts come from core.entry_properties, what SEITON adds
(project, tags, who may do what) from the ACL view and the folder tags.

- Shown only where the folder the entry lies in may be read (as its listing).
- Programs: those the freedesktop lists name for the entry's kind (core.mime_apps), the same
  every file browser shows; "as default" writes them with xdg-mime, so all agree.
- The Linux rights change only for the owner, never as root, only where the ACLs allow
  writing the entry, and not on drives without Linux rights (FAT, NTFS, network shares).
"""
from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path
from typing import Any, Dict

from core import entry_properties, mime_apps
from core.acl_view import ACLView, RIGHTS_ORDER


def _ordered(rights) -> list:
    return [r for r in RIGHTS_ORDER if r in rights]


class Properties:
    def entry_properties(self, path: str) -> Dict[str, Any]:
        """{ok, reason} and, when ok, the facts of core.entry_properties.facts plus
        project {root, name} or None, tags (folder tags) and acl (see _acl_part)."""
        try:
            target = Path(path).expanduser().absolute()
        except Exception:
            return {"ok": False, "reason": "missing"}
        if not os.path.lexists(target):
            return {"ok": False, "reason": "missing"}
        if not self._may_list(target.parent):
            return {"ok": False, "reason": "permission"}
        try:
            facts = entry_properties.facts(target)
        except OSError:
            return {"ok": False, "reason": "missing"}
        root = self._find_project_root_for(target)
        return {
            "ok": True, "reason": "", **facts,
            "project": {"root": str(root), "name": root.name} if root is not None else None,
            "tags": self.list_folder_tags(str(target)) if facts["isDir"] else [],
            "acl": self._acl_part(target),
        }

    def set_linux_mode(self, path: str, mode: int) -> Dict[str, Any]:
        """Set the nine rwx bits of path (the rest, e.g. setgid, stays): {ok, reason, mode,
        modeText}. reason: missing, permission (ACLs), not_owner, no_linux_rights, failed."""
        target = Path(path).expanduser().absolute()
        try:
            info = os.lstat(target)
        except OSError:
            return {"ok": False, "reason": "missing"}
        probe = self._acl_probe("write", target)
        if probe is not None and probe.enforced and not probe.allowed:
            return {"ok": False, "reason": "permission"}
        if info.st_uid != os.getuid():
            return {"ok": False, "reason": "not_owner"}
        if stat.S_ISLNK(info.st_mode) or not entry_properties.has_linux_rights(
                entry_properties.mount_type(target)):
            return {"ok": False, "reason": "no_linux_rights"}
        new = (stat.S_IMODE(info.st_mode) & ~0o777) | (int(mode) & 0o777)
        try:
            os.chmod(target, new)
            now = stat.S_IMODE(os.stat(target).st_mode)
        except OSError:
            return {"ok": False, "reason": "failed"}
        if now & 0o777 != int(mode) & 0o777:
            return {"ok": False, "reason": "no_linux_rights"}  # the drive ignored it
        return {"ok": True, "reason": "", "mode": now & 0o777, "modeText": entry_properties.mode_text(now)}

    # --- programs --------------------------------------------------------------------------

    def apps_for_entry(self, path: str) -> Dict[str, Any]:
        """{ok, mime, apps: [{id, name, icon, isDefault, fits}]} for a file (core.mime_apps)."""
        target = Path(path).expanduser().absolute()
        if not target.is_file():
            return {"ok": False, "reason": "missing", "mime": "", "apps": []}
        mime = entry_properties.mime_type(target)
        return {"ok": True, "reason": "", "mime": mime, "apps": mime_apps.apps_for(mime)}

    def open_with_app(self, path: str, desktop_id: str) -> Dict[str, Any]:
        """Open the file at path with the program desktop_id: {ok, reason}; reason missing,
        permission (the ACLs do not allow reading), unknown (no such program), failed."""
        target = Path(path).expanduser().absolute()
        if not target.is_file():
            return {"ok": False, "reason": "missing"}
        probe = self._acl_probe("read", target)
        if probe is not None and probe.enforced and not probe.allowed:
            return {"ok": False, "reason": "permission"}
        entry = mime_apps.desktop_entries().get(str(desktop_id or ""))
        argv = mime_apps.command_for(entry, target) if entry else []
        if not argv:
            return {"ok": False, "reason": "unknown"}
        try:
            self._spawn(argv)
        except OSError:
            return {"ok": False, "reason": "failed"}
        return {"ok": True, "reason": ""}

    def set_default_app(self, path: str, desktop_id: str) -> Dict[str, Any]:
        """Make desktop_id the default program for the kind of the file at path, for every
        file browser (xdg-mime): {ok, reason, mime}."""
        target = Path(path).expanduser().absolute()
        if not target.is_file():
            return {"ok": False, "reason": "missing", "mime": ""}
        mime = entry_properties.mime_type(target)
        if str(desktop_id or "") not in mime_apps.desktop_entries():
            return {"ok": False, "reason": "unknown", "mime": mime}
        ok = mime_apps.set_default(mime, str(desktop_id))
        return {"ok": ok, "reason": "" if ok else "failed", "mime": mime}

    @staticmethod
    def _spawn(argv) -> None:
        """A program of its own: not a child Scope waits for, nor one that ends with it."""
        subprocess.Popen(argv, start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # --- helpers ---------------------------------------------------------------------------

    def _may_list(self, folder: Path) -> bool:
        probe = self._acl_probe("read_dir", folder)
        return not (probe is not None and probe.enforced and not probe.allowed)

    @staticmethod
    def _find_project_root_for(target: Path):
        from core.scope_api import find_project_root
        return find_project_root(target if target.is_dir() else target.parent)

    def _acl_part(self, target: Path) -> Dict[str, Any]:
        """{hasAcls: False}, or {hasAcls, mine, canEdit, principals: [{name, kind, key,
        rights}]}: who may do what at target, from the ACLs.md that governs it."""
        view: ACLView = self._visible_acl_view(str(target))
        if view is None:
            return {"hasAcls": False}
        from core.acl_edit import can_edit
        me = self._acl_user_at(target)
        folder = target if target.is_dir() else target.parent
        return {
            "hasAcls": True,
            "me": me,
            "mine": _ordered(view.rights_for_user(me, target)),
            "canEdit": bool(can_edit(folder, me)),
            "principals": [{"name": p.name, "kind": p.kind, "key": p.key, "rights": _ordered(p.rights)}
                           for p in view.principals(target)],
        }
