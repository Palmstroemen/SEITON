"""Drives in Scope (step 3): what the GIO helper makes of the desktop's volumes and mounts
(stand-ins for the GIO objects), and what Scope shows of it (core.drives)."""

from __future__ import annotations

from types import SimpleNamespace

from core import drives
from core import drives_gio_helper as helper


class Icon:
    def __init__(self, *names):
        self.names = names

    def get_names(self):
        return list(self.names)


class Root:
    def __init__(self, uri, path):
        self.uri, self.path = uri, path

    def get_uri(self):
        return self.uri

    def get_path(self):
        return self.path


class Drive:
    def __init__(self, removable=True, eject=True):
        self.removable, self.eject = removable, eject

    def is_removable(self):
        return self.removable

    def is_media_removable(self):
        return self.removable

    def can_eject(self):
        return self.eject


class Mount:
    def __init__(self, name, uri, path, volume=None, drive=None, shadowed=False, eject=False):
        self.name, self.root, self.volume, self.drive = name, Root(uri, path), volume, drive
        self.shadowed, self.eject = shadowed, eject

    def get_name(self): return self.name
    def get_root(self): return self.root
    def get_icon(self): return Icon("folder-remote")
    def get_volume(self): return self.volume
    def get_drive(self): return self.drive
    def is_shadowed(self): return self.shadowed
    def can_unmount(self): return True
    def can_eject(self): return self.eject


class Volume:
    def __init__(self, name, uuid, drive=None, mount=None, device="/dev/sdb1"):
        self.name, self.uuid, self.drive, self.mount, self.device = name, uuid, drive, mount, device

    def get_name(self): return self.name
    def get_uuid(self): return self.uuid
    def get_identifier(self, kind): return self.device if kind == "unix-device" else None
    def get_icon(self): return Icon("drive-removable-media-usb")
    def get_mount(self): return self.mount
    def get_drive(self): return self.drive
    def can_mount(self): return True
    def can_eject(self): return False


def _monitor():
    stick = Drive()
    mounted = Volume("USB STICK", "AB12-CD34", stick)
    mounted.mount = Mount("USB STICK", "file:///media/o/USB%20STICK", "/media/o/USB STICK", mounted, stick)
    idle = Volume("Backup", "uuid-2", Drive(removable=False, eject=False), device="/dev/sdc1")
    share = Mount("share auf nas", "smb://nas/share/", "/run/user/1000/gvfs/smb-share:server=nas,share=share")
    hidden = Mount("old", "file:///mnt/x", "/mnt/x", shadowed=True)
    return SimpleNamespace(get_volumes=lambda: [mounted, idle],
                           get_mounts=lambda: [mounted.mount, share, hidden])


def test_the_helper_describes_volumes_and_network_places():
    found = {d["name"]: d for d in helper.describe(_monitor())}
    assert set(found) == {"USB STICK", "Backup", "share auf nas"}
    stick = found["USB STICK"]
    assert stick["id"] == "volume:AB12-CD34"
    assert (stick["kind"], stick["mounted"], stick["path"]) == ("removable", True, "/media/o/USB STICK")
    assert stick["canUnmount"] and stick["canEject"] and not stick["canMount"]
    backup = found["Backup"]
    assert (backup["kind"], backup["mounted"], backup["canMount"]) == ("disk", False, True)
    share = found["share auf nas"]
    assert share["kind"] == "network" and share["id"] == "mount:smb://nas/share/"


def test_the_helper_finds_the_object_for_an_id():
    monitor = _monitor()
    assert helper.find(monitor, "volume:uuid-2").get_name() == "Backup"
    assert helper.find(monitor, "mount:smb://nas/share/").get_name() == "share auf nas"
    assert helper.find(monitor, "volume:nope") is None


MOUNTS = (
    "22 1 8:2 / / rw - ext4 /dev/sda2 rw\n"
    "90 22 8:17 / /media/o/USB\\040STICK rw - vfat /dev/sdb1 rw\n"
    "91 22 0:75 / /home/o/Perspektiven rw - fuse PerspectiveDriveFuse rw\n"
)


def _statvfs(path):
    if path == "/gone":
        raise OSError
    return SimpleNamespace(f_bavail=10, f_frsize=1024, f_blocks=40)


def test_shown_adds_free_space_sorts_and_leaves_out_seitons_own():
    listed = [
        {"name": "Backup", "kind": "disk", "path": ""},
        {"name": "Perspektiven", "kind": "other", "path": "/home/o/Perspektiven"},
        {"name": "share", "kind": "network", "path": "/gone"},
        {"name": "USB STICK", "kind": "removable", "path": "/media/o/USB STICK"},
    ]
    out = drives.shown(listed, MOUNTS, _statvfs)
    assert [d["name"] for d in out] == ["USB STICK", "share", "Backup"]
    assert (out[0]["free"], out[0]["total"]) == (10240, 40960)
    assert (out[1]["free"], out[2]["free"]) == (-1, -1)


def test_parse_reads_only_drive_lines():
    assert drives.parse('{"drives": [{"name": "a"}]}') == [{"name": "a"}]
    assert drives.parse("Gtk-WARNING: no display") is None
    assert drives.parse('{"ok": true}') is None


def test_drive_holding_takes_the_deepest_mount():
    listed = [{"path": "/media/o/A"}, {"path": "/media/o/A/inner"}, {"path": ""}]
    assert drives.drive_holding("/media/o/A/inner/x", listed)["path"] == "/media/o/A/inner"
    assert drives.drive_holding("/media/o/AB", listed) is None


def test_system_python_takes_the_first_with_gio(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    for p in (a, b):
        p.write_text("#!/bin/sh\n")
        p.chmod(0o755)
    assert drives.system_python([str(a), str(b)], probe=lambda p: p == str(b)) == str(b)
    assert drives.system_python([str(a)], probe=lambda p: False) == ""
