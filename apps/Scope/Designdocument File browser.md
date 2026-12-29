# Scope as a complete file browser – plan

Status: plan, 2026-12-29. Nothing of it is built yet. The open questions were decided by
the user on 2026-12-29 (see "Decided" in each step).

Guideline: as simple as Nautilus. More appears only where one uses it.

## What Scope can do today (checked in the code, 2026-12-29)

- Move: drag and drop inside Scope, `move_entry` / `move_entries` in `core/scope_api.py`,
  with ACL checks (`move` at the source, `write_dir` at the target), ACL rules that follow
  the entry, filing (`catch_up_filing`) and embryos taken back (`_reabsorb_emptied_folders`).
  A drag out of the window hands the files to other programs as `text/uri-list`.
- Delete: always undoable, into the project trash (`.seiton/Trash`), outside projects into
  the system trash. Trash dialog with restore, delete for good, empty.
- Rename (F2), batch rename, new folder (Ctrl+N), new note, open, open with, select all
  (menu only), move into a new folder, folder tags with colours, ACL dialogs.

## What is missing

| Need | Missing |
|---|---|
| Daily | Copy and paste (Ctrl+C/X/V), duplicate; undo after move and rename; keyboard: arrows, Enter, Del, Ctrl+A, Backspace for the folder above, typing to jump |
| Often | Properties (size, dates, type, owner, rights, default program); drives (USB, network, eject, free space); archives (pack, unpack) |
| Nice | Preview pane (Markdown, PDF, pictures), filter while typing, tabs, bookmarks, links |

Not needed: the "Clipboard" tool in the CWD tools is a collecting folder, not a copy buffer.
It stays what it is.

## Step 1 – Copy, undo, keyboard (built 2026-12-29)

As built: `core/file_copy.py` (the bytes), `core/clip_shelf.py` (the Clipboard history),
`core/scope_transfer.py` (ACLs, conflicts, undo; a mixin of `ScopeApi`),
`apps/Scope/transfers.py` (background, system clipboard), `apps/Scope/FileOps.qml` (keys,
progress bar, undo list), `Dialogs/TransferConflictDialog.qml`.

### The Clipboard folder is the copy buffer (decided 2026-12-29)

The user's wish: every copy also lands in SEITON's Clipboard folder (next to the projects
root), and pasting takes them out again, newest first.

- Ctrl+C copies the selection into the Clipboard; Ctrl+X moves it there at once (nothing is
  lost until it is pasted, and Ctrl+Z brings it back).
- Ctrl+V pastes the newest batch; each further Ctrl+V the one before. A copied batch stays in
  the Clipboard, a cut one leaves it. Shift+Ctrl+V pastes the same batch once more. A new
  Ctrl+C or Ctrl+X starts at the newest again.
- One batch = one Ctrl+C/X; the order lives in `.seiton-clipboard.json` in the folder. Things
  dropped there by hand count one by one, by their time.
- After Ctrl+C/X the system clipboard holds the entries in the Clipboard folder, so Nemo,
  Nautilus and Dolphin paste them too. Files another program copied come first at Ctrl+V.
- Gentle forgetting: what lay in the Clipboard longer than a day moves into `Clipboard/Older/`
  (out of the Ctrl+V history, still there by hand); what lay there longer than a week goes
  into the desktop's trash. Nothing is deleted for good. It runs at each Ctrl+C/X.

The plan below is kept as written; where it differs, this section holds.

### Copy

New in `scope_api`: `copy_entries(sources, target_dir, on_conflict)`, built like
`move_entries` and with the same result shape (`copied`, `skipped`, `errors`).

Ways in:
- Ctrl+C / Ctrl+X / Ctrl+V, and the same in the context menu.
- Ctrl while dropping copies (Qt.CopyAction), as in every file manager.
- "Duplicate" (Ctrl+D): a copy in the same folder, named "Name (copy)".
- Paste reads and writes the system clipboard as `text/uri-list` plus
  `x-special/gnome-copied-files` (Nemo, Nautilus) and `application/x-kde-cutselection`
  (Dolphin). So copying from Nemo into Scope works, and the other way round.

ACLs: `read` at every source (a folder only if every part below may be read; what may not
is left out and reported), `write_dir` at the target. Cut + paste is a move and goes
through `move_entries` with all its checks.

What a copy takes along:
- Folder tags: yes; they are a sidecar in the folder and come along.
- ACL rules (`.seiton/ACLs.md` of the project): no. The copy gets the rights of its new
  place. Copying must never widen what someone may see; taking rules along could.
- `.seiton` of a project: a copied project would be a second project with the same identity.
  Proposal: copying a whole project root asks "Copy as a new project?" and gives it a new
  identity; the trash, the time log and the recent list are not copied.
- Embryos (pale folders): they are not files and are not copied. Pasting into an embryo
  gives birth to it, as a drop already does.
- Filing: the copy is filed like a moved entry (`catch_up_filing`).

Name conflicts: one dialog for the whole operation – Replace, Skip, Keep both
("Name (2)") – with "for all". Replace puts the old file into the trash, never deletes it.

Large amounts: the copy runs in a worker thread with a progress bar in the status line
(files, bytes, time left) and a Cancel button. Cancel stops after the current file and
removes the half-written one. Under 1 second nothing is shown.

Move across file systems (USB): `shutil.move` copies and deletes; this also gets the
progress and the cancel.

### Undo

One undo list per Scope window, Ctrl+Z, at most 20 steps, kept only while the window lives.
- Move: move back (only if the place is free and the ACLs still allow it).
- Rename: rename back.
- Copy: the copies go into the trash.
- Delete: restore from the trash.
- New folder: into the trash, if still empty.

What cannot be undone is said in the status line, not silently skipped.

### Keyboard

Arrows, Home/End, Shift for ranges, Ctrl+A, Enter opens, Backspace / Alt+Up goes to the
folder above, Del into the trash, F2, Ctrl+C/X/V/D/Z, typing jumps to the first name that
starts so. All in the files panel and in the folder browser.

Tests: `copy_entries` in `core/tests` (ACL denied at source and target, unreadable parts,
tags along, ACL rules not along, project copy, conflicts, cancel leaves no half files,
across file systems with a tmpfs or a second temp dir); undo per kind; clipboard formats
read and written (offscreen Qt); keys in QML tests as today in `apps/Scope/tests`.

Decided (2026-12-29):
1. Copying a whole project gives a new project with a new identity; trash, time log and
   recent list are not copied.
2. Undo is per Scope window.

## Step 2 – Properties (built 2026-12-29)

A dialog from the context menu of the file list ("Properties") and Alt+Enter.

As built:
- `core/entry_properties.py`: the facts without Qt (type via `xdg-mime`, size, created via
  `stat %W`, modified, owner, group, rwx bits, the drive's file system from
  `/proc/self/mountinfo`, the default program from `xdg-mime query default` and its
  `.desktop` name), and `folder_contents` (bytes, files, folders; like `du -x`, stoppable).
- `core/scope_properties.py` (mixin of `ScopeApi`): `entry_properties(path)` adds the
  project, the folder tags and who may do what (`ACLView.principals`, the user's own rights,
  `canEdit`); shown only where the folder may be listed, the ACL part only to those who may
  read `ACLs.md`. `set_linux_mode(path, mode)` changes the nine rwx bits (setuid/setgid/
  sticky stay): only the owner, only where the ACLs allow writing, never on a link or a drive
  without Linux rights; a drive that silently ignores the chmod is reported as such.
- `Dialogs/PropertiesDialog.qml`: groups get "Change …" (`AclRoleDialog`) on folders only
  (their rights are per folder), persons everywhere (`AclPersonDialog`, whole project).
  A folder is counted in the background (`Backend.requestPropertiesSize`,
  `propertiesSizeReady`); closing the dialog stops the count.
- Programs (`core/mime_apps.py`, added 2026-12-29): the list is the system's, shared by
  every file browser (freedesktop): the `.desktop` files with their `MimeType=`, the
  associations of all `mimeapps.list` (added, removed), related kinds from the mime
  database's `subclasses` (Markdown is also plain text: text editors come after the
  Markdown programs), entries with `NoDisplay` left out unless they are the default. The
  default comes from `xdg-mime query default` and is set with `xdg-mime default`, which
  writes `~/.config/mimeapps.list` as Nemo and Nautilus do, so all file browsers agree.
  Programs with `Terminal=true` start in `x-terminal-emulator`.
  - In the properties: "Change …" lists the programs, each with "Make default".
  - `OpenWithDialog` lists the same programs (the default picked), with "Always open …
    files with it"; a command of one's own is still possible below. Opening needs the
    right to read the file (`ScopeApi.open_with_app`).
- Not yet: properties from the folder tree's menu, and of several entries at once.

At the top, what SEITON says: who may do what here (read from the ACLs, with buttons to
`AclRoleDialog` / `AclPersonDialog` for those who may change rights), the project it
belongs to, its tags.

Below: name, type, size (for folders counted in the background), created/modified,
location, default program (change it via `OpenWithDialog`).

Folded: owner, group, Linux rights (rwx table), as in Nautilus. Changing them needs to be
the owner; Scope never asks for root.

On drives without Linux rights (FAT, exFAT, NTFS, network shares) the folded part says
"This drive has no Linux rights" instead of a table that changes nothing.

Tests: the facts from `scope_api` (new `entry_properties(path)`), chmod on a temp file,
the FAT case with a fake `statvfs`/mount type.

Decided (2026-12-29):
3. The Linux rights can be changed in the dialog (by the owner, never as root).

## Step 3 – Drives (built 2026-12-29)

As built:
- Where (decided by the user 2026-12-29): both a drives button next to C (a dot while a
  removable drive or a network place is there; a popup with the drives, free space as a
  thin bar, ⏏, and "Connect to server …") and "This computer" behind a ⌂ before the first
  folder of the path (tiles: home, projects, every drive, "Connect to server …"; it lies over
  the file list and goes with the next place).
- GIO: `core/drives_gio_helper.py` runs with the system's Python (`python3-gi`; the
  installer brings it and GTK's typelib), not in SEITON's venv: PyGObject from pip would
  need a compiler and the GObject headers. It is standalone (imports nothing of SEITON), run
  with `-I`. `watch` writes the list as one JSON line now and after each change (several
  signals for one stick: one line), and ends when its stdin closes. `mount`, `unmount`,
  `eject` and `connect` run it once; passwords come from `Gtk.MountOperation`, the desktop's
  dialog.
- `core/drives.py`: parsing, free space (`statvfs`; refreshed in the background when the
  popup or the page opens, a network place that hangs cannot freeze the window), sorting
  (removable, network, disks, others), SEITON's own mounts left out (the "Perspektiven"
  FUSE drive, by its mount source).
- `apps/Scope/drive_watch.py` (`DriveWatch`): the helper as a `QProcess`, restarted three
  times if it dies; without a system Python with GIO the list stays empty and the popup says
  why. The tests never start it (`SEITON_DRIVES=none`, conftest.py).
- Ejecting while Scope is on the drive: Scope goes to the folder above it first. A drive
  that disappears while Scope is in it: Scope goes to the folder above its mount point.
- Tried here only with the list (no stick at hand); mounting, ejecting and connecting are
  tested against a fake helper. To try for real: the VMs (seiton-mint27,
  seiton-fedora-kde) or a stick.

Plan:

Mounting is left to the desktop: GIO (`Gio.VolumeMonitor`, UDisks2 behind it) on Cinnamon,
GNOME and Xfce; on KDE Solid/UDisks2 – GIO works there too when installed, so GIO first.
Scope only shows and asks.

- A "Drives" section in the folder browser: USB sticks, disks, network places, with free
  space as a thin bar and an eject button.
- Click on an unmounted drive mounts it (`mount_enclosing_volume` / `volume.mount`);
  passwords (LUKS, SMB) are asked by the desktop's own dialog (`Gio.MountOperation`), never
  by Scope.
- "Connect to server…": one field for `smb://`, `sftp://`, `davs://` – then the same GIO
  call; the place shows under `/run/user/<uid>/gvfs/`.
- A drive that disappears while open: Scope goes to the folder above it, as with a deleted
  folder.

Projects on drives: a project on a USB stick is shown like any other; its time log and
ACLs travel with it. Scope does not index unmounted drives.

X11/Wayland: no difference; drives are D-Bus, not display. KDE: the drive list comes
through a small backend interface next to `desktop_backends/`, GIO first, Solid only if
GIO is missing.

Tests: the drive list and actions against a fake volume monitor (GIO objects stubbed);
one optional real test with a loop device is left out of the normal run.

Decided (2026-12-29):
4. Network places are shown in the same "Drives" section as USB drives.

## Step 4 – The rest, each on its own when wanted

- Archives: context menu "Compress…" (zip, tar.gz) and "Extract here" through Python's
  `zipfile`/`tarfile`/`shutil.unpack_archive`; for other kinds the desktop's
  `file-roller`/`ark` if installed. Extracting checks every path stays inside the target
  (no `../` escapes) and asks on conflicts as in step 1.
- Preview pane (built 2026-12-29): F7 or the button under the list/tiles switch opens a
  pane at the right of the file list. It is off by default; open or closed and its width
  (dragged at its left edge) are remembered (Scope.conf: filesPreviewOpen,
  filesPreviewWidth). It shows the last selected entry: pictures (Qt's image formats),
  the first page of a PDF (pdftoppm, 1200 px, cached under ~/.cache/seiton/preview),
  Markdown rendered by Qt itself (relative pictures resolve next to the file), text files
  as they are (up to 64 KB, UTF-8 or else Latin-1, with a note when cut), a folder's
  number of entries. Anything else says there is no preview. What a file is goes by its
  name, and unknown names by a look at the first 8 KB (no NUL, valid UTF-8 = text).
  It is read in the background, newest request wins. Code: `core/file_preview.py`,
  `PreviewPane.qml`, `previewPane*` in `main.qml`, `requestPreview`/`previewReady` in
  Scope.py. ("filesPreview*" in main.qml is the older hover preview of folders.)
- Filter while typing (built 2026-12-29): Ctrl+F opens a field over the file list and
  shows the files panel if it was hidden. What is typed narrows the shown folder to the
  names holding every typed word, in any order, case and accents ignored ("uber" finds
  "Übersicht"). It works together with the tag and ACL filters. The arrow down or Enter
  leads into the list onto the first entry, and the filter stays while one works there.
  Escape or ✕ empties and closes the field. A new folder starts unfiltered. The search
  (magnifier) still searches deeper. Code: `nameMatchesFilter` in `js/FormatUtils.js`,
  the field in `FilesPanel.qml`, `filesNameFilter` in `main.qml`.
- Links: "Make link" (symlink) in the context menu.
- Tabs and bookmarks: Scope already has two Scopes side by side and the recent projects;
  tabs only if the user misses them.

## Order

1. Copy, undo, keyboard – daily work, and copy carries the ACL questions everything else
   reuses.
2. Properties – small, and it makes the ACLs visible.
3. Drives – needs GIO in the venv (`PyGObject`) or a `gio` subprocess; decide then.
4. The rest, one at a time.

Each step: design section here first, then tests, then code, then one commit.
