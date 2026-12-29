---
window_width_px: 900
window_height_px: 650
window_x_permille: 78
window_y_permille: 44
note_style: cloud
---
# SEITON Design Document

Seiton (整頓) is Japanese for order: a place for everything, and everything in its place. That is exactly the idea of SEITON: an order that is easy to understand, one that anyone can grasp and use right away.

Until November 2026 the project was called MyOS; in some places that name still appears.

## Purpose
This document is the practical entry point for contributors. It explains:
- what SEITON is trying to achieve,
- how the current codebase is structured,
- which design principles should guide new changes.

The goal is fast orientation and consistent decisions.

## Product Direction
SEITON is a project-centric environment. It treats project context as a first-class concept rather than an afterthought on top of generic folders.

Key ideas:
- Human workflows are project-shaped, not file-shaped.
- Structure should evolve with usage, not be fully fixed upfront.
- Existing Unix tooling should continue to work.
- System behavior should be understandable and recoverable.

## Two Paradigms
SEITON rests on two ideas (written down 2026-12-10). Both come from the same school: the Toyota
Production System, which gave us 5S (seiri, seiton, seisō, seiketsu, shitsuke). The design
principles below follow from them.

### 1) Seiton (整頓): everything has its place
A place for everything, and everything in its place. A project, a folder, a file, a tag, a right:
each has one place where it belongs and where one finds it again.

### 2) Just in time: everything starts small and grows with the need
Toyota's rule for just in time:

> 必要なものを、必要なときに、必要なだけ
> *hitsuyō na mono o, hitsuyō na toki ni, hitsuyō na dake*
> What is needed, when it is needed, as much as is needed.

Toyota meant parts on the line; in SEITON it is features. A project starts as a folder like any
other, as simple as Nautilus. Tags, rights, templates, clouds come when someone needs them, not
before. Its opposite Toyota calls 無駄 (*muda*), waste, and the first of its seven wastes is
overproduction: making what nobody needs yet. In software that is buttons, menus and settings for
what nobody uses.

### Seiri (整理): the S before seiton
The first S of 5S is seiri: sort out what is not needed. It stands right before seiton, and
together they are the two paradigms: *seiri*, only what is needed; *seiton*, and that has its
place. Paradigm 2 is seiri thought over time: what is not needed today is not there yet.

Progressive Disclosure (principle 1 below) is how paradigm 2 shows in the interface.

## Core Design Principles

### 1) Progressive Disclosure
Start simple. Reveal complexity only when needed.

Implications:
- New users get low cognitive load.
- Power users can still access advanced behavior.
- UI and filesystem views should avoid unnecessary noise.

### 2) Explicit Over Magical
Automation is welcome, but behavior must be predictable.

Implications:
- Deterministic transforms.
- Clear naming for generated/derived structures.
- Avoid hidden side effects across unrelated components.

### 3) Local-First and File-First
Project state lives in files that can be read, versioned, and audited.

Implications:
- Prefer Markdown/YAML/JSON over opaque storage.
- Keep metadata colocated with projects when practical.
- Preserve interoperability with external tools.

### 4) Backward-Compatible Evolution
Refactors should preserve behavior unless a change is intentional and documented.

Implications:
- Small, testable steps.
- Migration paths when formats or APIs change.
- Avoid "big bang" rewrites.

### 5) Modular Boundaries
Organize code by responsibilities, not by convenience.

Implications:
- UI composition, theme logic, tag context logic, and editor behavior should be separable.
- Shared logic should move to modules once patterns stabilize.
- Main entrypoints should orchestrate, not contain most logic.

## Current Architecture Overview

SEITON is the core with its tools, and a few pieces from the workshop beside it. Each part has
its own design document; this one only shows how they fit together.

| Part | What it is | Design documents |
|---|---|---|
| `core/` | the logic: projects, templates and embryos, ACLs, tags, filters, perspectives, trash, export/import, time tracking, colours; no Qt | `core/Dokumentation/` (one `Designdocument X.md` per topic) |
| `cli/` | the command `seiton` (`cli/seiton.py`) with its tools: ls, project, tag, acl, edit, filter, export, import, drive | `cli/Dokumentationen/CLI.md` |
| `daemon/` | the session daemon: the lens shared by the programs, the FUSE drive "Perspektiven", the clock | `core/Dokumentation/Designdocument Perspectives.md`, `… Perspective Resolver MVP.md`, `… Time.md` |
| `apps/Scope/` | the file browser (QML) with its settings on the back | `apps/Scope/README.md`, `apps/Scope/Designdocument Setup.md`, `apps/Scope/Colour inventory.md` |
| `apps/Headline/` | the line at the top edge of the screen; the minimal view M of Scope as a tool of its own | `apps/Scope/Designdocument Headline.md` |
| `apps/Time/` | the screen of the time tracking | `core/Dokumentation/Designdocument Time.md` |
| `cloud/` | Nextcloud: the app `seiton`, the core as a service beside it | `cloud/nextcloud/Designdocument SEITON Core Service.md`, `cloud/nextcloud/README.md` |
| `installer/` | installing for one user (`install.sh`) | `installer/thumbnailer.md` (Markdown previews) |
| `examples/PostFix/` (workshop) | the Markdown editor, editing like Obsidian | `examples/PostFix/Designdokument.md` |
| `examples/SunTree/` (workshop) | the folder fan for quick dropping | `examples/SunTree/Designdocument Krone.md` |

The rule between them: logic goes into `core/` (testable without a screen), the programs only
show it and hand on what the user does. The programs talk to each other through the session
daemon (`daemon/`), never directly.

## Data and Configuration Model

### Project-Level
- A project is a folder with `.seiton/Project.md`; everything SEITON keeps about it lies in its
  `.seiton` folder (`core/Dokumentation/Designdocument Projects.md`).
- `.seiton/Tags.md` is used as project scope tag filter/list.
- New document tags can be synced into scope tags.
- Scope tag changes can trigger propagation hooks through `core.project` signaling.
- `.seiton/ACLs.md` holds the project's rights. Why the plural, although it is one file (asked
  2026-11-15): technically every object has its own ACL (every file and folder in Linux and
  Windows, every path with rules in Nextcloud), and this file describes the ACLs of many
  folders at once; SEITON also turns it into rules per path. So the name stays. If it is ever
  renamed, then to a name a layperson understands (`Rights.md`, `Access.md`), not for one
  letter. Old projects would need a time in which both names are read, as with MyOS.

### User-Level
- Settings in `~/.config/seiton/seiton.conf` (`core/settings.py`), colour schemes beside them in
  `~/.config/seiton/schemes/`, templates in `~/.seiton/Templates`.

### Document-Level, Vault-Level
- Front matter, colour definitions and the Obsidian-compatible tag colour registry are PostFix's:
  `examples/PostFix/Designdokument.md`.

## Installation: where SEITON lives (stages 1 and 2 built 2026-12-27)

SEITON is still a project under development, but it runs every day: the clock counts, the
Headline is always on screen. So the installed program and the repository it is developed in
part ways.

### Why: the code runs from the repository

The installer already puts most things where Linux expects them (XDG): the Python environment
in `~/.local/share/seiton/venv`, the launchers in `~/.local/bin`, menu entries and icons in
`~/.local/share`, settings in `~/.config/seiton`, state in `~/.local/state/seiton`. The code
itself does not move: the launchers start it straight from the repository. That costs:

- **Moving the repository breaks SEITON.** On 2026-12-26 the projects moved from `~/Dokumente`
  to `~/Projekte`; every launcher still pointed at `~/Dokumente/SEITON`, and nothing would have
  started at the next login until the installer ran again.
- **Unfinished work goes into service.** Several sessions work on the repository at once. Each
  restart of the Headline, the clock or Scope runs whatever the working tree holds at that
  moment, half-done changes and red tests included.
- **No known-good state.** There is no version to rely on and none to go back to.
- **The clock's sandbox sees the repository.** It hides the home and brings back the code
  (`core/sandbox.py`, "keep"). With the code inside a project that is the whole repository,
  its `0_Admin` included, more than the clock needs.

### Where it belongs

Not in a visible `~/Programme` (a Windows habit): the home shows the person's work, a tool lies
where it is not seen. That is seiton itself. `~/Projekte/SEITON` is a project being worked on;
the installed SEITON is a tool.

| What | For one person | For everyone (later) |
|---|---|---|
| Program | `~/.local/share/seiton/app/<version>/` | `/opt/seiton/` or a package under `/usr` |
| Launchers | `~/.local/bin/` | `/usr/local/bin/` |
| Python environment | `~/.local/share/seiton/venv/` | inside the package |
| Settings, state | `~/.config/seiton/`, `~/.local/state/seiton/` | the same, per person |

### Stage 1: an installed version beside the repository

- **Installing copies a checked state.** `./install.sh` copies the code of a commit (a tag for a
  release, otherwise `HEAD`) to `~/.local/share/seiton/app/<version>/`: `apps/`, `core/`,
  `cli/`, `daemon/`, `examples/`, `assets/`, `templates/`, `installer/` (some 7 MB). Never the
  working tree: uncommitted changes, `SEITON_Test`, `.git`, `docs/` and the tests stay behind.
  `<version>` is the tag, else the date and the short commit (`2026-12-26-738372c`).
- **The launchers point at the copy**, through a link `~/.local/share/seiton/app/current` that
  is switched last, so a start never sees half a copy. Menu entries, autostart, the applet and
  the clock's widget registration all go through the launchers and need no change.
- **Updating is installing again.** The old version stays; going back is switching `current`
  (`./install.sh --back`). The last three versions are kept, older ones are removed - but none
  a program still runs from (2026-12-29): it reads files of its version later on, too. The
  launchers follow `current` before they start, so a process names its version; an old one goes
  at the next install after its programs ended.
- **Running programs are not touched.** After an update the installer says which programs run
  the old version and restarts them only when asked, the clock first (it writes its stretch).
- **Development mode.** `./install.sh --dev` makes the launchers start the repository, as today,
  for trying out a change in the real desktop. The installer says which mode is in force, and
  the setup page shows it beside the version.
- **The sandbox keeps the copy**, no longer the repository: the clock sees its own code and
  nothing of the project SEITON. No change was needed: `cli/seiton_clock.py` keeps the folder of
  its own file, resolved through `current` to the version.

Built in `installer/seiton_install.py` (tests: `installer/tests/test_install_versions.py`);
which SEITON runs, `core/installed.py`, shown on the Headline's settings page. On 2026-12-27 a
test that answered every question with yes stopped the real clock and the Headline through the
restart step: every installer test now runs behind a guard (`installer/tests/conftest.py`) that
never lets it see, stop or start a real program.

### What was checked before building

- **Nothing writes into the program's folder.** The compiled translations (`*.qm`) are in the
  repository and are copied; nothing compiles at start. Python's `__pycache__` is laid down
  with the version (`compileall` at install time), so no program writes it later.
- **Paths into the repository.** Code finds its files beside itself (`Path(__file__)`), which
  works in the copy. Runtime code names `docs/` and `SEITON_Test` only in comments; the tests
  stay in the repository and run there.
- **The venv's requirements** come from the copied `installer/requirements*.txt`, so a version
  brings the packages it was tested with.
- **Templates** (`~/.seiton/Templates`) keep coming from the copy as today.

### Stage 2: the version is SEITON's package

- **A package of its own.** `setup.cfg` (with `pyproject.toml` for the build system) makes
  SEITON a Python package; `MANIFEST.in` carries everything of the parts beside the modules
  (QML, icons, translations, the templates with their `.seiton` folders and `.gitkeep`), the
  tests stay behind. A test builds the repository and checks that every committed file of the
  parts is in the package. The metadata stays in `setup.cfg` so that it builds with the
  setuptools of Ubuntu 22.04 (59) as well, which knows no `[project]` table.
- **The names stay.** `core`, `cli`, `apps`, `daemon` and the rest stay top-level names as in
  the repository: they live in SEITON's own venv only and collide with nothing there. A
  package `seiton.*` would have meant changing every import across the repository while
  several sessions work on it (decided 2026-12-27).
- **Entry points instead of launcher scripts.** `seiton`, `seiton-headline`, `seiton-time`,
  `seiton-clock` and `seiton-postfix` are the package's console scripts (`cli/entry.py`). Each
  runs its script as a script (`runpy`, its folder first on the path, its file as `argv[0]`),
  so the programs find their neighbours and their files as before and needed no change. The
  launchers in `~/.local/bin` stay: they follow `app/current` and start `bin/<entry point>` there.
- **A wheel per version** (decided 2026-12-27). The installer builds the package from the
  commit with `pip install --no-deps --no-build-isolation --target app/<version>/`: the modules,
  the files and `bin/` with the entry points. The packages it needs stay in the one venv (690 MB,
  mostly PySide6), so `current`, the three versions and `--back` work as in stage 1. A path file
  in the venv (`seiton-app.pth`) puts `app/current` on Python's path; switching `current`
  switches the code the entry points import. A commit without the package files is no version.
- **Development mode is `pip install -e`.** `./install.sh --dev` installs the repository
  editable into the venv, the launchers start the venv's entry points. The path file goes first:
  with it pip would take the installed version for the one to replace and remove its files.
  The way back (a version, `--back`) uninstalls the editable repository, path file away first.
- **setuptools 70.1 or later in the venv**, brought up to date before building: older ones
  build no wheel without the package `wheel`, and install editable only from 64 on.
- **Running programs are found by their entry point** too (`python …/bin/seiton-clock`).
- **Unchanged:** the clock's sandbox keeps the version's folder (it starts its daemon by path with
  `PYTHONPATH`), the thumbnailer and SunTree are started by path from the version.

Built in `installer/seiton_install.py`, `setup.cfg`, `pyproject.toml`, `MANIFEST.in`,
`cli/entry.py` (tests: `installer/tests/test_install_versions.py`, `cli/tests/test_entry.py`).
Every installer test builds with a stand-in for pip (`installer/tests/conftest.py`); two build for
real, into a temporary folder.

### Later stages (not decided)

- **Stage 3:** for other people a Flatpak or a `.deb`, system wide, updated by the package
  manager.

## Contributor Guidance

### Where to Put New Logic
- Rules, file formats, anything that decides: `core/`, with a test in `core/tests/unit`.
- What the user sees: the program's QML and its backend (`apps/Scope/Scope.py`, `apps/Headline/`, …), which
  only call the core.
- Between programs: the session daemon (`daemon/`).
- Inside PostFix: see its own design document.
- UI strings are English in the code; German comes from the `*_de.ts` files
  (`scripts/update_translations.py`).

### What Not to Do
- Do not re-centralize large feature logic in an entry point (`main.qml`, `main.py`).
- Do not mix parsing/business logic into pure UI widget classes.
- Do not break existing save/sync flows without explicit migration notes.

### Safe Change Pattern
1. Look first, then write a test that fails (TDD).
2. Make one focused change.
3. Run the tests from the repository root (`python3 -m pytest`, or one folder) and a minimal smoke test.
4. Commit in small increments; only then proceed to the next step.

This is especially important because large PySide refactors can create transient crash-prone states.

## Scope Drag-and-Drop Status

Current Scope behavior is intentionally conservative and safety-oriented.

### Implemented
- Multi-selection in `FilesPanel`:
  - `Ctrl+Click` toggles item selection.
  - Rectangle selection (marquee) on free panel area.
- Batch drag payloads from current selection.
- Drop targets in Scope folder views and file panel folders.
- Batch move backend with structured result reporting:
  - `moved`
  - `skipped`
  - `errors`
- Safety prompt only when at least one moved item is a folder.
- Human-readable post-move report messages (English).

### Interaction Policy
- File-only moves execute directly (no confirmation dialog).
- Folder-involved moves require confirmation.
- Moving into invalid targets is blocked and reported.

### Follow-up Refinement Targets
- Optional OR/AND toggle visibility polish in the tag rail if needed.
- Additional UI affordances for move progress and undo strategy.
- Broader integration tests for mixed source payloads (folders + files).

## Minimal Smoke Test Checklist
- Start Scope on test data (not on one's own projects): rows, embryos, a drop on an embryo bears it.
- Put a lens on (double click on a SEITON folder), move to another project, take it off.
- The Headline shows the project and its standard folders; the clock counts.
- Open a note from Scope (PostFix, or the editor set on Scope's back).
- Verify startup still feels fast.

## Design Quality Bar
A change is "good enough" when:
- behavior is at least as stable as before,
- module boundaries are clearer after the change,
- startup and interaction latency do not regress noticeably,
- a new contributor can find the right place to modify behavior in under a few minutes.

## Ideas from FreeDMS (not decided)
FreeDMS (https://github.com/Palmstroemen/FreeDMS, 2016) was the first attempt at SEITON, built
from shell scripts and `.desktop` buttons placed in the folders. Much of it lives on in SEITON:
standard folders, embryos instead of empty folders, X-ray, folders as lenses for roles and
programs, project-specific desktops (Desk). The ideas below are not in SEITON yet. They are
collected here to think about, not to build (2026-11-15).

### 1) A folder says what belongs in it
In FreeDMS every standard folder had a `Read.me`: what goes here, what does not, and where it
goes instead (for example, `_finance` said that private time sheets and expenses go into the
person's own folder in `_team`). Hierarchies are never quite consistent: do insurances belong
to finance or to legal? The answer stood where the question comes up.
- In SEITON: a short `About.md` in the template folder's `.seiton` (beside its icons), not a
  visible file in every folder. It would be inherited like the folder itself.
- Where it is shown: as a tooltip on folders and embryos in Scope and SunTree. It matters most
  at the moment of dropping something, before the folder exists.
- "Not here, but in …" could become a link that leads straight to the right folder.

### 2) Ending a project: Keep and archive
FreeDMS had `_keep_this` folders throughout the project. Whatever was worth keeping (the best
pictures, a finding, a piece of documentation) was gathered there, during the project or just
before its "funeral". ARCHIVE THIS PROJECT copied everything kept into the parent project's
`_check_this` folder to be looked through, packed the project into a zip and removed it.
- SEITON has export (zip), trash and "a project becomes a folder again", but no end of a
  project. A project's life has no last step yet.
- In SEITON, "keep" could be a tag instead of extra folders. When a project is closed, what is
  tagged keep goes to the parent project for review. The rest is packed, with its `.seiton` and
  ACL history, into the parent's archive (where? `9_Dokumentation/95_Archiv`?).
- Open: whether an archive can still be searched and seen through lenses, whether it can be
  unpacked to come back to life, and what happens to the rules on Nextcloud.

### 3) The admin's place: tools and a watch list
FreeDMS put the admin's tools into `_admin/_tools`: create a subproject, add or remove folders,
manage the team, find files, archive. Most of them were workarounds for a file browser that did
not know about projects; in SEITON they belong in Scope (P button, embryos) and in the CLI.
Two ideas remain:
- `_check_this`: the admin collected links to things to check regularly (time sheets, reports,
  status). In SEITON this could be a tag or a saved filter shown in `0_Admin`, without links that
  break.
- `0_Admin` as the cockpit: the project's settings (rights, templates, cloud) where a person
  looks for them, as files or a view, instead of only hidden in `.seiton`.

### 4) Vertical communication between projects
FreeDMS saw a company as a project with departments as subprojects. Reports go up, notices go
down, one level at a time. In `_admin` there were two folders:
- `_communication_to_subadmins`: seen by the admins of this project and of its direct
  subprojects, not by their teams;
- `_communication_to_subprojects`: seen by all members of the direct subprojects.

In every subproject a link `_from_top_project` pointed there. Nothing passed further down by
itself: each admin decided what to pass on to the next level.
- In SEITON this is a question of rights plus a view, not of links (links do not survive
  Nextcloud). A folder in the parent's `3_Kommunikation` is readable by the people of the direct
  subprojects. The subproject shows it in its own `3_Kommunikation` as "from the parent
  project", faint like an embryo.
- For this, `ACLs.md` would need roles like "people of the direct subprojects" or "admins of the
  direct subprojects", which it does not have today.

### 5) Team: a folder per person and roles across levels
- From the TEAM file, FreeDMS created a folder in `_team` for each person, with `_my_admin`
  (time sheets, expenses, contracts, payments). Only that person and the admin could see it.
  When someone left, their folder was packed. In SEITON this could follow `ACLs.md` `# Users`:
  a folder in `2_Team/22_Mitarbeiter` per person, with rules only for that person and the admin.
- The rights sketch had a "master": the admin of the parent project, who keeps rights in every
  subproject. Today a subproject with its own `ACLs.md` uses only that file, so the parent's
  admin is out unless listed again. Also: someone removed from a team was removed from every
  subproject (offboarding in one step), and a role for outside people.

### 6) Smaller ideas
- Browsing beyond folder borders: after the last picture of a folder, the viewer shows the next
  folder's name as a picture and then its first picture (photos sorted by year and month).
- Files that come with tags from the sender (a ticket, a bill, the terms) find their folder on
  their own: an airline's bill goes to `4_Finanz`. Today SEITON would need a person or AI for that.
- Programs as roles: a finance program gets exactly the finance folders of all projects (a lens
  for programs, not only for people), plus a small interface: "all `4_Finanz` below here",
  "save into `4_Finanz` of this project, create it if needed".



## Ideas from Deep Documents (not decided)
Deep Documents (2019-2021, a Google Docs add-on, never finished) cut large project documents
step by step into a tree of subdocuments: a section is moved into a document of its own, the
original keeps a link and a short description, and the subdocument can be folded in again. Its
motive is SEITON's: bring order into document and folder structures that have grown, and keep
it. The add-on itself is not worth reviving (an add-on has no clickable marks in the text, cannot
be found by anyone, and per-user views fight a shared document). Three of its pieces fit SEITON,
because SEITON works on files and Markdown, not on Google Docs (2026-12-05).

### 1) Every folder and document says what it is
- The `About.md` of the FreeDMS ideas (1), for every folder, not only the template's: a folder's
  own description in its `.seiton`.
- Every Markdown document has a short description: `description:` in its frontmatter. Scope shows
  it on hover, as it would show a folder's.
- From both, a generated overview of a folder: its subfolders and documents with their
  descriptions. Its natural place is `1_Info/11_Einstieg`, the page for someone new to the
  project (Deep Documents' first use case: a project folder strangers understand).
- Later, optional: descriptions written by an AI.

### 2) Links survive moving and renaming
- Scope moves and renames files itself, so it can update the links in the project's notes as it
  does it (as Obsidian does on renaming). Then broken links do not arise in the first place.
- For what happens past SEITON (terminal, Nextcloud, another file manager), a check per project:
  links without a target, documents nothing points to, documents new since a date (the last
  ties in with the recents, "core/Dokumentation/Designdocument Recent.md", not built).

### 3) A document grows into a folder
- Move a section out: it becomes a `.md` file of its own in a companion folder named after the
  document; its headings move up a level; the original keeps a link and the short description.
  Folding it back in moves its own subdocuments up a level and mends the links.
- Showing a subdocument inside the original is an embed (`![[Section]]`, as in Obsidian), so there
  are never two versions of the same text. This needs the new PostFix (CodeMirror plan).
- Exporting (the next section) puts the tree back together into one document: one PDF from many
  parts.
- The line it draws: a document grows into a folder, as a folder grows into a project and a
  project into a company ("Vision/Wie aus einem Projekt eine Firma wächst.md").
- Left out: per-user views of a document ("finance", "technology"). SEITON has lenses for that,
  on folders; sections of one document do not need them.

### 4) Links across rights
A link may point to a document in a folder with other rights: a note readable by all links to
`4_Finanz`, which only some may read. The reader sees the link but cannot follow it. That is
consistent, and SEITON needs it as soon as documents link to each other (2026-12-05).
- **The link itself may be seen:** its text is the author's, who may read both sides.
- **Nothing SEITON would fetch from the target may be seen:** not its short description on hover
  (1), not a preview, not an embed's content. Otherwise the tooltip leaks what the rights
  protect. This belongs in 1 and 3 from the start.
- **Locked and broken look the same to the reader.** Telling them apart would reveal whether a
  file exists in a folder one may not read (Nextcloud, too, shows such a file as simply not
  there). The reader sees one state, "out of your reach": pale, with a lock. Red stays for
  broken links, as in wikis, and only for whoever could see the target; the check (2) runs in the
  core service with its rights and tells the project's admin.
- A click on the lock may offer "ask for access": a message to the project's admin.
- **Embedded sections show each reader what they may read;** the others stand as "section locked".
  So the per-user views left out above come back by themselves, through the rights, with no
  second version and no setting.
- **Exporting fixes what the exporter sees.** A PDF is set in stone as one sees one's work now, to
  show it; from then on it is the exporter's to decide whom to show it. That is what exporting
  means today, so SEITON does not stand in the way (no blocking, no export per role).
- **But it says what is in it.** When the export holds parts fewer people may read than the
  document itself, a note before exporting names them: "This PDF will contain financial data
  (4_Finanz) reserved for the groups Administration and Finance. Please keep this in mind when
  handling the document." A note, not a question of permission; one click goes on.
  - It is most useful where the PDF is saved: when the target folder is read by more people than
    the parts (a PDF with 4_Finanz in `35_Kunden`, which outsiders see), the note says so.
  - Perhaps the PDF carries it too, as a line in the footer ("Contains: 4_Finanz - Administration,
    Finance"), as a "confidential" stamp did on paper.
  - Why it matters beyond the PDF: rights are usually invisible until something is refused. Here
    they show up at the moment they protect something, in plain words, and so show what they
    are worth.
- **Keeping links whole belongs in the core service,** as the reconciling of rights does: whoever
  moves a file may be unable to read the documents that point to it, so their Scope cannot mend
  those links.
- **No file of links (decided 2026-12-05).** The links are in the documents; a list of them beside
  would be a second copy that can go stale, a database to keep and to explain. SEITON looks when
  it needs to know: "The links are in the documents; SEITON looks them up when it needs them."
  - Live is fast enough, because projects keep the heaps small (measured: 183 Markdown files of
    the repository in 0.6 s, 349 in all of `~/Dokumente` in 1.7 s; one project far below a
    second).
  - Opening a document (are its links whole or locked?) and the description on hover read a file
    or a few: milliseconds. The one dear question, "who points here?", comes only when Scope
    renames; it runs in the background and ends with "3 links mended". The check (2) runs on
    demand. Scope's lists check nothing.
  - **Links by name,** `[[Budget 2027]]` as in Obsidian: such a link finds its target anywhere in
    the project, so moving breaks no link, only renaming does, and Scope renames itself. With two
    files of one name the nearest upwards counts, the rule SEITON already has for templates (the
    nearest `.seiton/Templates` upwards). Paths and ids (Deep Documents linked by id, Nextcloud
    has a `fileid`) are not needed for that.
  - Should it ever be too slow: a cache, never an original, out of sight in `~/.cache/seiton`, not
    in the project and not synchronised, to be deleted at any time without loss.

### 5) Who builds what
- **The core** (library and core service) does it once: which document points to which, whether
  a person may read a path (`core/acl_enforcement.py` has most of it), mending links on moving,
  the check, and what protected parts an export holds and who sees where it goes. Everyone else
  asks the core, so the logic exists once.
- **The CLI** is its first client, testable without any window: `seiton links check`, `seiton
  links to <file>` (who points here), `seiton index 1_Info/11_Einstieg`, `seiton export --pdf`
  with the same note the dialog will show.
- **Scope** is the largest: descriptions on hover, the folder overview, built files pale with
  "built from …", and above all mending links, since Scope is what moves and renames.
- **PostFix**: links with lock or red, embeds, moving sections out, export with the note.
- **An Obsidian plugin** (not there yet): the same in Obsidian, asking the core through its local
  interface. Markdown first: whoever uses Obsidian keeps it and still gets rights and locks.
- **Exporter and importer** (cloud sync, USB sticks): a stick knows no rights, so copying a project
  branch onto it gets the same note as a PDF ("contains 4_Finanz …"); importing restores links and
  descriptions.
- Later perhaps the Nextcloud app: the locks in the web view of a Markdown file.

Order, if built: the core and the CLI first, then Scope, PostFix, the Obsidian plugin; exporter
and importer with the cloud work. Of the pieces: 1 first (small, much use), 2 with Scope's
moving, 3 after the new PostFix.

## One Markdown source, many formats (being built since 2026-12-05)
SEITON is Markdown-first: notes, reports, offers and the project's own settings are Markdown
files. Tools exist that turn one Markdown file into slides, a web page, a PDF and a Word file:
Pandoc (the engine, in every distribution, also for Windows and macOS), Quarto (built on Pandoc,
slides and content for one format only, large), Marp (slides only, needs Node). Collected
2026-12-05, to think about, not to build yet. Not to be confused with exporting a project as a
zip (`core/Dokumentation/Designdocument Export-Import.md`).

### 1) The look lives in the project
- The project's look lies in its `.seiton`, like the templates: a stylesheet for slides and web
  pages, a reference document for Word, a template for PDF, the logo.
- A document exported in a project takes that project's look, without anyone choosing a
  template. Subprojects inherit it as they inherit the template folders, and may set their own
  (a product with a brand of its own).
- This fits "Vision/Wie aus einem Projekt eine Firma wächst.md": the company gets a corporate
  design once, and every department and every offer carries it.

### 2) Built files show where they come from
Once the Markdown file is the source, a slide deck or PDF changed by hand loses the change at the
next build: the way runs in one direction only. SEITON can make that visible instead of leaving it
a trap:
- A built file remembers its source (an attribute such as `user.seiton.source`).
- Scope shows it as derived (pale, as embryos are), with "built from Report.md"; when the source
  is newer than the built file, one sees that it is out of date.
- Opening a built file to edit it offers the source instead.

### 3) The way there
- In Scope or PostFix: right click on a `.md` file, "As PDF / slides / Word / web page".
- Where the results go (beside the source, or a fixed place) is open. Examples: a report in
  `32_Berichte` becomes a PDF for the parent project, an offer in `42_Angebote/Ausgang` a PDF in
  the company's look.
- Pandoc as the base, called as a program of its own (its GPL does not reach SEITON this way);
  Quarto when installed, for slides and per-format content. Distributions ship old Pandocs
  (Mint 21.3: 2.9 from 2020); slides and templates need a newer one, or Quarto's own.
- Limits: large numbers, tiles and the like need small extra marks in the Markdown, and PostFix
  must show them without making the text hard to read. Wait until PostFix is further along.

### 4) The offers grow with the document (decided 2026-12-05)
SEITON does not convert; it hands the file to Pandoc. What SEITON adds is the file side: the
project's look, "built from", out of date, the rights. And it decides which formats it offers,
the way embryos offer only folders that fit: a short note is not offered as slides.
- Each format has its own measure: slides the document's structure (Pandoc makes a slide of each
  section, so a long text without headings gives no presentation, five short sections do), Word
  its length (there must be text to work on).
- The rules (decided 2026-12-05), fixed in the core for all projects, not set per project:

  | Offer | from when |
  |---|---|
  | PDF, web page | always; a letter of ten lines wants out as a PDF too |
  | Word, LibreOffice text (ODT) | always (2026-12-10; before: from 50 lines): a short letter is finished there too |
  | Slides, PowerPoint, LibreOffice presentation (ODP) | 5 sections (`#` when there are several, else `##`); ODP only where LibreOffice is installed |
  | E-book (EPUB) | some 20 pages (8000 words, about 400 to an A4 page; 2026-12-23) |
  | E-mail | where Thunderbird or a mailto handler is |
  | E-mail with PDF | where Thunderbird and a program for the PDF are |
  | Table of contents | 5 sections |

- Shown in three groups (decided 2026-12-10, `OFFER_GROUPS`), PostFix a button each, Scope a
  submenu each:
  - **Print**: the PDF (beside the note) and the printers. A printer gets the same PDF, made
    apart and gone once printed (`render.print_markdown`, `core/printers.py`); there is one PDF,
    Pandoc's. Without Pandoc PostFix prints its own way (Qt), as before.
  - **Edit further as** (worked on elsewhere: written on, formatted): Obsidian (PostFix: opens
    the note itself), Word, LibreOffice text, e-book (EPUB).
  - **Turn into** (the text taken much as it is): web page, e-mail, e-mail with PDF (2026-12-23,
    moved here from "Edit further as", which was full while a short note had nothing here),
    slides, PowerPoint, LibreOffice presentation. Later perhaps a table (Calc, Excel) from the
    note's tables, a calendar from its dates.
- Compared 2026-12-10, the same note both ways: Pandoc with Typst sets it properly (justified,
  hyphenated, a book face, the project's look, tables and footnotes), Qt's `QTextDocument` knows
  only part of HTML. So Pandoc's PDF is the one.
- Pandoc reads the notes as `markdown+lists_without_preceding_blankline`: a list right below its
  line, as Obsidian and PostFix write it, else became running text.
- The rules live in the core (`OFFER_RULES` and `render.offers` in `core/render.py`): PostFix's
  buttons, Scope's right click and the CLI (`seiton render --offers`) show the same. They hide,
  they do not forbid: `seiton render --to slides` builds slides of three lines all the same.
- SEITON stays on its side: no editor, no link syntax of its own, no layout. Wikilinks and
  embeds (the ideas from Deep Documents) are the editor's (Obsidian, PostFix); SEITON may answer
  the rights questions they raise.

### 5) Built so far
- `seiton render FILE --to pdf,docx,odt,pptx,odp,html,slides,epub [--out] [--force] [--no-style] [--toc]`
  (`core/render.py`, `cli/seiton_render.py`): beside the source by default; the built file carries
  `user.seiton.source` (relative); a file of the same name not built from this source is left
  alone. `--offers` lists what fits, `--again` builds what is out of date; before waiting it says
  "Making Bericht.pdf …".
- PDF by Typst when installed (under a second), else pdflatex (some 4 s); a character pdflatex
  does not know goes to lualatex or xelatex (some 17 s). A4, unless the system's paper setting is
  from where Letter is used (US, CA, MX, PH); a document's `papersize:` or the project's
  `pandoc.yaml` win.
- Slides carry reveal.js inside: they show without network, from a USB stick at the projector.
- LibreOffice (2026-12-10): ODT Pandoc writes itself (`reference.odt` for the look); ODP Pandoc
  cannot write, so it writes PowerPoint into a work folder (with `reference.pptx`) and LibreOffice
  turns it without a window (some 3 s), with a profile of its own there, so an open LibreOffice
  neither blocks it nor is touched.
- E-mail (2026-12-23, `core/mail.py`, `render.MAILS`): a new mail opens in the mail program,
  nothing is sent and nothing is laid beside the note. With Thunderbird the note is the mail's
  formatted text (Pandoc's web page of it), or its PDF is attached and the text left to the user;
  the files wait in `~/.cache/seiton/mail` (Thunderbird reads them after its command returned)
  and go a day later. Without Thunderbird the system's mailto handler (webmail too) gets the note
  as plain text; mailto carries no attachment, so "E-mail with PDF" is then not offered.
- EPUB 3 by Pandoc, with the project's `style.css` carried inside the book.
- The look: the nearest `.seiton/Style` above the source, as a whole (`reference.docx`,
  `reference.pptx`, `reference.odt`, `style.css` carried inside the page, `pdf.typ` / `pdf.tex`, `pandoc.yaml`).
- The note about rights before building (see "Links across rights"), with no `ACLs.md` none.
- `seiton ls` shows "built from …, out of date".
- Scope: right click "Print ▸", "Edit further as ▸", "Turn into ▸"; what is being made stands in the list at once, pale, with a
  spinner on its icon; built files say "← Bericht.md" behind their name; out of date ones offer
  "Make again from …".
- PostFix: ⎙ Print, ✎ Edit further as, ⇢ Turn into in the bottom bar; the button of the format
  turns while it is made or printed, the
  made file opens; without Pandoc PostFix prints the Qt way.
- `./install.sh --render` brings Pandoc, LaTeX (texlive-latex-recommended, texlive-luatex) and
  reveal.js 5 and 6 (checked against npm's checksum); a Pandoc too old is said, and that ODP
  needs LibreOffice where it is missing (not installed for it).

---

This document should evolve with the architecture. Keep it concise, practical, and implementation-aligned.