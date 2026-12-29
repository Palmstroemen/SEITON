# SEITON Desk Profiles - Design Document (Draft)

## 1. Purpose

`Desk.md` defines a project-aware desktop profile for SEITON.
It controls environment-facing preferences (for example wallpaper and theme) while SEITON remains the source of truth.

The MVP targets deterministic behavior:
- resolve the active desk profile from the current path,
- apply it only when the effective source changes,
- delegate actual desktop changes to backend adapters (KDE, GNOME, Cinnamon).

How the desktop follows the projects, and how user changes are kept, is section 12.

## 2. Core Principles

- Path-based inheritance with "nearest ancestor wins"
- Explicit, file-first configuration in `/.seiton/Desk.md`
- Safe defaults and graceful fallback when profiles are missing or invalid
- Backend-agnostic core, backend-specific adapters
- Idempotent application (no repeated apply for same effective profile)

## 3. File Location and Resolution

### Canonical location

Primary candidate:
- `/.seiton/Desk.md` (a `.MyOS/Desk.md` from before the rename is no longer read; `python3 cli/migrate_name.py` moves it over)

Optional compatibility candidate:
- `/Desk.md` at folder root (disabled by default; `SEITON_DESK_INCLUDE_ROOT=1` switches it on)

### Resolver algorithm

For each context change:
1. Start at target directory (`cwd` or active file parent).
2. Walk upward, **at most to the top project** of the projects tree (e.g. `/Projekte`);
   folders outside the projects tree have no desk search at all.
3. Pick first matching candidate path. A `Desk.md` without values that says
   `Inherit: not` stops the search.
4. If none is found, use the system default (the user's own desktop, section 12).
5. Each setting the found `Desk.md` leaves open comes from the next `Desk.md` above that
   has it, at last from the system default (see 4).

This rule removes direction-specific logic (no separate "going up/down" behavior).
Resolver implementation should remain generic (for example `find_config_in_parents(path, "Desk.md")`)
instead of introducing file-specific API methods.

## 4. Inheritance Semantics

- Child projects inherit desk settings automatically when they have no local `Desk.md`.
- No copy of `Desk.md` is required in each subproject.
- Moving from a nested folder with local `Desk.md` to parent context activates the next ancestor profile.
- Template-root desk files participate naturally if they are in the active upward path.
- **Each setting is inherited on its own** (decided 2026-10-21): a `Desk.md` with only a
  wallpaper still gets theme and panel theme from the desks above, at last from the system
  default. Otherwise the value of the project visited before would simply stay (a blue
  taskbar from Garten would stay blue in Haus).
- `WallpaperPreset` and `WallpaperPath` count as one setting. An inherited relative
  `WallpaperPreset` stays relative to its own `Desk.md` (and inside its folder).
- `ProjectIcon` is not inherited: it belongs to its project.
- `Inherit: not` takes nothing from the desks above, only from the system default.

## 5. MVP Config Schema

Expected top-level section:

```md
# Desk
ThemePreset: BreezeDark
PanelTheme: Mint-Y-Dark-Teal
WallpaperPreset: finance_clean_01
WallpaperPath: /absolute/or/project/relative/path.png
RecentPolicy: project-first
ProjectIcon: plant
Inherit: dynamic

## Taskbar
- nemo.desktop
- firefox.desktop
- md.obsidian.Obsidian.desktop:flatpak
```

Notes:
- `ThemePreset`: theme of the applications (GTK theme; KDE look-and-feel package).
- `PanelTheme`: theme of taskbar, menus and notifications (Cinnamon "Desktop" theme,
  `org.cinnamon.theme name`; KDE: the Plasma style, `breeze-dark`); visible even with many
  windows open. Plain GNOME has none (skipped).
- Values may contain spaces (`PanelTheme: Linux Mint`, paths); blank lines, notes and
  `<!-- comments -->` do not end the section (unlike the general config parser, which
  dropped every setting after such a line).
- `WallpaperPreset`: a picture relative to the `Desk.md` (must stay inside its folder) or
  an absolute path; symbolic names are not implemented.
- `WallpaperPath`: optional direct override (plain path; SEITON writes this one). On KDE
  also a wallpaper package (a folder such as `/usr/share/wallpapers/Altai`).
- `## Wallpapers`: only where monitors show different pictures, `- <monitor>: <path>` each
  (`- DP-1: /home/anna/Bilder/links.jpg`; Cinnamon 6.8 and newer). A monitor not named, and
  desktops with one picture for all, show `WallpaperPath`. Both are one setting: a desk with
  its own `WallpaperPath` inherits no `## Wallpapers`. SEITON takes the list away again when
  all monitors show the same.
- `## Taskbar`: the programs pinned to the taskbar, a list of `.desktop` ids (Cinnamon
  adds `:flatpak` for Flatpak apps), in this order. Running programs are not touched.
  A heading without items means "nothing pinned"; no heading means "inherited" (see 4).
  Replaces the earlier `DockPreset` idea (a preset name would need a list elsewhere).
  Plain `.desktop` ids are not pretty; Scope can show the program names later.
- Subheadings stay inside `# Desk`; a heading of the same or a higher level ends it.
- `ProjectIcon`: icon of the project in Scope (theme icon name, path or URL).
- `RecentPolicy`: reserved, not used yet. It is read, inherited and counted in the profile's
  hash, but nothing acts on it (KDE only logs a step, and only with the developer switch
  `SEITON_DESK_KDE_RECENT_ENABLE=1`).
- `Inherit`: recognized values `dynamic | fix | not` (default `dynamic`).

## 6. Precedence Rules

When multiple sources can provide a desk profile:

1. A given desk file (`manual_desk`; Scope passes the lens' Desk, "Designdocument Perspective Resolver MVP.md", A5)  
2. The desk named by the active filter (`## Desk` in a `Filter.md`; must stay inside the filter's folder)  
3. Nearest ancestor `/.seiton/Desk.md`  
4. Fallback desk profile (the system default `~/.config/seiton/Desk.md`, section 12; `SEITON_DESK_FALLBACK` for tests)  

If both root `Desk.md` and `/.seiton/Desk.md` are enabled for one directory, `/.seiton/Desk.md` wins.

## 7. Runtime Apply Rules

- Resolve on every context update.
- Compute `source_path + content_hash` as active profile identity.
- Skip apply when identity is unchanged.
- Apply in stable order:
  1) theme,
  2) panel theme,
  3) wallpaper,
  4) taskbar (step "dock"),
  5) recents policy (reserved, nothing happens yet; see 5).

## 8. Backend Model

Core modules do not call KDE directly.
They call a backend interface, for example:
- `apply_theme(config)`
- `apply_wallpaper(config)`
- `apply_dock(config)`

Backends (`core/desktop_backends/`), chosen from `XDG_CURRENT_DESKTOP`:
- **KDE**: `lookandfeeltool -a <theme>` (look-and-feel package), `plasma-apply-desktoptheme
  <name>` (Plasma style = panel theme), `plasma-apply-wallpaperimage <path or package>`.
  Reads the KDE config files (`XDG_CONFIG_HOME`): `kdeglobals` `[KDE] LookAndFeelPackage`,
  `plasmarc` `[Theme] name`, and the picture of the first desktop (the containment with an
  `activityId`) in `plasma-org.kde.plasma.desktop-appletsrc`. Plasma writes only what
  differs from its defaults, so on a Plasma never changed these are empty (Fedora 45,
  Plasma 6.8.1); then the defaults count: `kdedefaults/package`, `kdedefaults/plasmarc` and
  the `[Wallpaper] Image` of the look-and-feel package's `contents/defaults` (else Plasma's
  `Next`). Without them the user's own desktop would never be kept (section 12).
- **Cinnamon / GNOME** (`gnome.py`): `gsettings` on `org.cinnamon.desktop.*` resp.
  `org.gnome.desktop.*` — wallpaper `picture-uri` (GNOME also `picture-uri-dark`),
  theme = application theme `gtk-theme`, panel theme = `org.cinnamon.theme name`
  (Cinnamon only).
  **Cinnamon 6.8** (Linux Mint 27) keeps an entry per monitor in `picture-uri-list`;
  `picture-uri` is empty then, and setting it would replace all entries by one. SEITON
  changes only the pictures in the list: a project's picture goes to every monitor, the
  entries with their placement and colours, and `background-mode` stay the user's. A slideshow
  keeps running and replaces the picture at its next turn.
- **Taskbar**: GNOME `org.gnome.shell favorite-apps`. Cinnamon keeps the pinned programs
  in the settings file of its window list applet,
  `~/.config/cinnamon/spices/grouped-window-list@cinnamon.org/<instance>.json`
  (`pinned-apps`; the instance from `org.cinnamon enabled-applets`, the first window
  list only). SEITON changes only `pinned-apps.value` there (atomically; everything else,
  `__md5__` included, stays). The applet does not react to the file by itself
  (Cinnamon 6.0: no callback for `pinned-apps`), so SEITON then calls over D-Bus
  `org.Cinnamon.updateSetting` (reload the file) and `org.Cinnamon.activateCallback
  updateFavorites` (the applet reloads its pinned programs). If that fails, the file is
  written and Cinnamon shows it at its next start. KDE (launchers in
  `plasma-org.kde.plasma.desktop-appletsrc`, changed through Plasma scripting) is not
  built yet.
- Every backend can also `capture()` the desktop as it is (themes, wallpaper, taskbar).
Other desktop environments can be added later without changing `Desk.md` schema.
Security: commands are argv lists (no shell); theme names are checked (no leading `-`,
no quotes or control characters).

## 9. Safety and Failure Behavior

- Missing `Desk.md`: no crash, continue with fallback/none.
- Parse errors: skip invalid profile and continue upward/fallback.
- `Inherit: not` in a local `Desk.md` stops the upward search (system default applies,
  also for the settings it leaves open).
- Backend command failure: report structured error, keep app alive.
- A theme that is not installed on this desktop (a `Desk.md` written on Mint, opened on
  KDE) is skipped, not failed: the rest of the desk still applies. Looked for in the data
  folders (`XDG_DATA_HOME`, `XDG_DATA_DIRS`): GTK themes in `themes/` and `~/.themes`
  (GTK's built-in Adwaita and HighContrast need none), Cinnamon panel themes in
  `themes/<name>/cinnamon`, KDE in `plasma/look-and-feel/` and `plasma/desktoptheme/`.
  When none of those folders exists, nothing can be told and the theme is tried.
  Separate values per desktop in one `Desk.md` (`## KDE` …) only when someone uses one
  project on two desktops (decided 2026-11-30).
- Partial apply failure: keep last successful profile marker unchanged.

## 10. Operational Controls (MVP)

Always on, no switch in the UI (decided 2026-10-21). Environment variables only serve
development and tests:
- `SEITON_DESK_BACKEND=auto|kde|cinnamon|gnome|none` (default `auto`); the tests run with
  `none` (root `conftest.py`), so a test run never changes the real desktop.
- `SEITON_DESK_ENABLE=0` / `SEITON_DESK_DRY_RUN=1` to switch applying off / only log it.
- Further: `SEITON_DESK_INCLUDE_ROOT`, `SEITON_DESK_DISABLE_FILTER`, `SEITON_DESK_FALLBACK`,
  `SEITON_DESK_KDE_RECENT_ENABLE` (`core/desk_runtime.py`, `core/desktop_backends/kde.py`).
- The former names (`MYOS_DESK_...`) are still read when the `SEITON_` one is not set.

## 11. Acceptance Criteria (MVP)

- Nearest valid `/.seiton/Desk.md` is resolved deterministically.
- Entering subprojects without local desk does not trigger re-apply.
- Leaving a local desk area activates the next ancestor profile.
- Broken configs do not crash navigation.
- KDE integration is capability-gated and observable through logs.

## 12. The Desktop Follows the Projects (decided 2026-10-21)

- **Inside the projects tree** (`/Projekte` and below) the nearest `Desk.md` applies (see
  3); `/Projekte/.seiton/Desk.md` is the fallback for all projects.
- **Outside** (Documents, Music, …) the user's own desktop applies: the **system
  default**, `~/.config/seiton/Desk.md`. Desktops do not keep a second copy of their
  settings once SEITON changed them, so SEITON saves the user's desktop there once, before it
  changes anything.
- **Changes by the user are kept, without asking**: when the desktop differs from what
  SEITON set last, SEITON writes themes, wallpaper and taskbar into the `.seiton/Desk.md` of the project
  where the user was (creating it), keeping every other line (`ProjectIcon`, …).
  Outside projects the change goes into the system default. There is no "where to save"
  question: where it lands is not the user's concern.
- **Scope and PostFix** both follow (PostFix with the folder of the open note). They
  share what SEITON set last in `~/.config/seiton/desk-state.json`, so neither takes the
  other's switch for a change by the user.
- Open: projects shared by several people (sync, team) would get the personal desktop
  of whoever changed it; belongs to the sharing model.
- A setting SEITON has never set (e.g. the taskbar, which older versions did not read) is
  the user's own: when the system default lacks it, SEITON adds it there.
- **Closing Scope** (or PostFix) keeps the look last used; SEITON does not restore the
  user's own desktop then (decided 2026-10-22).
- Observed (2026-10-21): switching the panel theme makes Cinnamon reload its theme, and
  the order of the windows in the taskbar changed. SEITON only switches when the profile
  differs; keep an eye on it.
- Ideas from the user: finance golden, law dark green, music purple, cars a dark theme.

