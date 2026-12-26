# SEITON Time - Design Document (Draft)

Draft of 16 November 2026. Time tracking per project: a small clock counts the time one spends
in a project, writes it into the project, and a parent project collects the time of its
children. It is part of SEITON, not of the workshop. It first was to sit in the top bar of Scope;
since 17 November 2026 it is a program of its own that shows in the Headline as a widget
(apps/Scope/Designdocument Headline.md, 3a), where one switches projects.

It is also the first program with a role of its own ("Ein Zaun um die Arbeit", point 2): it
may write one folder in every project and nothing else (section 7).

## 1. The Picture

- In the Headline there is the clock's **widget**. It shows whether the clock runs, and for
  which project: `Küche · 2:15`. Calm when it stands.
- One works in a project, the clock counts. One goes for lunch without logging out, and after
  5 minutes without mouse or keyboard the clock stops; those 5 minutes do not count.
- A video runs, nobody touches the mouse: now and then the clock asks "Still working on
  *Küche*?" One click, and it keeps counting (the dead man's button, section 4.3).
- A click on the widget opens the **time screen**, a small window of the time tracking itself:
  start and stop by hand, add what was
  done away from the computer ("Baumarkt, 1½ h"), correct, and see the time of a project with
  its children, by person and period.

## 2. Where the Time Is Kept

Each person has one file per project:

```
Küche/
  0_Admin/
    Zeitaufwand/
      Oliver.md
      Anna.md
```

- **One file per person** (decided 2026-11-16): two people never write the same file, so the
  cloud never makes a conflicting copy. The time screen merges and filters them.
- **The person** is the one SEITON already knows in this project: `core/identity.py`,
  `acl_user_for(project)` (the first of one's own names the project lists, else the login name).
  The file name is that name, as written in `# Users`.
- **`0_Admin`**, because the time spent is a matter of running the project, like its goals and
  its planning. The templates get the folder `0_Admin/Zeitaufwand` (section 7.2 needs it as a
  template folder); in older projects it is born when the first entry is written.

### 2.1 The file

A Markdown table, readable and editable without SEITON:

```markdown
# Zeitaufwand Oliver

| Datum      | Von   | Dauer | Art          | Notiz    |
|------------|-------|-------|--------------|----------|
| 2026-11-16 | 09:12 | 2:28  | auto         |          |
| 2026-11-16 | 13:05 | 1:30  | nachgetragen | Baumarkt |
| 2026-11-17 |       | 0:45  | nachgetragen | Telefonat mit Huber |
```

- One row per stretch of time: **when it began and how long it lasted** (decided 2026-11-16).
  There is no "To": it would say the same twice, and on the night the clocks change it would
  confuse (02:30 comes twice in autumn, not at all in spring). The duration is what counts; the
  end is From plus Dauer, computed where it is shown.
- **Von** may be empty for an added row ("0:45, Telefonat").
- **Art**: `auto` (counted by the clock), `manuell` (started and stopped by hand),
  `nachgetragen` (entered afterwards), `korrigiert` (an `auto` row changed by hand).
- **The columns and kinds are written in the user's language** (German as above; English:
  `Date | From | Time | Kind | Note`, kinds `auto`, `manual`, `added`, `corrected`). SEITON reads
  both, whatever language the file was begun in; it keeps the language of a file it adds to.
- **Local time, readable** (decided 2026-11-16): `09:12`, without an offset. Only when the
  computer's time zone is not the person's usual one (holidays abroad) does Von carry it:
  `09:12+09:00`. Sums never depend on it, because they add durations. Built so far: an offset
  in a file is read and written again; the clock never writes one. That comes later, with a
  setting for the person's usual time zone.
- A stretch does not run over midnight: the clock closes it at 24:00 and opens the next day's,
  so the sums per day are simple.
- Sorted by date and From. Rows the person wrote by hand stay where they are; SEITON adds new
  rows at the end and sorts only when it rewrites the file from the time screen.

## 3. Parents and Children

A project inside a project is its child (`ProjectFinder`, a `.seiton/Project.md` below). The
time of a project is:

- **its own**: the files in its `0_Admin/Zeitaufwand`;
- **plus that of its children**, down to the last grandchild.

Each stretch lives in exactly one file, the one of the project that was active (section 4.1),
so nothing is counted twice. The time screen shows the parent's sum and opens to the children:

```
Firma                 128:40
  Kunde Huber          42:15
    Küche              30:00
  Kunde Maier          61:10
  (Firma itself)       25:15
```

The parent reads its children's files; it never copies them. Who may see a child's time is
decided by the child's ACLs, as for any file (section 7.2).

## 4. How the Clock Counts

### 4.1 The active project

The project of the Headline: it writes the active project on every change
(`core/clock_sources.write_active`, `$XDG_RUNTIME_DIR/seiton/active-project.json`), and the clock
reads it every 15 s. Without a running Headline the clock sees no project. Switching the
project closes the running stretch and opens one in the new project. No project active: the
clock stands.

### 4.2 Activity

- The clock asks the session how long no input came (the **idle time**), every 15 s. It does
  not record keys or the mouse, it only asks "how long since the last input?".
- Idle time above the **pause limit** (5 minutes, set on the time screen): the stretch is
  closed at the last input. The idle minutes do not count.
- The next input opens a new stretch in the same project (automatic resume, can be switched off
  on the time screen; then the clock waits for a click).
- Short gaps are not stretches: if a new stretch begins less than 1 minute after the last one
  ended in the same project, the two become one row.
- A stretch shorter than a minute is a glance, not time (passing through a project on the way
  to another): it is not written.

Where the idle time comes from depends on the session (an adapter each, `IdleSource`):

| Desktop | Source (`core/clock_sources.py`), the first that answers is kept |
|---|---|
| Cinnamon | Muffin's idle monitor (`org.cinnamon.Muffin.IdleMonitor`, X11 and Wayland) |
| GNOME | Mutter's idle monitor (`org.gnome.Mutter.IdleMonitor`) |
| KDE, X11 | the freedesktop screensaver (`GetSessionIdleTime`) |
| any X11 | the XScreenSaver extension (as `xprintidle` does) |
| any Wayland | the Headline, which the compositor tells (`ext-idle-notify-v1`), after the desktop's own |
| KDE, Wayland | the screen lock (`GetActive`, `GetActiveTime`), last |
| Tests | a fake bus and a fake clock |

Tried on the test machine (Cinnamon, X11, 16 November 2026): Muffin and XScreenSaver give the
same idle time; the freedesktop screensaver does not answer there.

**KDE under Wayland** (VM, Fedora 45, Plasma 6.8.1, 30 November 2026) tells no idle time:
KWin answers `GetSessionIdleTime` with "NotSupported", and logind's `IdleHint` stays "no". It
tells only whether the screen is locked and since when (`GetActiveTime`, in milliseconds,
though the interface says seconds). The screen locks a set time after the last input
(`kscreenlockerrc`, `[Daemon] Timeout`, 5 minutes by default), so locked the idle time is that
time and the time locked, and the stretch is closed at the last input as elsewhere. Unlocked
the clock knows only that there was input within that time: pauses shorter than the lock time
are not seen. The launcher reads the lock time outside the sandbox and gives it to the clock
(`--lock-after`); without KDE's automatic lock only a lock by hand is a pause, and the launcher
says so. The launcher also gives the sandbox `XDG_CURRENT_DESKTOP` and `XDG_SESSION_TYPE`, by
which the clock chooses its source.

**The Headline tells it under Wayland.** Exact pauses need the Wayland protocol
`ext-idle-notify-v1` (KWin offers version 2), which only a Wayland client can ask. The Headline
runs in the session all day: it opens a connection of its own to the compositor
(`core/wayland_idle.py`, libwayland-client through ctypes; it works whether its Qt runs on
Wayland or on XWayland) and asks for a notice after 60 seconds without input
(`get_input_idle_notification`: input only, a video does not hold it - the clock asks about
videos itself). "Idled" means the last input was 60 seconds ago, "resumed" means input now. It
writes that into `idle.json` beside the active project (`apps/Headline/idle_report.py`), anew
every minute, and takes the file away at its end. The clock reads it there (in the sandbox under
`/tmp/seiton/run`, read-only); a word older than 3 minutes is not believed (a Headline that
crashed), and then the screen lock answers again. Once the Headline answers again it is
preferred again. With the Headline running, a lock by hand costs no work any more: the pause
begins 60 seconds after the last input, measured to the second, and pauses under a minute are not
seen. Tried in the VM (Plasma 6.8.1, 30 November 2026), with the Headline on XWayland.

### 4.3 Video and the dead man's button

A video player tells the system not to start the screensaver (an *idle inhibitor*). The clock
asks the session manager whether the session's going idle is inhibited
(`org.gnome.SessionManager.IsInhibited` with the flag 8, "idle"; Cinnamon and GNOME), or KDE's
power management (`HasInhibit`). Seen on the test machine: a browser playing a video holds
"Video Wake Lock" with the flag 8; playing only audio it holds the flag 4 (suspend), so music
alone does not keep the clock counting. The clock sees that:

- idle time above the pause limit **and** an inhibitor active: the clock does not stop, it
  asks: its question in the widget, "Still working on *Küche*?" with "Yes" and "No".
- **Yes**: it keeps counting, and asks again after the next pause limit.
- **No**, or no answer within 2 minutes: the stretch ends at the moment it asked.
- Without inhibitor information (a desktop that does not tell), the clock stops as in 4.2.

### 4.4 By hand

- **Stop** on the time screen: the clock stands until **Start**, even with input. The button
  shows that it was stopped by hand (an outline instead of grey).
- **Start** in a stand: counts as `manuell`, and the pause limit still applies.
- **Add**: date, project (the active one preselected, any project one may write), From (may stay
  empty) and a duration, a note. Example: shopping for the project in town. Built so far: date,
  duration and note, into the active project; choosing the project and From are not offered
  yet.
- **Correct, delete**: only one's own rows. A changed `auto` row becomes `korrigiert`.

### 4.5 A crash or a switched-off computer

The running stretch lives on the computer, not in the project, in
`~/.local/state/seiton/clock.json` (project, person, From, last activity). It is written each
minute. It reaches the project file when it closes. After a crash, the next start closes it at
its last activity. So the project file changes only when a stretch closes, not every minute,
and the cloud does not sync a file that keeps changing.

### 4.6 Which project: traces of work (planned, 2026-12-13)

The clock knows well **that** someone works (4.2), but only the Headline's active project says
**on what**. Working with an AI in several projects at once (Claude Desktop: one thread per
project folder, switching every few minutes) that is wrong most of the time, and switching the
Headline along with every thread is not wanted. So the clock keeps two questions apart:

- **Presence** comes only from the clock, minute by minute, as before.
- **Attribution**: each counted minute gets **exactly one** project. That is what makes double
  counting impossible: a minute is given once, whatever sources there are.

Who decides, the first that answers:

1. **Stop/Start by hand** and an explicit choice on the time screen.
2. **A fresh trace**: the person wrote in a project within the last few minutes (the hold time,
   5 minutes to begin with). The minute goes to that project. Traces come from adapters, one
   per tool, as the idle sources (`TraceSource`):
   - Claude (Desktop and Code): every prompt the person typed is in the transcripts under
     `~/.claude/projects/*/*.jsonl` with time and working folder (`cwd`). Only the person's own
     prompts count (`origin.kind` human), not tool results, not messages between sessions,
     not side sessions. The clock reads only time and folder, never the text.
   - Later perhaps: an editor's recent files, the terminal's folder, git commits.
3. **The Headline's active project**, when no trace is fresh - while it holds (4.7).
4. **The buffer** (4.7), when even that is unsure.

**From folder to project**: the nearest folder above with `.seiton/Project.md`. A folder that is
in no project goes to the buffer; the time screen offers to make it a project (decided
2026-12-13: other work gets its own project folders, and those that are not SEITON projects
yet become ones).

The trace switches only the booking, never the Headline: the active project stays what the
person chose. The widget shows where the time goes just now (4.8).

The clock reads the transcripts from outside the sandbox: the launcher (or the Headline) watches
them and hands the clock only "time, folder" in a file beside the active project, as with
`idle.json` (4.2). The clock never gets the transcripts themselves.

Built (2026-12-13):

- **Headline** (`apps/Headline/trace_report.py`): every 15 seconds `ClaudeWatch`
  (`core/time_traces.py`) reads only what came at the end of the transcripts since the last
  look; a transcript met first only from its last 256 KB, and not at all when untouched for
  longer than the hold time (they are gigabytes). The newest own prompt's folder gives the
  nearest project and its person; that, with the prompt's time, goes to `trace.json` beside
  the active project (`write_trace`), anew each beat, taken away at the Headline's end.
- **Clock**: `HeadlineTrace` reads it in the sandbox (the same read-only folder as `idle.json`);
  a trace counts while its prompt is younger than the hold time (5 minutes) and the Headline
  wrote within 3 minutes. `Clock.attribute()` closes the running stretch and goes on in the
  trace's project, kind unchanged, note `Claude-Spur`; back to the active project when the
  trace is stale. A trace is no input: a paused clock stays paused. The running stretch keeps
  its project in the store, so a crash writes it where it belonged.
- **Live the hold looks forward**: the minutes after a prompt (reading the answer, writing the
  next) go to its project. Adding the past (4.9) counts the minutes before a prompt; both are
  estimates of the same thing and meet where the person works steadily in one project.
- **No active project** (the Headline at the projects root, 2026-12-13): a fresh trace counts
  all the same - rule 2 comes before rule 3. The clock waits for the next input, as after a
  pause, and books to the trace; when the trace goes stale it stands again. Before, it stood
  and the trace was kept but never counted. Stopped by hand stays stopped.
- **A prompt in no project**: no trace, the active project counts (until the buffer, 4.7).
- **A project outside the clock's root** (it cannot write there): those minutes are not counted
  live; `seiton time backfill` adds them later from the transcripts, because no clock row
  covers them. Since the clock serves the whole home (7.2, point 5), this is only a project
  outside the home, e.g. on a disk under `/media`.

### 4.7 The buffer

Time with input but without a sure project is not lost and not guessed into a project: it goes
to a project of its own, **Puffer** (a folder of the person's, e.g. `~/Dokumente/Puffer`, created
on first use). Typical: a browser with a video after work in a project, reading the news.

- The time screen asks **afterwards and gathered**, not with a popup at the moment: "Yesterday
  14:10-14:50: Puffer. Move to ...?" with the projects worked on that day, and "Freizeit".
- **Freizeit** is a project like any other (a buffer that stays): it makes visible where the
  day went, and it is never on an invoice.
- Moving a stretch from the buffer turns its rows `korrigiert`.
- The dead man's button (4.3) stays for videos; its "No" ends the stretch as before.

**When the active project is unsure** (decided 2026-12-13). The Headline always has an active
project, so "no project" alone would leave the buffer empty, and a video after work would go on
counting there. So the active project **holds only a while after the last sign of work in it**:
15 minutes to begin with (`Time/activeHoldMinutes`, 0: it holds forever). Signs are:

- choosing it in the Headline (a switch of the active project);
- a trace in it (4.6), as long as it is fresh, and the moment it goes stale;
- Start by hand: a stretch counted by hand never goes to the buffer (rule 1).

- **the dead man's key**: Caps Lock pressed twice (2026-12-13), "I work here". No program may
  read another window's keys (under Wayland not at all), but the Caps Lock lamp is a file
  everybody may read (`/sys/class/leds/<input>::capslock/brightness`): the Headline looks at it
  every 40 ms (`apps/Headline/caps_watch.py`, `core/caps_lock.py`), and two turns within a
  second are the double press - after it Caps Lock is as it was. It drops `here` for the clock
  (`Clock.here`): the hold begins anew, minutes going to the buffer come back to the active
  project, a question is answered yes; a stopped clock stays stopped. The stopwatch in the
  Headline flashes. Not where no lamp can be read (a keyboard the kernel shows none for), nor
  when Caps Lock is mapped to another key.

A trace in another project is no sign for the active one: after an hour in Claude in SEITON
with Gesundheit active, the minutes after the trace go to the buffer, not to Gesundheit. Coming
back from a pause longer than the hold, the time goes to the buffer until a sign. The cost:
long work without a trace (LibreOffice, Scope) lands in the buffer too and is moved afterwards.

Built (2026-12-13):

- **Clock** (`core/clock.py`): `ClockSettings.hold` and `.buffer`; the last sign is kept, and
  each step the running stretch follows where the minutes go (`_follow`). It goes into the
  buffer at the end of the hold, not at the step that sees it; from a trace it goes when the
  trace goes stale. A buffered row has the note `aktiv: <project>`, offered first when moving.
- **Launcher** (`cli/seiton_clock.py`): makes `Puffer` and `Freizeit` projects outside the
  sandbox, in the root where a `Puffer` project already is (moved with the others, 2026-12-26),
  else in `~/Dokumente` when it is a root, else in the first root (`core/time_buffer.py`), and
  gives the clock `--buffer` and `--hold`.
- **Time screen**: a tab *Buffer (n)* lists what waits, oldest first; each row with a choice
  (the project that was active first, then Freizeit and the projects worked on last) and
  *Move*: written into the project as `korrigiert`, note `aus dem Puffer`, then taken out of
  the buffer. The hold is set on the settings tab.
- **Several at once** (2026-12-13): with more than one row waiting, each has a tick, *Select
  all* ticks them all, and one choice above with *Move n* moves the ticked ones together.
- The red dial and the stopwatch in the Headline: 4.8.

### 4.8 How sure the clock is

The clock knows how sure its booking is, and says it, in the dial (5) and the widget:

| Colour | Meaning | When |
|---|---|---|
| green | all clear | a fresh trace, or the active project with input and no trace elsewhere |
| orange | getting unsure | the last trace is getting old (over half the hold time), or a video holds the session awake (4.3) |
| red | no idea | input, but neither a trace nor an active project: the minute goes to the buffer |
| grey | stands | pause, stopped by hand |

Built (2026-12-13): `Clock.certainty()` gives the colour; orange also when the active project
is past half its hold (4.7), red also for a trace into a project the clock cannot write. The
Headline hands on when the trace's prompt was written (`HeadlineTrace.at`), so the trace's age
is known while it stays the same. The widget's view carries `light` and `lightText`
("Projektzuordnung wird ungewiss", "Zeit geht in den Puffer"); the time screen colours its dial
with them and says the reason on two lines in the dial's upper half. The colours are the quiet ones of the SEITON logo (`assets/brand/seiton-icon.svg`): green `#b2e3bb`, sand
`#ebd19c`, red `#e2402b`. The stopwatch in the Headline's title line takes the same colours
while it counts (`light` in the widget's view, `apps/Headline/widgets.py`); stopped by hand it
stays red and struck through, calm it stays pale. Unless green, its tooltip says why.

### 4.9 Adding the past from traces (planned)

The transcripts go back further than the clock (Claude since 18 October 2026, the clock only
16-19 November and from 13 December). A tool adds the past roughly, kind `nachgetragen`, note
"aus Claude-Protokollen, geschätzt", one row per day and project:

- **Where the clock did not run**: all the person's prompts of all projects in one row of time
  (one cannot be at two places); the time between two prompts goes to the project of the
  second (there one read the answer and wrote), at most the hold time (5 minutes). More is a
  pause, a video, something else.
- **Where the clock ran**: its minutes are given anew by 4.6. Its 22.8 hours of 17-19 November
  all went to DesertGreener (it was preset); the transcripts show 237 prompts in that time,
  152 of them in SEITON and only 30 in DesertGreener.
- Shown first as a list to confirm, written only then.
- Built so far (2026-12-13): the list, `seiton time backfill` (`core/time_traces.py`). The
  stretches the files hold with a From are left out (the projects the clock's ledger names are
  read as well), days added from the transcripts before are not added again, and a folder that
  moved is followed with `--moved OLD=NEW`; one that is gone is listed under "in no project".
  The first prompt after a pause gets the hold time too (reading and writing it took time).
  `--write` writes the rows, each into the time file of its nearest project only; a parent
  shows them by collecting its children (`time_log.collect`), so `~/Dokumente` sums all the
  projects below it and nothing is written twice. Writing again adds nothing.
  Giving the clock's minutes anew: `seiton time reassign PROJECT` (`regive`). Each minute of
  the clock's rows (`auto`) in the project goes to the project of the trace piece around its
  middle, the same pieces as above; a minute without a trace stays (rule 3: the active
  project). The parts that stay replace the row in place, the others are added in their
  project as `korrigiert` with the note "nach Claude-Spuren, vorher PROJECT". Rows started
  by hand (`manuell`) stay as they are: the person chose them. A second run finds nothing.
  The clock's ledger (its sums per day, for the widget) is not changed.

What the transcripts showed (13 December 2026, all projects): 2904 prompts on 50 days, on 41
days in more than one project, 518 switches within an hour. Between two prompts median 3.7
minutes; on the ten busiest days median 3, three quarters under 6, nine in ten under 12, with no
clear knee - hence 5 minutes. Compared with the clock on 17-19 November, the traces cover only
about half of the measured time even when generous (some 13 of 22.8 hours): testing, reading,
file work leave no trace. **Traces alone give a lower bound**; with the clock they are the
attribution, not the measure.

## 5. The Time Screen

Opened by a click on the widget in the Headline; a small window of the time tracking itself
(`apps/Time/TimeScreen.py`, `apps/Time/main.qml`, `apps/Time/model.py`), with the person's own rights, not the
sandboxed clock's (decided 2026-11-17; first planned as a page like Setup in Scope's top bar).
It talks to the running clock as the Headline does: it reads the clock's view and drops
commands. One per user (2026-11-18, `apps/Time/instance.py`): a later start - the stopwatch in
the Headline, the launcher - brings the one open to the front. Its own icon, a stopwatch
(`assets/brand/seiton-time.svg`), so it is told apart from SEITON's box in the taskbar.

- **Now**: the active project, today's time in it, Start/Stop. In the middle a dial
  (2026-11-18, `apps/Time/TimeDial.qml`) that only shows whether the clock runs: while it counts
  a green wedge grows round once a minute (the red hand went, 2026-11-19); standing, the
  wedge stays where it was, grey, and "gestoppt" stands in red when stopped by hand. The wedge
  is no measure: it begins at the top and, started again, goes on from where it stood. A click
  on Start or Stop moves the dial at once; the screen then reads the clock four times a second
  for three seconds (else every 5 s - it lagged up to six seconds behind the click). Today's time
  in the middle as `h:mm h`. Top down (2026-11-19): the person counted, with the system's picture
  (AccountsService, else `~/.face`; without one the first letter); Stop and Start evenly; the
  dial. Under the dial (2026-12-13) **today as a ribbon**, as the overview's day with its
  legend, but over all one's projects: one's own rows in the projects worked on lately (the
  clock's ledger), the active one, the buffer and Freizeit; the piece under way, not written
  yet, outlined (the clock's view says where it is booked, `booked`). A red buffer stretch is
  moved right there. One `DayRibbon.qml` serves both.
- **Entries**: one's own rows of the active project, newest first; edit, delete, **Add**.
  Choosing another project: not built yet.
- **Overview**: the active project with its children (section 3), by period (today, this week,
  this month, all); sums per project and per person. Not built yet: choosing another project,
  filtering by person and kind, an own range, export as CSV for an invoice.
- **The dial in traffic-light colours** (built 2026-12-13): the wedge takes the colour of 4.8,
  green, orange or red in the logo's quiet colours, instead of always green; grey when it
  stands. Unless green, the reason stands under the time. One sees at a glance whether the
  clock knows where the time goes.
- **Pictures in the overview** (built 2026-12-13; numbers in `core/time_pictures.py`, drawn by
  `apps/Time/Pictures.qml` above the sums, which scroll now). A project has the colour it was
  given in Scope (`.seiton/Color.md`, else `.seiton/Project.md`) - its own, not a parent's, so
  each keeps one in a stacked bar; without one it keeps one of the logo's quiet colours by its
  path (the same each time). The sums by project show it. The buffer's stretches in the ribbon are there wherever the buffer lies, and
  a click on one offers "Move to ..." (Freizeit, then the projects worked on last):
  - *A year as squares*, as GitHub shows contributions: one square per day, the darker the more
    hours; a click on a day opens it. Per project or for all.
  - *Weeks as bars*: one bar per day, stacked by project in the projects' colours (Headline),
    the buffer hatched, Freizeit pale.
  - *A day as a ribbon*: the stretches on a time line from morning to night, coloured by
    project; the buffer's stretches red with "Move to ...", so the gathered question of 4.7 is
    asked right there.
- **Rounding** (for invoices) is only done in the overview and the export, never in the file
  (decided 2026-11-16): none, or to 5, 10, 15 or 30 minutes, upwards or to the nearest, per
  stretch or per day.
- **Settings** (a tab of its own): pause limit, automatic resume, the dead man's button on/off,
  the rounding step, and what the widget shows beside the projects worked on last. Kept in
  `core/settings.py`, section Time; upwards/nearest and per stretch/day are there
  (`Time/roundMode`, `Time/roundPer`) but not on the screen yet. The clock takes changes when
  it starts anew.

Setup (Scope) has no "Time" part: the settings are on the time screen.

## 6. Parts

| Part | Where | What |
|---|---|---|
| The file | `core/time_log.py` | read and write a person's file; rows, kinds, merging of short gaps, midnight |
| Collecting | `core/time_log.py` | a project with its children, filters, sums |
| The clock | `core/clock.py` | the states (stands, runs, paused, asks, stopped by hand), driven by events and a clock; no Qt, no system calls |
| Sources | `core/clock_sources.py` | `IdleSource` (X11, Wayland, fake), inhibitors, the active project |
| The program | `daemon/clock_daemon.py` (`seiton-clock`) | runs the clock every 15 s, writes its widget's view |
| The launcher | `cli/seiton_clock.py` | mounts the role's drive, starts the clock in its sandbox (section 7.2); one clock per user |
| The widget | `core/clock_widget.py`; shown by the Headline (apps/Scope/Designdocument Headline.md, 3a) | its view (`view.json`) and command files, a small ledger of the projects worked on last |
| The screen | `apps/Time/` | the time screen as its own window with its settings (section 5) |

The clock is a program of its own rather than a part of Scope: it has to run when no Scope
window is open, and it gets a role of its own (section 7).

## 7. The Role of the Clock

### 7.1 What it may

The clock may:

- **write** `0_Admin/Zeitaufwand/` in every project;
- **read** which project is active, and the idle time;
- nothing else: no other folder, no home directory.

This rule is written down once, readable, where SEITON keeps the user's programs
(`~/.config/seiton/Programs.md`, new):

```markdown
# Programs

## Zeiterfassung
- Program: seiton-clock
- /0_Admin/Zeitaufwand/: read, write
```

The path is a path in every project, as in `ACLs.md`. That is the point of fixed folders: one
rule fits all projects, including those that do not exist yet.

### 7.2 How it is enforced

Built 16 November 2026 (step 4). The clock does not write the projects directly:

1. **Its own drive.** `cli/seiton_clock.py` mounts a perspective drive of the clock's own
   (`core/role_drive.py`) at `$XDG_RUNTIME_DIR/seiton-drives/seiton-clock`. Every access on it
   must be allowed by the role (`Programs.md`, `core/programs.py`) and by the person's ACLs, the
   role asked first. Which program asks is told by the mount point, not by a process number: the
   clock only ever sees this drive.
2. **No fallback.** The general drive shows the project itself (or the nearest folder above)
   where a department folder is missing, for "Save as" in LibreOffice. For a role that would show
   more than the role allows (all of `0_Admin` in a project without `Zeitaufwand`). The drive of
   a role shows a missing folder empty and bears it when something is saved into it.
3. **Ways through projects.** A way in the drive goes on through a project to its subprojects
   (`/0_Admin/Zeitaufwand/Projekte/Firma/7_Arbeit/Kunde Huber`), after what the department
   folder holds; this holds for every drive (decided 2026-11-16).
4. **The sandbox** (`core/sandbox.py`, bubblewrap): the system read-only; home, `/tmp` (and
   with it the X11 socket), the runtime folder and the projects root hidden; the code read-only
   again; a cleared environment without `DISPLAY`. Inside, at `/tmp/seiton`:
   - `0_Admin/Zeitaufwand`: the role's folder from its drive, read and write;
   - `state`: the clock's state (`~/.local/state/seiton`), read and write;
   - `run`: the folder of `active-project.json`, read only;
   - `widget`: the widget's folder (`$XDG_RUNTIME_DIR/seiton-clock`: `view.json`, the commands
     the Headline drops), read and write;
   - and the session bus.
5. **Every root: one drive over the home** (2026-12-13, review 2026-11-18, Z5). Started
   without `--projects-root` the clock serves the home folder itself, so the projects of every
   root below it count: `~/Dokumente`, `~/BigNumbers`, `~/Development/Tesserakt`, and the roots
   themselves, which a drive over a root could not reach (its ways start below it). Before,
   it took the first root below the home - and when `~/BigNumbers` became a project, that
   was suddenly it, and the time in `~/Dokumente` was not counted.
   - **Not a drive per root**: nine drives would be nine FUSE processes and nine binds; the
     one drive over the home needs neither more code in the sandbox nor in the clock.
   - **The departments come from the role**, not from templates: the home has none. The drive
     shows only the role's first folders (`0_Admin`), a missing department folder empty.
   - **The fence stays**: the role allows only `0_Admin/Zeitaufwand/{Self}.md` inside a
     project, the person's ACLs are asked after it; a path in no project (`~/.ssh`) is never
     reached.
   - **No search on the way**: a plain folder on a way (`~/Development`) is not searched for
     projects when the way itself goes on to one - over the home such a search may take
     minutes. Only listing a shelf still searches.
   An active project outside the home counts as no project: the clock does not show time it
   could not write.
6. **Written in place.** Through the drive the person may write their own file
   (`/0_Admin/Zeitaufwand/{Self}.md`), nothing beside it, so the clock writes the file itself
   anew instead of a helper file swapped in (review 2026-11-18, Z6).
7. **A gone project waits.** When a project was moved or renamed, the drive does not show it,
   and making its way would fall back to the project above it: the row landed there in a
   folder `0_Admin/Zeitaufwand/<name>/` of its own (2026-12-26). The clock writes only where
   the drive shows the project; otherwise the row stays pending, as outside the sandbox
   (`daemon/clock_daemon.py`, `_add_where_the_project_is`).

   The projects root is hidden even where it lies inside the code (`SEITON_Test` in the
   repository): a kept folder would show it again.

   bwrap does not pass signals on. The clock is the sandbox's first process (`--as-pid-1`),
   bwrap tells the launcher its pid (`--info-fd`), and the launcher sends it SIGTERM when it is
   ended itself (logout): the clock then closes its running stretch at its last activity.
   bwrap writes that word in pieces and then closes the fd: the launcher reads it to its end
   (2026-12-13: read once, it got only the beginning, knew no pid and swallowed SIGTERM - the
   clock went on counting). Without the word it finds the clock as bwrap's child in `/proc`.

A new project appears in the perspective by itself; no rule and no mount has to change. This is
"what is a data silo today becomes a perspective with rights" made real: the clock sees the
time files of all projects, as its own silo, and they still lie in the projects.

Tried on the test machine (16 November 2026), with a plain folder standing in for the drive:
inside, the home holds only the way to the code, `.ssh` is not there, no X11 socket and no
`DISPLAY`, the code and `run` are read-only, the hidden `SEITON_Test/Projekte` is empty (8 entries
outside), the idle time comes over the session bus, and the clock writes its rows through the
bound folder. The drive itself could not be mounted from the development tool (its processes run
with `no_new_privs`, so the setuid `fusermount` is refused); that is to be tried from a normal
session.

### 7.3 What the prototype does not close

- **X11** is not needed where the desktop's idle monitor answers over D-Bus (Cinnamon, GNOME,
  KDE; under Wayland KDE's screen lock): the sandbox has no X socket. Only the last resort, the XScreenSaver extension, would need
  it, and on X11 any client with the socket can read the keyboard (the hole Flatpak has on X11).
  The sandbox does not give it.
- **D-Bus**: idle time and inhibitors are asked over the session bus. Without a filter
  (Flatpak's `xdg-dbus-proxy`) the clock could also talk to other services. A filter is a later
  step.
- **Outside the home**, the system is visible read-only, except what is hidden (`/tmp`, the
  runtime folder, the projects root). Other disks under `/media` or `/mnt` are to be hidden too.
- A program started past SEITON is not in the fence.

### 7.4 What the ACLs need

The clock writes as the person. In many projects a person may not write `0_Admin` (in the
standard template only the folder's own role may). The rule needed is **"everyone writes their
own time file"**: a right on a file named after oneself. This is new in the ACLs:

```markdown
## Everyone
- /0_Admin/Zeitaufwand/{Self}.md: read, write
```

`## Everyone` holds rules for every person in `# Users`, and `{Self}` is the asking person, as
`{Folder}` is the folder's role (decided 2026-11-16; "Designdocument ACLs.md", 2.5). Reading
the others' files is then a normal right (for example the project's admin reads all of
`0_Admin/Zeitaufwand/`).

## 8. Later: the Phone

Not part of the first steps, written down so the design leaves room for it:

- **Switching projects on the phone**, for holidays or for work on the road from one job to the
  next. The phone writes the active project into the person's own place in the cloud, and the
  clock and the Headline follow.
- **Photos by the time line**: the Nextcloud app already uploads photos into a folder. SEITON
  puts each photo, by the time it was taken, into the project that was active then (the time
  files are the time line): `9_Dokumentation/92_Bilder`. A photo from a time without a project
  stays in the inbox.
- **Receipts**: photographed in the app as a receipt, they land in
  `4_Finanz/44_Rechnungen/Eingang` of the active project, and the time screen can add the trip
  as a `nachgetragen` stretch.
- A small app of its own comes after that: switch project, start/stop, photograph a receipt.

## 9. Steps

Each step with its tests first (fake clock, fake idle source, tmp projects).

1. **The file and collecting** (`core/time_log.py`): read, write, merge gaps, midnight, a parent
   with its children, filters.
2. **The clock** (`core/clock.py`): all states and transitions, the pause limit, the dead man's
   button, by hand, crash recovery from `clock.json`.
3. **The sources**: X11 idle time and inhibitors on the test machine (Cinnamon, X11); Wayland
   after that.
4. **The program** `seiton-clock` and its role: the perspective `0_Admin/Zeitaufwand` from the
   FUSE drive, the start in bubblewrap, `Programs.md`; `{Self}` in the ACLs.
5. **The widget and the time screen** (decided 2026-11-17): the time tracking is a program of its
   own that puts itself into the Headline as a widget, and may be missing or replaced; the
   Headline writes the active project; the time screen is the time tracking's own window, with
   the person's rights, and holds its settings (apps/Scope/Designdocument Headline.md, 3a). The last
   three projects worked on with their time, and "More", in the Headline's panel.
6. Later: the phone (section 8).
7. **Traces and the buffer** (4.6-4.9): the Claude trace source and the rule "one minute, one
   project"; the buffer and Freizeit; the dial's colours; adding the past from the transcripts;
   then the pictures in the overview.

## 10. Decisions (16 November 2026)

1. **Time zones**: readability. Local time, an offset only away from home (section 2.1; the
   offset is not written yet).
2. **Columns**: `Datum | Von | Dauer | Art | Notiz`, no "Bis": it is redundant, and it confuses
   when summer time begins or ends. In the user's language, SEITON reads German and English.
3. **`{Self}`** in the ACLs, in a new section `## Everyone` (section 7.4).
4. **Several computers** at once: one file per person all the same; the rare conflict is
   accepted. When the cloud leaves a conflict copy (`Oliver (conflicted copy ...).md`), the time
   screen shows it and offers to merge it. Built so far: the overview says how many conflict
   copies there are and counts them apart; merging is not built.
5. **Rounding**: configurable, only in the overview and the export (section 5).
