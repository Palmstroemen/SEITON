# SEITON Markdown Thumbnailing (Linux)

## Goal

Show attractive previews for `*.md` files in common Linux file browsers (Nautilus, Dolphin, Nemo, Thunar where supported) using the Freedesktop thumbnail standard, without changing Markdown file content.

## Architecture

- **Renderer:** `core/thumbnailer/markdown_thumbnailer.py`
- **CLI entrypoint:** `scripts/seiton_md_thumbnailer.py`
- **Thumbnailer registration:** `installer/seiton-md.thumbnailer` (a template; the installer fills in the paths)
- **Installer integration:** every `./install.sh`, without them: `--no-thumbnailer` (`installer/seiton_install.py`, `thumbnailer()`)

## Freedesktop Integration

`seiton-md.thumbnailer` declares:
- MIME types: `text/markdown`, `text/x-markdown`
- command contract: `%i` input path, `%o` output png, `%s` requested size

Installed user-local to:
- `~/.local/share/thumbnailers/seiton-md.thumbnailer`

`./install.sh` writes it with the venv's Python and the installed version's path (quoted), lists
it for `./install.sh --uninstall` and removes definitions under the former name
(`myos-md.thumbnailer`, `myos-markdown.thumbnailer`), which would render every preview twice.

**File browsers with a sandbox** (GNOME's Nautilus, Nemo since Cinnamon 6.8 / Linux Mint 27) start
thumbnailers in bubblewrap, which shows `/usr` but not the home folder: the venv and the version
are not there. The installer tells them by their library (`bwrap` in `libcinnamon-desktop` or
`libgnome-desktop`) and then, after asking, with sudo:
- puts the renderer and what it imports into `/usr/local/lib/seiton-md-thumbnailer` and
  `installer/seiton-md-system.thumbnailer` into `/usr/local/share/thumbnailers`; it runs with the
  system's Python and Pillow (`python3-pil`, installed when missing)
- takes the entry in the home away: it would win over the system's and fail
- on an update asks only when the renderer has changed

Without sudo the entry in the home stays, for file browsers without a sandbox. Every install also
clears the marks of failed Markdown previews (`~/.cache/thumbnails/fail`): the file browsers would
not try those files again.

In the sandbox the renderer sees a copy of the file in `/tmp`: a file in `.seiton` is not known as
such there and is drawn as a note, not as a config card.

## Rendering Rules

- square PNG output (`size x size`)
- note style: from `note_style` in the frontmatter, else detected (files in `.seiton`: config
  card; a long chat: speech bubble; fewer than 10 lines: Post-it; fewer than 100: A4 sheet;
  else notebook). The styles and their names: `installer/thumbnailer.md`.
- background color from markdown:
  - first `background_color: #hex` in YAML frontmatter
  - fallback: first body line matching same key
  - default: depends on the style (Post-it `#fff59d`)
- subtle border per style (Post-it: a folded corner) for the "note" look
- readable snippet (first meaningful lines, markdown syntax stripped: emphasis, code, links,
  pictures, quotes, checkboxes; `4_Finanz` keeps its underscore)
- lines are broken by their drawn width, so none runs over the paper's edge; "…" only where
  the text goes on

## Security Rules

- remove script tags (`<script>...</script>`)
- strip HTML tags from preview text
- strip control characters
- markdown links render as text label only (`[label](url)` -> `label`)
- ignore executable URL schemes in preview context (`javascript:`, `data:text/html`)
- no execution of markdown/HTML/javascript during thumbnailing

## Performance Rules

- no network access
- no external process execution
- bounded output size (`64..1024`)
- small in-memory operations only

## Rollout (Suggested)

1. Enable current Linux thumbnailer flow (done in this phase).
2. Add optional cache invalidation helper for development/debugging.
3. Expand metadata support (e.g., project tint fallback from `.seiton` context).
4. Add non-Linux adapters later (Windows preview handlers, macOS QuickLook plugin).
