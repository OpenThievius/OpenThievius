# Tauri launcher

The desktop launcher lives in `launcher/`. It uses a Rust and Tauri 2 backend
with a Svelte 5 interface. Rust owns disc recognition, setup, configuration,
data movement, and launching. The interface calls discrete Tauri commands and
listens for scan and setup events.

## Current support

Sly 1 has NTSC-U and PAL retail definitions. The launcher reads the registry in
`games/sly1/game.json` and checks its IDs, roles, boot paths, and SHA-1 values
against `../sly1-decomp/matching/config/versions.json` during the Rust build when that
checkout is present. Reference versions are omitted from installable versions.
If another game's registry and project definitions are added, the launcher
build discovers them the same way. It does not embed prototype entries.

Sly 2 has the same definitions in `games/sly2/game.json`; its decompilation has
no versions file to check them against. Both retail versions can be set up, but
the native ports of both games run NTSC-U only, so the PAL versions are marked as
not playable yet. Which versions can be played is decided in one place, `runs_version` in `launcher/src/port.rs`.

Sly 3 has a page and a reserved data directory, but no maintained retail
definitions or native port yet. It is marked as not playable yet.

## Interface

The layout and look follow OpenRAC's launcher (credited in
`THIRD_PARTY_NOTICES.md`): the games on the left, the open game beside them with
one main button that always does the next step, a menu of three dots beside it,
and tiles with its saves, backups, logs and storage. The display mode and the resolution are picked under the game's name. The Mods tab has the same
list of games. `src/lib/launcher.svelte.ts` holds the state and
the commands; the components in `src/components/` only show it. The pictures in
`public/` are drawn for this project, but for the official art in `public/img/`. Add no other game art or scans of discs.

**Fixes and changes** (Sly 2) switches what the port does differently from the console: skipping any movie, skipping
binocucom scenes and inverting the camera. The switches are lines of `settings.txt` in the game's data folder
(`src/changes.rs`), which the port reads at start.

**Backups** are copies of the save folder, in `backups/` beside it (`src/backups.rs`). Restoring one backs up the
saves it replaces.

**Settings** has General (theme, title bar, game colours, Steam), Updates (looking at start, mods
updated before play, the channel) and Folders. Under a game's tiles it can be added to Steam or given a shortcut on the
desktop; both start the launcher with `--play sly2`, which plays the game without the launcher's window.

## Controller

Everything can be done with a controller, as on a Steam Deck, or with the arrow keys.

| Button | What it does |
|---|---|
| D-pad, left stick | moves to the nearest control; left and right change a list's choice |
| A (✕), Start | presses it; on a list, takes the next choice |
| B (○) | closes the menu, dialog or message, then goes back to the games |
| LB, RB (L1, R1) | the page before or after |

A bar at the bottom names the buttons while a controller is used; moving the mouse hides it. The buttons do nothing
here while a game runs. On a Steam Deck and in Steam's Game Mode, files and folders are picked in the launcher's own
window (`src/components/FilePicker.svelte`) instead of the system's, which needs a mouse; elsewhere that happens while
a controller is in use.

`src/lib/controller.svelte.ts` moves the focus and knows no page. For new parts of the interface:

- `data-region` marks the bar, the list and the page (`bar`, `list`, `page`).
- `data-controller-skip` keeps the focus out.
- `data-controller-scroll` is text that up and down scroll when there is nothing further to go to.

## Development

Install Rust, Node.js, npm, and the Tauri Linux development packages. Tauri's
Linux prerequisites include GTK 3 and WebKitGTK development libraries. From
`launcher/`, install the frontend dependencies and start the app:

```sh
npm install
npm run tauri -- dev
```

Before a commit, run what the GitHub checks run (`npm run format` and
`cargo fmt` fix the format, `npm run lint -- --fix` most of the rest):

```sh
npm run check && npm test && npm run lint && npm run format:check
cargo fmt --check && cargo clippy --all-targets -- --deny warnings && cargo test
```

The repository's Python is linted with [Ruff](https://docs.astral.sh/ruff/)
(`ruff check`, settings in `ruff.toml`).

Build the frontend and Rust bundle with:

```sh
npm run build
npm run tauri -- build --bundles appimage
```

`packaging/build-appimage.sh` runs the AppImage build and prints the generated
artifact path. The AppImage and all other build products are under the ignored
`launcher/target/` directory. The first release target is x86-64 Linux
AppImage; Windows and macOS packaging remain future work.

`packaging/build-appimage.sh PROGRAM ...` puts the games' programs for Linux, named
`sly1` and `sly2`, into the AppImage, as OpenRAC's launcher carries its games: the player chooses a disc and
plays, without a compiler. The programs are built from the decompilations' source
alone and hold nothing read from a disc.

## Updates

The AppImage looks for a newer launcher when it starts, on the Stable or the Development channel, and replaces itself
(`src/update.rs`, `src/components/UpdateWindow.svelte`). A launcher built from a checkout does not. How releases are
made, and how to try a branch on a Steam Deck: [RELEASING.md](RELEASING.md).

A program that comes with the launcher is played before one compiled here earlier, so that an update also updates the
game. One you pick by hand comes before both.

## From a disc to a game

**Choose disc image…** in the three-dots menu (or the main button, before there is
a disc) takes an image from anywhere, recognizes it, sets it up and compiles the
game. The main button says **Build and play** when a disc is known but nothing is
built yet. A game that came with the launcher (above) is not compiled: it says **Play**.

The build is one command of the port, `port/tools/prepare_sly1.py` or
`prepare_sly2.py`. It gets the decompilation from its repository at the revision
named by `project.port_revision` in the game's `game.json`, compiles it and leaves
the program in `sly1/port/sly1` or `sly2/port/sly2` in the data folder. The first
build of Sly 2 takes some minutes, that of Sly 1 less than one; later
ones reuse the cache beside it. It needs Python 3, git, Clang (20 or later,
or Apple's), pkg-config and SDL 3. The launcher finds the tool in the OpenThievius folder it was built in, or
in the one `OPENTHIEVIUS_ROOT` names. Without either, choose a program that is
already built from the same menu.

## Logs

What a game prints goes to a file for each run in the game's `logs/` in the data folder,
named after its start in UTC; a run that ended badly has `_crash` in its name and
says where the game stopped. **Open the logs** in the three-dots menu shows them.
The last 20 are kept. The player's home folder is written as `~`, so that a log can
be attached to a report.

## Mods

Mods are for Sly 2 only. A mod is a texture pack ([format](../port/SLY2_TEXTURE_PACKS.md)) or a built native mod
([format](../port/MODS.md)). Adding one copies it into a folder of its own under `sly2/mods/` in the data folder,
named by the mod's id for a native mod; a native mod added again is written over and keeps what it stored.

**Get mods** lists the mods the project publishes. At its start, and with **Look again**, the launcher reads the
releases of [OpenThievius-mods](https://github.com/OpenThievius/OpenThievius-mods), without an account, and takes the newest
version of each mod that has an archive for this computer. **Install** downloads it, compares it with the release's
`SHA256SUMS` and adds it as above. When a version is newer than the one you have, the Mods tab has a dot and the mod an
**Update** button; nothing is updated by itself. A mod made for a later interface than the launcher's is listed but cannot
be installed. The checksums find a damaged download; that the files are the project's rests on GitHub.

A Sly 2 program compiled before native mods existed stops at their arguments. The launcher then asks you to rebuild it or
to turn mods off.

When the game starts, the pictures of every texture pack that is on are linked into `sly2/active-mods/`, which the game
gets as `SLY2_TEXTURE_PACK`. If two packs replace the same texture, the first by name is used. With a native mod
installed, the launcher writes `sly2/mods/plugins.json` and passes it as `--mods`, or passes `--no-mods` while mods are
off. The Mods page shows why the game left a mod out, from the `status.json` the game writes there. A mod's settings
are its defaults: the launcher does not change them yet.

## Data and setup

The default data root is the platform's standard application data directory
under `openthievius` (on Linux, `~/.local/share/openthievius`). It contains
`config.json`, launcher files, and a `sly1/`, `sly2/`, and `sly3/` directory;
each game directory has a separate `saves/` folder. The first configuration
uses JSON and can be edited by hand. Setup state is tracked in `installed`.

The launcher scans `.iso`, `.img`, and `.bin` files recursively. An extension
only determines which files to inspect. Recognition reads `SYSTEM.CNF`, opens
its boot path, and compares the boot executable's SHA-1 with a supported retail
definition. A matched retail executable is written to the user's data root as
`<game>/<version>/boot.elf`; no disc data is written to this repository. The
prototype is not embedded as an installable version.

Setup progress and individual scan results use Tauri events. The saved disc
folder is scanned after startup and when the user selects **Scan discs**. A data
directory move stages a complete copy, hashes the copied files to verify it,
switches the saved root pointer, and only then removes the old directory. A
failed copy leaves the old data in place.

## Native port launch contract

Each port is started with its own command line (`launcher/src/port.rs`):

- Sly 1 and Sly 2: `--disc IMAGE --card SAVES --show`,
  and `--windowed` unless borderless fullscreen is chosen. Its settings stay in
  the standard data directory when the data root is moved; its saves move.

The launcher also sets these environment variables. The ports do not read
them:

| Variable | Value |
|---|---|
| `OPENTHIEVIUS_GAME_ID` | `sly1`, `sly2`, or `sly3` |
| `OPENTHIEVIUS_GAME_DATA_DIR` | That game's data directory |
| `OPENTHIEVIUS_SAVE_DIR` | That game's `saves/` directory |
| `OPENTHIEVIUS_DISPLAY_MODE` | `windowed` or `borderless` |
| `OPENTHIEVIUS_WINDOW_WIDTH` | `1280` |
| `OPENTHIEVIUS_WINDOW_HEIGHT` | `720` |

The display mode and default window dimensions are launcher preferences for the
native port to consume. A chosen resolution is passed as `--scale N`;
with Auto the game picks the least that covers its window. The launcher does not emulate the game or provide a
native port executable itself. Play requires a version that the port runs, a
verified setup and a built or chosen port executable.

## Source and packaging constraints

Launcher code is AGPL-3.0-or-later, except the files adapted from OpenRAC, which
keep its GPL-3.0-or-later notice. The Rust disc reader and configuration
logic are project code; they use no game or third-party source. Disc images,
extracted executables, and build outputs stay outside version control. Do not
weaken `tools/proprietary.py` to package local game data.
