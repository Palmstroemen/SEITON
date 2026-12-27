# Headline - Scope's Minimal View as a Tool of Its Own

Started 2026-11-17. The minimal view M inside Scope was a trial (2026-10-25 to 10-26, E4 in the
ProjectLogbook); now it becomes a tool of its own, made "nice and round". M inside Scope stays
as it is until the Headline replaces it (state 2026-11-18: M is still in Scope).

What is built and what not: section 4, Steps. Sections 1 to 3a describe the picture, not all of
it is there yet.

## 1. The Picture

The Headline is SEITON at the screen's edge: where one is (the project, the current folder), the
project's standard folders, the perspectives, a few buttons. One click there, and one is in the
right folder, or has the lens on at the right place.

It lives in one of two places, chosen in its own settings (the Setup button of its tools), as a
taskbar can be:

| Place | Looks like | Folders shown |
|---|---|---|
| **The top edge** | one line across the whole width | in a row, as many as fit; the rest behind a » at the end |
| **The taskbar** | a button with SEITON's box; a click opens a panel above it, as the start menu does | in a vertical list |

At the top edge, as with a taskbar, either of two (Setup):

- **Always there:** the line keeps its room; maximised windows stop below it.
- **Hides itself** (the default since 2026-11-18): the line slides in from above when the pointer
  touches the top edge (at once, over the whole width), over all other windows, and slides out
  about 0.5 s after the pointer has left it (ProjectLogbook, E4 step 2). It keeps no room.

The panel from the taskbar may later come at the top edge too (a click on the line's SEITON box),
for whoever prefers the folders as a list.

## 2. What It Shows

**The top line**, left to right:

1. SEITON's box: the panel (section 1), Setup.
2. The current folder (CWD) as a button; hovering opens the path to climb (the cascade, as M's
   CWD dropdown today). Since 2026-11-18 the way goes on above the projects root up to `/`,
   those steps pale (one may leave the projects, into /home say); beside each step its folders,
   beside each of them theirs again, as deep as the folders go. A project's row wears its
   colour, as in Scope. A project is a folder with a small "P" on its icon, not the big "P" in
   place of it that Scope's rows show (it shouted in the line). The panel's path still starts at the projects root.
3. The project's standard folders, in a row, with their badges; suggested ones (embryos) pale, as
   in Scope; as many as fit, the rest behind ».
4. The perspectives of the root (the favourites of Designdocument Perspective Resolver MVP.md,
   A11): an entry each; a click puts the lens on there, a click on the active one takes it off.
5. Right: the buttons - clipboard, search, light/dark (M's tools today, apps/Scope/CwdTools.qml).
6. Far right: the **widgets** other programs have put in (section 3a), and the **person**
   (login, logout). The first widget is the time tracking: `Küche · 2:15`, grey when the clock
   stands; its question ("Still working on *Küche*?") appears at it; a click opens its time
   screen.

**The panel** (from the taskbar), top to bottom (reworked 2026-12-13, leaning on the line):

1. Where one is: one button, as the line's CWD button, with the widgets' icons at its end (the
   clock's stopwatch in the traffic-light colours, no times), and right beside it the row of
   buttons: Scope, Setup, search, clipboard, light / dark (not on top of the way up, as from
   the line). Hovering it opens the way up
   beside it, as below the line's, with the cascades: there one chooses another project. It
   goes about 0.6 s after the pointer has left the button and the cascades. A widget's
   question ("Still working on ...?") stands below it with its answers while it asks.
2. **Recently worked on**: the projects worked on last (the time tracking's list), side by
   side, left aligned, without times; a click goes there. Four by default; its settings offer
   none or 3 to 10 (`Headline/recentCount`).
3. **Folders**, one heading over two columns: at the left the project's standard folders (icon,
   badge, name; suggested ones pale), at the right its other folders, subprojects with their P.
4. The perspectives.

While the way up and its cascades are open beside it, a layer of 50 % darkens it, so its own
folders do not shine right beside the cascade's. **The magnifier** (2026-12-13) searches in the Headline itself, not in Scope (`SearchBox.qml`):
a field that filters by name what one sees ("Here": the folders of where one is, the projects
worked on last), and below it the projects of every root whose name holds the text ("Projects",
`core/project_index.py`: the project folders below the top projects one or two levels down,
hidden ones, ballast and SEITON_Test left out; folders only, never files). Enter goes to the
first hit, Escape gives up. In the panel the search stands in place of its lists; from the line
it opens in a small window of its own below the CWD button (`SearchWindow.qml`), which can take
the keys.

It is 460 px wide for the two columns, and placed anew whenever its height changes, so it
stays right above the taskbar's button. It closes when it loses the focus, at Escape and at a
second click on the button.

Both show the same: one model, two ways of drawing it.

## 3. How It Is Built

- **A program of its own**, as SunTree is: `apps/Headline/` beside `apps/Scope/` and `examples/SunTree/`, started at
  login. It shares where one is with Scope and SunTree through the session of the lens
  (`daemon/lens_link.py`): change the folder in one, and the others follow.
- **Popups are windows of their own.** In M today the dropdowns and the cascade are items in
  Scope's window (`floatingPool`): in a line 30 px high they would be cut off at its edge. Each
  dropdown, cascade and menu becomes a small window of its own.
- **They take no clicks from each other** (2026-11-17, seen on the desktop): the dropdowns and
  the cascade are tool tip windows, not popups - on X11 a second popup took every click, and
  one could never click back in the way up. They close once the pointer has left them and the
  line for about 0.6 s, or after a choice; a whole row takes the click, as in a menu. Only the
  panel is a popup (a click outside closes it); it has no cascade. (2026-11-18: they stayed for
  ever when one chose nothing - "the pointer is on the line" was kept while a dropdown was
  open, and the dropdown waited for it; the two are apart now.)
- **It starts where it was** (2026-11-18): started without a place - after an update, at login -
  the Headline goes back to where it was last (`apps/Headline/last_place.py`, in SEITON's state
  folder beside the clock's), not to the first root; else the clock had no project.
- **They open towards the room.** Where the Headline sits tells the direction: from the top edge
  down, from a taskbar at the bottom up, at the left or right towards the middle. Qt gives the
  screen and the room left by the panels (`QScreen.geometry`, `availableGeometry`); from them,
  and from where the anchor is, the direction follows. One rule for every popup.
- **One model, two drawings:** what to show (path, standard folders with badges and embryos,
  perspectives, buttons) is worked out once, in Python on `ScopeApi` (`core/scope_api.py`), as
  Scope's rows do; the line and the panel only draw it.
- **Not FolderBrowser.** `apps/Scope/FolderBrowser.qml` (4,700 lines) carries Scope's two rows with
  everything they can (vertical view, preview, search field, rename, dragging). The Headline gets
  small components of its own that draw the model; what both need (a folder's icon with badge
  and embryo look, the lens' frame) is split out of FolderBrowser into shared files, so Scope and
  the Headline look alike.
- **Dragging onto a folder** (to file something there) works in the line and in the panel, as in
  Scope and SunTree: what is dropped is moved there through `ScopeApi.move_entries` (the ACLs,
  filing by date), a suggested folder is born by it, folders are asked about first. Built
  2026-11-18 (review H9): the CWD button, the standard folders, the rows of the dropdowns and the
  panel's path and folders take drops (`HeadlineModel.plan_drop/move`, `apps/Headline/DropAsk.qml`).
- **A click alone bears no embryo** (decided 2026-11-17, for Scope, SunTree and the Headline
  alike): a suggested folder comes into being only by a drop onto it, or by making something in
  it (right click: new note, new folder). Going there, looking at it, putting the lens on it
  leave the disk as it was (`core/tests/unit/test_embryo_click_bears_nothing.py`).

### The desktop

| What | X11 (Cinnamon, today) | Wayland (later, see docs/Portierung auf andere LINUX Systeme.md) |
|---|---|---|
| Line keeps its room | window type dock (`_NET_WM_WINDOW_TYPE_DOCK`) and `_NET_WM_STRUT_PARTIAL`, set with python-xlib | layer-shell (KDE, wlroots); not on GNOME |
| Line hides itself | a thin window at the edge waits for the pointer | the same through layer-shell |
| The button in the taskbar | a Cinnamon applet (JavaScript): only a button with the box; a click tells the Headline to open its panel at the button | KDE: a plasmoid (QML); GNOME: an extension; XFCE: a plugin - each only a button |

Until the applet is there, a launcher pinned to the taskbar and the shortcut open the panel at the
pointer.

The applet tells the Headline through a small socket or D-Bus where its button is and which edge
the panel stands on; the Headline opens the panel there, towards the room.

## 3a. Widgets: Time Tracking and Others (decided 2026-11-17)

The time tracking is a program of its own, not a part of SEITON's Headline: it puts itself into
the Headline as a widget. It may be missing, or be replaced by another time tracking; then its
place stays empty, or the other one stands there. So the Headline does not know the clock, it
knows widgets.

**What the Headline gives every widget:** where one is. On every change of project it writes the
active project (`core/clock_sources.write_active`, `$XDG_RUNTIME_DIR/seiton/active-project.json`;
`apps/Headline/model.py` calls it on each change of project). Whoever wants, reads it - the clock
does every 15 s.

**How a widget comes in** (built 2026-11-17 with the clock, `apps/Headline/widgets.py`):

- **It registers** with a small file in `~/.config/seiton/headline/widgets/<name>.json`: its
  name, where its view lies, the command that opens its own screen. The installer of the widget
  writes it, the uninstaller takes it away; the Headline shows what is registered (in Setup, tab
  Headline: on/off, order - not built yet).
- **It shows** what its view file says (a folder of its own in `$XDG_RUNTIME_DIR/<name>/`,
  `view.json`): a short text (`Küche · 2:15`), a state (calm, active, asking), a tooltip, perhaps a
  question with answers ("Still working on *Küche*?" - Yes / No), perhaps a short list (the
  projects worked on last, each with its text and its path). The widget rewrites the file when
  something changes; the Headline watches it.
- **Its project once** (2026-11-18): a widget about a project names it (`project`, its path)
  and gives its text without it (`short`, `2:15`). While the Headline is in that project, which
  stands already at the left of the line, it shows the short text and names the project in the
  tooltip; elsewhere the full text.
- **As an icon in the CWD's tab** (2026-11-18): a widget may name an icon the Headline draws
  (`icon`, so far `stopwatch`). It then sits as that icon at the end of the CWD's tab instead of
  a button at the right: it beats like a heart while active (the line is mostly hidden: one sees
  at once that it counts), is pale while calm, red and struck through with `warn` (the clock
  stopped by hand). Its text is the tooltip - the clock says its time there as a duration
  ("DesertGreener: heute 2:15 h"), not like a time of day; in its project, named right beside
  it, only "heute 2:15 h" (`shortTooltip`). A click opens its screen. At the right only its
  question stands, while it asks; so the right stays free and no standard folder hides.
  Tooltips are windows of their own below the line (`TipWindow.qml`): inside the line's window,
  as high as the line, they were cut off.
- **It is told** what the user did by command files dropped into the same folder (`yes`, `no`,
  `start`, `stop`); the widget looks for them. In the clock's sandbox only this folder is
  writable (`cli/seiton_clock.py`, its binds).
- **Its screen is its own.** A click on the widget runs its command: the time screen (Now,
  Entries, Overview; Designdocument Time.md, 5) is a small window of the time tracking itself,
  with the person's own rights (it edits and deletes rows in `core/time_log.py`, written anew and
  swapped in with `os.replace`), not the sandboxed clock and not the Headline. Its settings
  (pause limit, automatic resume, the dead man's button, rounding; already in `core/settings.py`,
  section Time) are on that screen.
- **No widget, no gap:** if none is registered or its view is missing or stale, nothing shows.

**Who starts the clock:** the installer's autostart entry (`./install.sh --clock`). Built
besides: the time screen can start the clock (`apps/Time/TimeScreen.py`, `startClock`). Built
2026-11-18: while no clock runs the stopwatch shows greyed ("Zeit läuft nicht"), the clock's
registration names it (`icon`); a click opens the time screen. (Before, the Headline's tool
"Time tracking" was that way; it went, the stopwatch does it.)

## 4. Steps

1. **The Headline as a program with its model and its own popup windows:** a window of its own,
   the top line drawn from the model (CWD, standard folders, buttons), the CWD dropdown and the
   cascade as windows that open towards the room. Tested offscreen, as Scope (TDD, harnesses).
2. **The top edge:** always there (dock, strut) or hiding itself; set in its own settings
   (since 2026-11-18; before, a tab in Scope's Setup).
   Built 2026-11-17: `apps/Headline/x11_dock.py` (dock type, strut), the setting `Headline/dock`
   (keep, hide), read anew every second; hiding, the line is a 2 px edge that opens at once and
   goes 0.5 s after the pointer left, not while a dropdown is open. Since 2026-11-18 it slides
   in and out (150 ms, the window see-through meanwhile) and hiding is the default.
2a. **Widgets:** write_active; registering, view, command files (section 3a); the clock as the
   first widget, with its time screen as its own window, and its start at login.
   Built 2026-11-17: `apps/Headline/widgets.py` and the active project (part 1);
   `core/clock_widget.py`, the clock's view and commands, the time in all beside the projects
   worked on last (part 2); `apps/Time/`, the time screen (part 3); `seiton-clock` without a root
   takes the first below the home folder (one level, else two: `core.scope_api.roots_below`), one clock per user (a lock), `./install.sh --clock`
   starts it at login (part 4). Not yet tried with FUSE and bubblewrap on the desktop.
3. **The panel:** the same model as a vertical list, with the perspectives and the buttons;
   opened at the pointer (launcher, shortcut).
   Built 2026-11-17: `apps/Headline/Panel.qml` - the path, the standard folders, the root's
   perspectives (`.seiton/Perspectives.md`; a click puts that lens on, on the worn one takes it
   off), "Open in Scope"; it opens towards the room (above a taskbar upwards) and a click
   outside closes it. One Headline per user (`apps/Headline/instance.py`, as PostFix): a later start,
   `Headline.py --panel`, hands "open the panel" to the one running, at the pointer or at an
   anchor (for the applet). Setup: "Where" - the top edge, or from the taskbar (no line then).
   Built since: the widgets in the panel (with their question, the last three, "More") and a
   row of buttons (`apps/Headline/Tools.qml`: Open in Scope, Setup, Search, Clipboard,
   Light / dark; "Time tracking" went on 2026-11-18 - the stopwatch in the CWD's tab opens it). Still open in the panel: the person, new project.
4. **The Cinnamon applet:** the button in the taskbar that opens the panel above itself.
   Built 2026-11-17: `apps/Headline/cinnamon/seiton-headline@seiton/` - a button with SEITON's box;
   a click runs `seiton-headline --panel --anchor x,y,w,h` with where the button is (device
   pixels, the Headline turns them into Qt's logical ones). The installer writes the launcher
   `seiton-headline`, a menu entry "SEITON Panel" (`--panel`, to pin to any taskbar), on Cinnamon
   the applet, and with `--headline` the Headline at login; uninstalling takes all of it.
   Since 2026-12-13 the applet goes into Cinnamon's panel when the Headline is to live there,
   always right after the start menu (`enabled-applets`, those after it moved on by one; one
   already there stays where the person put it): the installer puts it in when its place is the
   taskbar or both, and switching the place in its settings puts it in or takes it out at once
   (`core/cinnamon_panel.py`). Uninstalling takes it out. Places: the top edge, the taskbar, or
   **both** - the line at the top and the button in the taskbar.
4a. **The line, state 2026-11-18:** built are the CWD button with the cascade, the standard
   folders with », the widgets (the question with its answers; hiding itself, the line comes
   out while a widget asks - review 2026-11-18, H8). The buttons
   lie for now on top of the CWD dropdown (`apps/Headline/Tools.qml`, as M's tools). Still open in the
   line: SEITON's box, the perspectives, the person. Suggested folders (embryos) show pale and
   do nothing on a click; a drop onto them bears them (section 3). Not yet tried on the real
   desktop: a drag from Nemo onto the dock line, and onto the panel (a popup).
5. Later: KDE's plasmoid; Wayland.

### "Open in Scope": two side by side (2026-12-27)

A second Scope used to open maximised right over the first and looked like the first brought to
the front. Now (`apps/Headline/scope_pair.py`):

- None runs: one starts. One runs: a second starts where the Headline is; the first takes the
  left half of the screen, the new one the right, so files can be dragged across.
- Two or more run: none starts. The two used last come to the front side by side, each on the
  side it had, and stay in the folders they show. Two that already stand clear of each other (60 to
  40, one on each screen) keep their sizes.
- A file dragged out of Scope's window becomes the desktop's drag there (`FilesPanel.qml`,
  `handOutFileDrag`): the other Scope moves it, other programs (Nemo, a mail) can take it too.
  Before, Scope's drags ended at its own window. Within one window nothing changed.
- Clipboard and Setup ("More settings in Scope") start a Scope of their own as before.
- X11 only (EWMH messages to the window manager). Under Wayland no program may place another's
  window: there each click starts one more, as before.

### Its own settings (decided 2026-11-18)

The Headline is a program of its own and SEITON's visual component, always there: the master for
everything else. Scope is only a first file browser for SEITON; others may follow. So the
Headline keeps its own settings, not a tab in Scope's Setup: `apps/Headline/SettingsPage.qml`, opened
by the Setup button of its tools - from the panel on its back, turned over as Scope shows its
Setup, under the heading "Settings", keeping its size - one sees its back (2026-12-13); from the line in a window of its own,
"SEITON - Settings" (`SettingsWindow.qml`). The thing has no name of its own for the person
yet: the code calls it the Headline, the taskbar shows SEITON. It holds where it sits, how it sits at the top edge, and
SEITON's look (light, dark), which Scope and SunTree follow. What is SEITON-wide beyond that (the
language, the paleness of suggested folders, asking before moving folders) is still in Scope's
Setup for now ("More settings in Scope") and should move here in time. Its window may set only
its own keys (`HeadlineBackend.OWN_SETTINGS`); a change takes effect at once.

## 5. Open

- The name: "Headline" fits the top edge, less a panel from the taskbar (docs/Vision/Namen der
  Werkzeuge.md is choosing Japanese names).
- What shows when one is not in a project (no root found below, A11): the roots? nothing?
- Whether the line also shows the projects of the current level (the "shelf" of E4).
- Several screens: the line on one, or on each.
