"""
Copy, paste, the Clipboard history and undo for Scope ("apps/Scope/Designdocument File
browser.md", step 1). A mixin of core.scope_api.ScopeApi: it uses its ACL checks, filing and
embryo handling, and the bytes go through core.file_copy.

- copy: read at every source (parts below a folder one may not read are left out and
  reported), write at the target. ACL rules do not travel with a copy: the copy gets the
  rights of its new place, so copying never widens who may see something.
- move: the checks of ScopeApi.move_entries (write at the source, write at the target, the
  rules follow), across file systems with progress and cancel.
- Name conflicts: on_conflict "skip", "keep_both" ("name (2)") or "replace" (the old entry
  goes into the trash first, never deleted). "ask" changes nothing and returns the conflicts.
- Every result carries "undo": the step that takes it back (ScopeApi.undo).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from core import clip_shelf, file_copy
from core.file_copy import Cancelled

ON_CONFLICT = ("skip", "keep_both", "replace")


def _never() -> bool:
    return False


class Transfers:
    # --- what a paste would collide with ---------------------------------------------------

    def transfer_conflicts(self, sources: List[str], target_dir: str) -> List[str]:
        """Names of sources that already exist in target_dir (for the conflict dialog)."""
        try:
            target = self._resolve_path(target_dir)
        except Exception:
            return []
        names = []
        for src, _key, duplicate, invalid in self._iter_unique_sources(sources):
            if invalid or duplicate or src.parent == target:
                continue
            if self._entry_exists(target / src.name):
                names.append(src.name)
        return names

    def transfer_measure(self, sources: List[str]) -> Dict[str, int]:
        """{files, bytes} a copy of sources writes: the total of the progress bar."""
        paths = [src for src, _k, dup, bad in self._iter_unique_sources(sources) if not dup and not bad]
        files, size = file_copy.measure(paths, may_read=self._may_read)
        return {"files": files, "bytes": size}

    # --- copy and move ---------------------------------------------------------------------

    def copy_entries(self, sources: List[str], target_dir: str, on_conflict: str = "keep_both",
                     progress: Optional[Callable[[int, int], None]] = None,
                     cancelled: Callable[[], bool] = _never) -> Dict[str, Any]:
        return self._transfer("copy", sources, target_dir, on_conflict, progress, cancelled)

    def transfer_entries(self, sources: List[str], target_dir: str, on_conflict: str = "keep_both",
                         progress: Optional[Callable[[int, int], None]] = None,
                         cancelled: Callable[[], bool] = _never) -> Dict[str, Any]:
        """Move with conflict handling, progress and cancel (cut + paste)."""
        return self._transfer("move", sources, target_dir, on_conflict, progress, cancelled)

    def duplicate_entries(self, sources: List[str]) -> Dict[str, Any]:
        """A copy of each source next to it, "name (copy)"."""
        result = self._new_result("copy")
        for src, key, duplicate, invalid in self._iter_unique_sources(sources):
            if invalid or duplicate:
                continue
            if not self._may_read(src) or not self.acl_allows("write", src.parent):
                result["errors"].append({"source": key, "reason": "acl_denied"})
                continue
            name = file_copy.copy_name(src.parent, src.name, is_dir=src.is_dir() and not src.is_symlink())
            self._copy_one(src, key, src.parent / name, result, None, _never)
        return self._finish(result)

    def _new_result(self, kind: str) -> Dict[str, Any]:
        return {"ok": True, "kind": kind, "done": [], "skipped": [], "errors": [], "left_out": [],
                "replaced": [], "cancelled": False, "reabsorbed": [],
                "undo": {"kind": kind, "steps": []}}

    def _finish(self, result: Dict[str, Any]) -> Dict[str, Any]:
        result["ok"] = not result["errors"] and not result["cancelled"]
        return result

    def _may_read(self, path: Path) -> bool:
        return self.acl_allows("read", path)

    def _transfer(self, kind, sources, target_dir, on_conflict, progress, cancelled) -> Dict[str, Any]:
        result = self._new_result(kind)
        if on_conflict not in ON_CONFLICT:
            result["conflicts"] = self.transfer_conflicts(sources, target_dir)
            return self._finish(result) if not result["conflicts"] else {**result, "ok": False}
        born_here = not self._entry_exists(Path(target_dir).expanduser())
        dst_dir, reason = self._resolve_or_materialize_target_dir(target_dir)
        if dst_dir is None or not dst_dir.is_dir():
            result["errors"].append({"source": "", "reason": reason or "target_not_directory"})
            return self._finish(result)
        if not self.acl_allows("write_dir", dst_dir):
            result["errors"].append({"source": "", "reason": "acl_denied_target"})
            return self._finish(result)
        emptied: List[Path] = []
        report = file_copy.Report()
        for src, key, duplicate, invalid in self._iter_unique_sources(sources):
            if invalid:
                result["errors"].append({"source": key, "reason": "invalid_path"})
                continue
            if duplicate:
                continue
            if not self._entry_exists(src):
                result["errors"].append({"source": key, "reason": "source_missing"})
                continue
            if not self.acl_allows("read" if kind == "copy" else "move", src):
                result["errors"].append({"source": key, "reason": "acl_denied_source"})
                continue
            if src.is_dir() and file_copy._inside(dst_dir, src):
                result["errors"].append({"source": key, "reason": "target_inside_source"})
                continue
            if kind == "move" and src.parent == dst_dir:
                result["skipped"].append({"source": key, "reason": "already_in_target"})
                continue
            destination = dst_dir / src.name
            if self._entry_exists(destination):
                if on_conflict == "skip":
                    result["skipped"].append({"source": key, "reason": "destination_exists"})
                    continue
                if on_conflict == "replace" and src.parent != dst_dir:
                    gone = self.delete_entries([str(destination)])
                    if not gone["deleted"]:
                        result["errors"].append({"source": key, "reason": "replace_failed"})
                        continue
                    result["replaced"].append(str(destination))
                    result["undo"]["steps"].extend({"kind": "delete", **t} for t in gone.get("trashed", []))
                else:  # keep both; a copy onto itself always keeps both
                    is_dir = src.is_dir() and not src.is_symlink()
                    destination = dst_dir / file_copy.free_name(dst_dir, src.name, is_dir=is_dir)
            try:
                if kind == "copy":
                    self._copy_one(src, key, destination, result, progress, cancelled, report)
                else:
                    self._move_one(src, key, destination, result, progress, cancelled, report)
                    emptied.append(src.parent)
            except Cancelled:
                result["cancelled"] = True
                break
        if result["done"]:
            self.catch_up_filing(str(dst_dir))
        elif born_here:
            emptied.append(dst_dir)
        result["reabsorbed"] = self._reabsorb_emptied_folders(emptied)
        return self._finish(result)

    def _copy_one(self, src: Path, key: str, destination: Path, result, progress, cancelled,
                  report: Optional[file_copy.Report] = None) -> None:
        report = report if report is not None else file_copy.Report()
        before = len(report.left_out)
        try:
            file_copy.copy_entry(src, destination, may_read=self._may_read, progress=progress,
                                 cancelled=cancelled, report=report)
        except Cancelled:
            # What was copied of this entry stays out of the way: a half folder is removed.
            self._remove_partial(destination)
            raise
        except (OSError, ValueError):
            self._remove_partial(destination)
            result["errors"].append({"source": key, "reason": "copy_failed"})
            return
        result["left_out"].extend(str(p) for p in report.left_out[before:])
        result["done"].append({"source": key, "destination": str(destination)})
        result["undo"]["steps"].append({"kind": "created", "path": str(destination)})

    def _move_one(self, src: Path, key: str, destination: Path, result, progress, cancelled,
                  report: file_copy.Report) -> None:
        if self._acl_rules_blocked(src, destination):
            result["errors"].append({"source": key, "reason": "acl_rules_conflict"})
            return
        try:
            file_copy.move_entry(src, destination, progress=progress, cancelled=cancelled, report=report)
        except Cancelled:
            raise
        except OSError:
            result["errors"].append({"source": key, "reason": "move_failed"})
            return
        self._acl_rules_follow(src, destination)
        result["done"].append({"source": key, "destination": str(destination)})
        result["undo"]["steps"].append({"kind": "moved", "from": key, "to": str(destination)})

    @staticmethod
    def _remove_partial(path: Path) -> None:
        import shutil
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path, ignore_errors=True)
        elif path.exists() or path.is_symlink():
            try:
                path.unlink()
            except OSError:
                pass

    # --- the Clipboard history ---------------------------------------------------------------

    def clip_put(self, sources: List[str], clip_dir: str, cut: bool,
                 progress: Optional[Callable[[int, int], None]] = None,
                 cancelled: Callable[[], bool] = _never) -> Dict[str, Any]:
        """Ctrl+C (cut False) or Ctrl+X (cut True): the selection into the Clipboard folder."""
        folder = Path(clip_dir).expanduser()
        folder.mkdir(parents=True, exist_ok=True)
        self.clip_age(str(folder))
        if cut:
            result = self.transfer_entries(sources, str(folder), "keep_both", progress, cancelled)
        else:
            result = self.copy_entries(sources, str(folder), "keep_both", progress, cancelled)
        names = [Path(item["destination"]).name for item in result["done"]]
        clip_shelf.record(folder, names, cut=cut)
        return result

    def clip_batches(self, clip_dir: str) -> List[Dict[str, Any]]:
        return clip_shelf.batches(Path(clip_dir).expanduser())

    def clip_age(self, clip_dir: str) -> Dict[str, List[str]]:
        """The gentle forgetting (clip_shelf.age): a day in the Clipboard, a week in Older/."""
        import time
        from core.scope_api import _move_to_system_trash
        return clip_shelf.age(Path(clip_dir).expanduser(), now=time.time(), to_trash=_move_to_system_trash)

    def clip_paste(self, clip_dir: str, index: int, target_dir: str, on_conflict: str = "keep_both",
                   progress: Optional[Callable[[int, int], None]] = None,
                   cancelled: Callable[[], bool] = _never) -> Dict[str, Any]:
        """Paste batch index (0 = newest): a copied one is copied out, a cut one moved out."""
        found = self.clip_batches(clip_dir)
        if not 0 <= index < len(found):
            result = self._new_result("copy")
            result["errors"].append({"source": "", "reason": "clipboard_empty"})
            return self._finish(result)
        batch = found[index]
        if batch["cut"]:
            result = self.transfer_entries(batch["paths"], target_dir, on_conflict, progress, cancelled)
            clip_shelf.tidy(Path(clip_dir).expanduser())
        else:
            result = self.copy_entries(batch["paths"], target_dir, on_conflict, progress, cancelled)
        result["batch"] = batch
        return result

    # --- undo ----------------------------------------------------------------------------------

    def undo(self, step: Dict[str, Any]) -> Dict[str, Any]:
        """
        Take back one result's "undo" (steps in reverse). What cannot be taken back (the place
        is taken, the ACLs no longer allow it, the system trash) is listed in "failed".
        """
        done, failed = [], []
        for part in reversed(list((step or {}).get("steps", []))):
            kind = part.get("kind")
            ok = False
            if kind == "created":
                ok = bool(self.delete_entries([part["path"]])["deleted"])
            elif kind == "moved":
                back = Path(part["from"])
                if not self._entry_exists(back) and self._entry_exists(Path(part["to"])):
                    ok = bool(self.transfer_entries([part["to"]], str(back.parent), "skip")["done"]) \
                        and self._entry_exists(back)
                    if not ok and not self._entry_exists(back):
                        moved = Path(back.parent) / Path(part["to"]).name
                        if moved != back and self._entry_exists(moved):
                            ok = self._rename_one(moved, back.name) is not None
            elif kind == "renamed":
                now = Path(part["to"])
                if self._entry_exists(now) and not self._entry_exists(Path(part["from"])):
                    ok = self.rename_entry(str(now), Path(part["from"]).name) is not None
            elif kind == "new_folder":
                folder = Path(part["path"])
                if folder.is_dir() and not any(folder.iterdir()):
                    ok = bool(self.delete_entries([str(folder)])["deleted"])
            elif kind == "delete":
                if part.get("name"):
                    ok = self.trash_restore(part["source"], part["name"])["ok"]
            (done if ok else failed).append(part)
        return {"ok": not failed, "done": done, "failed": failed}
