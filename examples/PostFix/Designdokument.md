# PostFix Design Document

## Purpose
This document helps new contributors quickly understand PostFix:
- architecture and module boundaries,
- runtime flow,
- design principles for safe changes.

PostFix is a focused Markdown editor from SEITON's workshop (SEITON runs without it), optimized for fast reading/editing and project-aware tag workflows.

## Product Goals
- Fast time-to-first-readable-content.
- Editing like Obsidian: CodeMirror 6 with a live preview.
- Strong Markdown compatibility.
- Obsidian-friendly tag color interoperability.
- Predictable behavior with incremental, low-risk evolution.

## Design Principles

### 1) Fast First Paint
Render readable content first, then initialize non-critical UI/context.

### 2) Editor-Centric Interaction
Core editing logic belongs to the editor module, not to window orchestration.

### 3) Explicit Tag Pipeline
Tag extraction, scope sync, and color-registry writes are separate steps with clear ownership.

### 4) Safe Refactoring
Small modular steps, compile checks, and smoke tests after each step.

### 5) Interoperability Over Lock-in
Use portable, file-based formats and compatible registry structures.

## Current Module Architecture

### Window and program
- `main.py`: `PostFixWindow` (one window per note) and the app; wires the note, sidebars,
  toolbars and the mixins; lifecycle (save, print, open in another program).
- `single_instance.py`: one PostFix for all notes (below).
- `cli.py`: arguments and start.

### The text
- `editor_host.py`: the one editor of a PostFix, CodeMirror 6 in a QtWebEngine page, moved into
  the note being edited (below). The editor itself lives in `codemirror/src/editor.js`, built
  into `codemirror/dist`.
- `light_render.py`, `light_view.py`: the light rendering a note shows while the editor is
  elsewhere, drawn by Qt line for line like the editor (below).
- `smart_editor.py`: the note's text widget: keeps the document, finds tags and colour
  definitions in it, hosts the editor or the light rendering. Its own line editing is the old
  editor, only with `SEITON_POSTFIX_EDITOR=line`, until it goes.
- `live_file.py`: changes from outside while a note is open (three-way merge, below).
- `markdown_render.py`: Markdown helpers; `metadata.py`: front matter.

### Sidebars and the rest
- `ui_panels.py`: widgets: `TagSidebar`, `ACLSidebar` (who may access the note: roles and people
  with their rights), `BottomToolbar`.
- `window_acls.py`: the ACL sidebar's behaviour: reading the rights, editing them where one may
  (`change`).
- `window_tags.py`, `tag_registry.py`: tags of the note, the project's tag list
  (`.seiton/Tags.md`), the Obsidian-compatible colour registry.
- `window_layout.py`, `window_theme.py`: layout and colours of the window.
- `exercise_links.py`: links of the tutorial (below).

## Runtime Flow (High Level)
1. A start hands its note to the PostFix already running, or becomes it (`single_instance.py`).
2. `PostFixWindow` shows the note at once in its light rendering.
3. A click or a key loads the editor into the note (once per PostFix, about 0.5 s); typed text
   comes back through `changed` and goes through the usual save.
4. Tags and colour definitions found in the text update the sidebar, the project's tag list and
   the colour registry (`window_tags.py`).
5. Every save merges first with what changed on disk meanwhile (`live_file.py`).

## Data and Config Model

### Document Level
- Markdown content (+ optional frontmatter, kept by PostFix; the editor sees only the body).
- Inline color definitions parsed as UI "color chips".

### Project Level
- `.seiton/Tags.md` as scope tag list/filter.
- Missing document tags can be added into scope automatically.
- `.seiton/ACLs.md`: the rights shown and edited in the ACL sidebar.

### Vault Level
- Obsidian-compatible tag color registry structures.
- Tag color changes write back to registry data.

## One PostFix For All Notes

`examples/PostFix/single_instance.py`, decided 2026-11-03 (the new editor in QtWebEngine costs about
300 MB per program; one program shares it):

- A later start (Scope, a double click, an exercise link) hands its note to the PostFix already
  running and ends - in plain Python before loading Qt, in about half a second. The running
  one opens the note in a window of its own, or brings its window to the front.
- One PostFix per user, display and settings folder (`XDG_CONFIG_HOME`): tests and test
  harnesses with settings of their own never reach the user's. `SEITON_POSTFIX_SINGLE=0` turns it off (the former `MYOS_` name is still read).
- Security: the connection lies in the user's private runtime folder (`$XDG_RUNTIME_DIR`,
  owner-only socket); only existing `.md` files are taken.
- A note not there yet is made empty in its folder; one in a folder that is not there is an
  error of the start (no folders are made). A note the running PostFix refuses ends the start
  with an error too: a second PostFix never takes over the connection of one that answers.
- A closed note's window is really gone (`WA_DeleteOnClose`); the program ends with the last.
- On SIGTERM ("Bin fertig" on the test machine) every note is closed as by the user: pending
  edits saved, the connection removed.
- Exercise links: one handler for all windows, which hands each click to the window it came from.

## One Editor For All Notes

`examples/PostFix/editor_host.py`, the editor since 2026-11-07 (`SEITON_POSTFIX_EDITOR=line` brings back the
old line editor of `smart_editor.py` until it goes). Measured: every
further CodeMirror page costs 40-80 MB and leaks some when dropped; moving one page between
windows takes 40-120 ms. So one page serves all notes of a PostFix:

- A note that is only read never loads the editor: it shows its light rendering (below). A
  click or a key in the text loads it (about 0.5 s, once) - the cursor at the letter clicked,
  what was typed meanwhile typed in; a link clicked is followed without it. Once loaded, the
  editor follows the window activated (moved after the activation event: moved during it,
  QtWebEngine crashes in X).
- Every note keeps its own text, cursor, selection and undo history in the page (one
  CodeMirror state per note); changes from outside go into that state without being reported back
  as typing.
- PostFix keeps the front matter; the editor only sees the body. Typed text goes through the
  usual save (merge with changes from outside, conflict copy).
- Links in the editor: notes open in the same window, other files with their program, `seiton:` links
  as exercise links.
- The editor leaves a note before it is deleted (window closed or deleted), so it lives on for
  the others; the page itself is deleted before Qt ends (otherwise QtWebEngine crashes on exit).

### The light rendering (`light_render.py`, `light_view.py`)

What the editor shows with the cursor elsewhere, drawn by Qt (a QTextBrowser): line for line
like CodeMirror (an empty line is an empty line), Markdown marks hidden, the editor's fonts,
sizes, colours and widths. Measured against the real editor side by side in Xephyr (screen
photos, line by line): text lines within 0-1 px, same line breaks. What it took:

- One font for both sides, resolved by PostFix (`system-ui` may resolve differently).
- Qt sets text at the top of a line, the browser centres it: each line moved by the difference;
  Qt knows no negative margins, so the line before gets shorter instead.
- The browser lays out in 64ths of a pixel (26.4 -> 26.390625 px per line).
- CodeMirror wraps with `white-space: break-spaces`: a zero-width break after every space makes
  Qt count a space at a line's end too.
- Code backgrounds, quote bars and rules painted over the full line; check boxes drawn as the
  browser's; tables, empty cells, pictures (as high as the line) measured one by one.
- The editor page gets PostFix's scroll bar, so both have the same width to lay out in.

Switching keeps the place: the rendering hands its first line in view (and its offset) to the
editor, the editor reports its own back while scrolling; the rendering takes it over when the
editor leaves.

## Changes From Outside

A note open in PostFix may change on disk meanwhile (another program, a sync, Scope, a test
machine's reset). `examples/PostFix/live_file.py`, decided 2026-11-03 after PostFix wrote its older copy
of lesson 7 back on closing:

- PostFix watches the note (and its folder: many programs replace a file instead of writing it).
- Without unsaved edits a change from outside shows at once, like in Google Docs.
- With unsaved edits both are merged line by line against the version both started from
  (three-way merge): a moved window (its place lives in the note's front matter) and a paragraph
  added elsewhere both survive.
- A real conflict (the same lines changed differently): the file keeps the version from outside,
  PostFix's own goes beside it as "<name> (Konflikt).md", and a short notice says so.
- Every save reconciles first; a note moved or deleted elsewhere is not written back: what was
  typed goes beside it as "<name> (Konflikt).md" and the window goes on with that copy.
- Typed text is never dropped quietly: if neither the note nor a copy beside it can be written
  (no write right, the folder gone), closing asks first.

## A Note's Name

The name field at the top renames the note; its first heading (and `title:` in the front
matter, where there is one) follows.

A new note takes its name from its first heading (decided 2026-12-26). Scope makes
"Neue Notiz.md" ("New Note.md") with that heading; what the heading becomes is the file's name:

- Only while the note is new: its name and its first heading are still the ones Scope gave it
  when the window opens.
- When the heading is done: Return at its end, or the next change outside it (text below) -
  never a pause alone, never with every letter (decided 2026-12-27: a name fixed by a pause
  ended the heading too early). As long as the note stays open in that window, a later change
  of the heading follows, done again. Closing the window (or opening another note in it) names
  it with what the heading says then; from then on the name stays, whatever the heading says.
- Renamed, the note stays the same note to the editor (EditorHost.rename): its cursor and undo
  history stay - shown anew, the cursor jumped to the end, out of the heading.
- Named in the name field, the heading no longer renames.
- The same checks as the name field (write right, rules waiting for the name); a name already
  taken or refused is said once and the old name stays. "/" in the heading becomes "-".

Renamed elsewhere (Scope) while it is open, the note is followed under its new name: found in
its folder by its device and inode (PostFix writes in place, so they stay) and by its text (an
inode is given again at once: a note deleted elsewhere is never "found" in another file). The
old name is not written again, and a note named so is named - its heading no longer renames it.
Moved to another folder or deleted, what was typed is kept beside it as before.

## The Window's Place

The window's size and place live in the note's front matter (`window_width_px`,
`window_height_px`, `window_x_permille`, `window_y_permille`) and are no change of the user's:

- Saved quietly where the note can be written, else simply not kept - a note one may only read
  (write-protected, a read right only) gives no notice, no copy and no question on closing.
- With typed text waiting to be saved, the place goes with it.
- A change from outside is taken in first; the place never writes over it.
- Front matter that is no YAML (`title: Notiz: Wichtig`) is left as it is: nothing is put before
  it (it would become text of the note), and a notice says that the window's place, the colour
  and the style are not kept there.

## Exercise Links (Learning SEITON)

A lesson says `[▶ Übung öffnen](<seiton:open?scope=Urlaub 2025&files=Urlaub 2025>)`: a click
opens Scope in the exercise folder (`scope=`) and, if the exercise needs it, the desktop's
classic file browser (`files=`, via `xdg-open`) - with wmctrl (X11) Scope on the left half of
the screen, the file browser on the right. `examples/PostFix/exercise_links.py`, decided 2026-10-26:

- PostFix registers the handler for `seiton` (and the former `myos`, so old notes keep their links) itself (`QDesktopServices.setUrlHandler`); nothing
  on the system changes, so these links work in PostFix only (Obsidian shows dead links).
- Folders are relative to the note shown (lesson links move the preview on to other notes).
- Security: only folders inside the note's own folder; absolute paths and `..` are refused.
- Every click opens a new Scope window (Scope has no single-instance mode yet).

## Note Style and Thumbnail Rules

PostFix stores note style intent in frontmatter and the thumbnail pipeline consumes the same semantics.

### Manual style selection (preferred)
- Canonical key: `note_style`.
- Legacy fallback key: `myos_note_style` (read for compatibility, written back to canonical key).
- Explicit style always wins over autodetection.

### Conservative autodetection policy
Autodetection is intentionally narrow and predictable:

1. If file path is inside `/.seiton/`, style is `config`.
2. Else if content looks like a long structured dialog, style is `chat`.
3. Else line-count thresholds apply:
   - fewer than 10 content lines -> `postit`
   - fewer than 100 content lines -> `sheet` (A4-like)
   - 100 or more content lines -> `notebook`

No other styles are auto-selected by default.

### Why these rules
- They are deterministic and easy to reason about.
- They map visual density to document size.
- They keep "smart" behavior limited, so users can still trust what happens.

## Contributor Rules of Thumb

### Put new code where responsibility already exists
- Editing behaviour -> `codemirror/src/editor.js` (in the page), `editor_host.py` (between page and window)
- How a note looks while not edited -> `light_render.py` / `light_view.py`, measured against the editor
- ACL sidebar -> `window_acls.py`
- Tag sync/registry behavior -> `window_tags.py` / `tag_registry.py`
- Pure widget behavior -> `ui_panels.py`
- Window visuals/layout -> `window_theme.py` / `window_layout.py`
- Cross-module wiring only -> `main.py`

### Avoid
- Re-centralizing logic into `main.py`.
- Mixing data parsing into visual widgets.
- Large multi-concern refactors in a single commit.

## Minimal Smoke Test Checklist
- Open markdown file.
- Verify top-panel drag-to-move and window controls.
- Verify editing: a click loads the editor at the letter clicked, switching notes keeps each note's cursor and undo.
- Verify tag sidebar reflects document tags.
- Verify color chip click/double-click behavior.
- Verify style selector persists via frontmatter `note_style`.
- Verify thumbnail style thresholds:
  - 9 lines -> post-it
  - 10 lines -> A4 sheet
  - 100 lines -> notebook
- Verify files inside `/.seiton/` render as config style.
- Verify save, close, reopen persistence.
- Verify startup remains fast.

## Definition of Done for Changes
A change is acceptable when:
- no functional regressions in core flows,
- module boundaries are clearer or unchanged,
- startup/editing responsiveness is not degraded,
- the change location is obvious to the next contributor.
