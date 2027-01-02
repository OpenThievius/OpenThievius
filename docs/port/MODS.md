# Native mods

A mod changes the native port without being built into it. A **native mod** is a shared library the port loads at start, through a small
versioned C interface. The design follows OpenRAC's mod SDK (its `docs/port/MODS.md`); nothing of its code is used. Sly 2 only, for now.

A native mod is a program: it runs with the game's rights. Install mods only from people you trust.

## Make one

The SDK is `port/sdk`: the headers (`include/openthievius`), a CMake package and two examples. It needs CMake 3.20 and a C or C++
compiler. Mods build for macOS and Linux. The SDK is MIT ([LICENSE](../../port/sdk/LICENSE)): a mod may be under any license.

```sh
cmake -S port/sdk/examples/swap-buttons -B /tmp/swap-buttons
cmake --build /tmp/swap-buttons          # the mod's folder: /tmp/swap-buttons/package/swap-buttons
```

| Example | What it shows |
| --- | --- |
| `infinite-gadget-power` | a hook that replaces a function of the game |
| `swap-buttons` | a callback on the controller, and a setting |

A mod exports `openthievius_mod_query` and `openthievius_mod_load` and uses only the table of functions load gets
(`openthievius/mod.h`): a log, its folder, its settings, `on_pad`, `hook`, and `symbol` (experimental); since 1.1:

| Entry | What it does |
| --- | --- |
| `add_option` | an On/Off row on the game's Options page; the mod keeps the choice |
| `set_camera_reversed` | turns the camera's left and right the other way round |
| `on_cutscene` | asked once a tick while a movie or binocucom scene runs: may skip it, and sets the port's "hold start to skip" sign |

The camera inversion and the two skips are built into the port (switches in the launcher, **Fixes and changes**); installed mods
named `invert-camera`, `skip-movies` or `skip-scenes` are left out. Mods the project keeps are in [OpenThievius-mods](https://github.com/OpenThievius/OpenThievius-mods).

## Install one

```
plugins/
  plugins.json
  status.json                 written by the port
  swap-buttons/
    openthievius-mod.json
    lib/<platform>/swap_buttons.<dylib|so>
```

```json
{ "format": 1, "mods": [ { "id": "swap-buttons", "enabled": true, "settings": { "swap": true } } ] }
```

The port reads `--mods FILE` (or `SLY2_MODS`); started with a window and without it, `plugins/plugins.json` in the player's data
folder. `--no-mods` loads nothing. The order of the list is the load order. The launcher writes this list for the mods on its Mods page,
which also downloads those of OpenThievius-mods ([the launcher](../launcher/README.md#mods)).

## The manifest: `openthievius-mod.json`

| Field | Rule |
| --- | --- |
| `format` | 1 |
| `id` | lower case letters, digits and hyphens; the folder's name, and what the library reports |
| `name`, `version` | required |
| `api` | `MAJOR.MINOR` of the interface the mod was built for |
| `games` | `{ "sly2": ["us"] }` |
| `plugin` | platform (`macos-arm64`, `macos-x86_64`, `linux-x86_64`, `linux-aarch64`) to a path inside the mod |
| `settings` | `{key, name, type, default}`; `type` is `bool`, `int`, `float` (with `min`, `max`), `choice` (with `choices`: `{value, name}`) or `string` |
| `requires` | `[{ "id" }]`: mods that must be loaded before it |
| `conflicts` | `[{ "id" }]`: mods it cannot run with |
| `hooks`, `description` | for the reader; the port does not check them |

A mod that fails a check is left out: the game starts without it, and the log and `status.json` say why.

## Hook points

A hook point is a function of the game a mod may replace. The mod's replacement gets the function it replaced, to call or not. With
several mods on one, the one loaded last runs first.

| Name | Signature | Function |
| --- | --- | --- |
| `sly2.jt.update` | `void(ptr,f32)` | `UpdateJt` |
| `sly2.jt.spend_gadget_power` | `void(ptr,i32)` | `SpendJtGadgetPower` |
| `sly2.game.set_coins` | `void(ptr,i32)` | `SetGameCoins` |
| `sly2.game.gadget_acquired` | `i32(i32)` | `FGadgetAcquired` |
| `sly2.clock.set_rate` | `void(ptr,i32,f32)` | `SetClockRate` |

To add one: a row in `port/sly2/hooks.tsv` (the unit that defines the function, in the staged sources) and its two lines in
`openthievius/sly2.h`. The build renames the game's definition and writes the function again to call the mod's
(`port/tools/sly2_hooks.py`). No machine code is patched. With no mod on a hook, the game's code runs.

A change or removal in the interface raises its major version; an addition goes at the end of the table and raises the minor.

## Not done yet

- in the launcher: ordering native mods and changing their settings;
- replacements other than textures ([SLY2_TEXTURE_PACKS.md](SLY2_TEXTURE_PACKS.md)) as data mods;
- Windows, Sly 1, script mods, a packaging tool, a version of the SDK to pin;
- the mods of OpenThievius-mods have run in the game on macOS; no mod that takes a hook point has.
