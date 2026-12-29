#!/usr/bin/python3
"""The drives as the desktop sees them, through GIO (Gio.VolumeMonitor, UDisks2 and gvfs
behind it). Run with the system's Python, which has GObject introspection (python3-gi);
Scope's own venv does not need it ("apps/Scope/Designdocument File browser.md", step 3).

    drives_gio_helper.py list             one JSON line: {"drives": [...]}
    drives_gio_helper.py watch            a JSON line now and after every change
    drives_gio_helper.py mount ID         {"ok", "path", "error"}
    drives_gio_helper.py unmount ID       {"ok", "error"}
    drives_gio_helper.py eject ID         {"ok", "error"}
    drives_gio_helper.py connect URI      {"ok", "path", "error"}  (smb://, sftp://, davs://)

Passwords (LUKS, SMB, SFTP) are asked by the desktop's own dialog (Gtk.MountOperation),
never by Scope. Standalone on purpose: it imports nothing of SEITON.
"""

from __future__ import annotations

import json
import sys

# --- what a drive is (pure: tested with stand-ins for the GIO objects) ---------------------


def _icon_names(icon) -> list:
    try:
        return [str(n) for n in icon.get_names()]
    except Exception:
        return []


def _path_of(mount) -> str:
    try:
        root = mount.get_root()
        return root.get_path() or ""
    except Exception:
        return ""


def _uri_of(mount) -> str:
    try:
        return mount.get_root().get_uri() or ""
    except Exception:
        return ""


def _kind(drive, uri: str) -> str:
    scheme = uri.split("://", 1)[0] if "://" in uri else "file"
    if scheme not in ("file", ""):
        return "network"
    if drive is not None:
        try:
            if drive.is_removable() or drive.is_media_removable() or drive.can_eject():
                return "removable"
        except Exception:
            pass
        return "disk"
    return "other"


def volume_entry(volume) -> dict:
    mount = volume.get_mount()
    drive = volume.get_drive()
    uri = _uri_of(mount) if mount is not None else ""
    ident = (volume.get_uuid() or volume.get_identifier("unix-device")
             or volume.get_identifier("uuid") or volume.get_name())
    return {
        "id": "volume:" + str(ident),
        "name": volume.get_name(),
        "icons": _icon_names(volume.get_icon()),
        "kind": _kind(drive, uri),
        "mounted": mount is not None,
        "path": _path_of(mount) if mount is not None else "",
        "uri": uri,
        "canMount": bool(volume.can_mount()) and mount is None,
        "canUnmount": bool(mount is not None and mount.can_unmount()),
        "canEject": bool(volume.can_eject() or (drive is not None and drive.can_eject())),
    }


def mount_entry(mount) -> dict:
    uri = _uri_of(mount)
    return {
        "id": "mount:" + uri,
        "name": mount.get_name(),
        "icons": _icon_names(mount.get_icon()),
        "kind": _kind(mount.get_drive(), uri),
        "mounted": True,
        "path": _path_of(mount),
        "uri": uri,
        "canMount": False,
        "canUnmount": bool(mount.can_unmount()),
        "canEject": bool(mount.can_eject()),
    }


def describe(monitor) -> list:
    """Volumes (mounted or not) and the mounts without a volume (network places, other
    file systems), as Nemo lists them; shadowed mounts and drives without media left out."""
    drives = [volume_entry(v) for v in monitor.get_volumes()]
    for mount in monitor.get_mounts():
        if mount.get_volume() is not None or mount.is_shadowed():
            continue
        drives.append(mount_entry(mount))
    return drives


def find(monitor, ident: str):
    """The GIO object for an id of describe(): a volume or a mount."""
    for volume in monitor.get_volumes():
        if volume_entry(volume)["id"] == ident:
            return volume
    for mount in monitor.get_mounts():
        if mount_entry(mount)["id"] == ident:
            return mount
    return None


# --- running against the real GIO -------------------------------------------------------


def _say(data: dict) -> None:
    sys.stdout.write(json.dumps(data, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main(argv: list) -> int:  # pragma: no cover - needs a desktop session
    import gi
    gi.require_version("Gio", "2.0")
    from gi.repository import Gio, GLib
    try:
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk
        Gtk.init_check(sys.argv)
        operation = lambda: Gtk.MountOperation()  # noqa: E731 - the desktop asks for passwords
    except (ValueError, ImportError):
        operation = lambda: Gio.MountOperation()  # noqa: E731

    monitor = Gio.VolumeMonitor.get()
    loop = GLib.MainLoop()
    command = argv[1] if len(argv) > 1 else "list"
    arg = argv[2] if len(argv) > 2 else ""

    if command == "list":
        _say({"drives": describe(monitor)})
        return 0

    if command == "watch":
        pending = {"id": 0}

        def send():
            pending["id"] = 0
            _say({"drives": describe(monitor)})
            return False

        def changed(*_args):
            if not pending["id"]:  # several signals for one stick: one line
                pending["id"] = GLib.timeout_add(150, send)

        for signal in ("volume-added", "volume-removed", "volume-changed", "mount-added",
                       "mount-removed", "mount-changed", "drive-connected", "drive-disconnected"):
            monitor.connect(signal, changed)
        send()
        GLib.io_add_watch(sys.stdin.fileno(), GLib.IO_HUP | GLib.IO_ERR, lambda *_: loop.quit())
        loop.run()
        return 0

    result = {"ok": False, "path": "", "error": ""}

    def finish(ok: bool, error: str = "", path: str = "") -> None:
        result.update(ok=ok, error=error, path=path)
        loop.quit()

    if command == "connect":
        location = Gio.File.new_for_uri(arg)

        def connected(source, res):
            try:
                source.mount_enclosing_volume_finish(res)
            except GLib.Error as problem:
                if problem.matches(Gio.io_error_quark(), Gio.IOErrorEnum.ALREADY_MOUNTED):
                    finish(True, path=location.get_path() or "")
                else:
                    finish(False, problem.message)
                return
            finish(True, path=location.get_path() or "")

        location.mount_enclosing_volume(Gio.MountMountFlags.NONE, operation(), None, connected)
        loop.run()
        _say(result)
        return 0 if result["ok"] else 1

    target = find(monitor, arg)
    if target is None:
        _say({**result, "error": "missing"})
        return 1
    is_volume = isinstance(target, Gio.Volume)

    def done(source, res, finisher):
        try:
            getattr(source, finisher)(res)
        except GLib.Error as problem:
            finish(False, problem.message)
            return
        mount = source.get_mount() if is_volume else None
        finish(True, path=_path_of(mount) if mount is not None else "")

    if command == "mount" and is_volume:
        target.mount(Gio.MountMountFlags.NONE, operation(), None, lambda s, r: done(s, r, "mount_finish"))
    elif command == "unmount":
        mount = target.get_mount() if is_volume else target
        if mount is None:
            _say({**result, "ok": True})
            return 0
        mount.unmount_with_operation(Gio.MountUnmountFlags.NONE, operation(), None,
                                     lambda s, r: done(s, r, "unmount_with_operation_finish"))
    elif command == "eject":
        if is_volume and target.can_eject():
            target.eject_with_operation(Gio.MountUnmountFlags.NONE, operation(), None,
                                        lambda s, r: done(s, r, "eject_with_operation_finish"))
        elif is_volume and target.get_drive() is not None and target.get_drive().can_eject():
            target.get_drive().eject_with_operation(Gio.MountUnmountFlags.NONE, operation(), None,
                                                    lambda s, r: done(s, r, "eject_with_operation_finish"))
        elif not is_volume and target.can_eject():
            target.eject_with_operation(Gio.MountUnmountFlags.NONE, operation(), None,
                                        lambda s, r: done(s, r, "eject_with_operation_finish"))
        else:
            mount = target.get_mount() if is_volume else target
            if mount is None:
                _say({**result, "ok": True})
                return 0
            mount.unmount_with_operation(Gio.MountUnmountFlags.NONE, operation(), None,
                                         lambda s, r: done(s, r, "unmount_with_operation_finish"))
    else:
        _say({**result, "error": "unknown"})
        return 1
    loop.run()
    _say(result)
    return 0 if result["ok"] else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main(sys.argv))
