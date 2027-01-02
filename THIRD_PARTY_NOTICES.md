# Third-party notices

OpenThievius includes credited work from OpenRAC and the maintainer-approved
SlyC00per/sly1-nx project, as scoped in
[docs/policy/SOURCING.md](docs/policy/SOURCING.md). The free tools it runs are
installed by each contributor and are not distributed with it, and the
compiler is proprietary and never part of it ([toolchains/README.md](toolchains/README.md)).

## From OpenRAC

OpenRAC code is included only where its own notices permit it, with its
original SPDX license retained. The hostgen component, shared Python
helpers, common utilities and generic runtime below are GPL-3.0-or-later;
section 13 permits combining them with
this AGPL-3.0-or-later project. These files were imported from OpenRAC
checkout commit `ae2fed40a9f4caa2e252db09b8507dc262689905`.
Later imports list their specific OpenRAC revision in the corresponding row.

| Here | Adapted from OpenRAC's | What changed |
|---|---|---|
| `docs/policy/SOURCING.md` | `docs/policy/SOURCING.md` | stricter: nothing from other projects or the prototype; the OpenRAC exception; the proprietary scan |
| `docs/LAYOUT.md`, `games/README.md` | `docs/LAYOUT.md`, `games/README.md` | this repository's layout, with the decompilation as a sister checkout |
| `CONTRIBUTING.md`, `AGENTS.md` | `CONTRIBUTING.md`, rac3-decomp's `AGENTS.md` | the commit, pull request and assistant conventions kept; the rules rewritten |
| `LICENSE.md` | `LICENSE.md` | one license, the AGPL-3.0-or-later |
| `tools/openthievius.py` | `tools/openrac.py` (`discs`, `setup`, `tables`) | written anew for game.json's shape here, with `check` |
| `port/tools/hostgen/`, `tools/openrac_common/` | `port/tools/hostgen/`, `tools/openrac_common/` | imported for Sly host generation; upstream GPL notices retained |
| `launcher/src/components/Differences.svelte`, and the layout of `GamePage.svelte` and `GameList.svelte` | `launcher/src/components/DifferencesBlock.svelte`, `GameTiles.svelte`, `SideList.svelte` and `launcher/src/pages/GamePlayer.svelte` at `294bb624a647d0d5395a0b1554922fa75c3a502d` | the fix rows, and the arrangement and measures of the game page and list; GPL notice on the adapted component |
| `port/common/`, `port/runtime/` | `port/common/`, `port/runtime/` | imported as the generic native runtime foundation; RAC-specific expanded memory constants removed from the guest header |
| `port/platform/audio.cpp`, `port/platform/audio.h`, `port/platform/audio_ring.h` | same paths at `6786a882d6b385458e05dc732af3c1bcd51e7437` | imported as game-agnostic SDL3 PCM output and callback buffering; upstream GPL notices retained |
| `port/platform/pad.cpp`, `port/platform/pad.h` | same paths at `6786a882d6b385458e05dc732af3c1bcd51e7437` | adapted from the generic DualShock 2 state and read-buffer serialization; RAC-specific stick shaping omitted; upstream GPL notices retained |
| `port/sly2/host/player_input.cpp`, `port/sly2/host/player_input.h` | `port/platform/input.*`, `port/platform/bindings.*` at `eefdcd1243a1c9a9fe8ca1e58bf4a5c03dd0a204` | written anew for Sly 2's one pad, after OpenRAC's default keys, trigger threshold, kept taps, choice of gamepad and motor renewal; no rebinding, second player or touch screen |
| `port/platform/clock.cpp`, `port/platform/clock.h` | same paths at `eefdcd1243a1c9a9fe8ca1e58bf4a5c03dd0a204` | imported OpenRAC's generic monotonic clock and exact-rate frame pacer; upstream GPL notices retained |
| `port/platform/window.cpp`, `port/platform/window.h`, `port/platform/gpu_driver.cpp`, `port/platform/gpu_driver.h`, `port/platform/display_hdr.h` | same paths at `eefdcd1243a1c9a9fe8ca1e58bf4a5c03dd0a204` | imported OpenRAC's SDL/OpenGL window lifecycle and desktop driver interface; Sly launcher adapts its own lifecycle and event handling; upstream GPL notices retained |
| `port/renderer/direct.*`, `framebuffer.*`, `gl.*`, `gl_warmup.*`, `program_cache.*`, `render_opt.*`, `shader.*`, `texture.*`, `texture_pack.*`, `texture_pool.*`, `port/renderer/shaders/{direct.vert,direct.frag,upscaled_texture_colours.glsl}` | same renderer paths at `6786a882d6b385458e05dc732af3c1bcd51e7437` | reused OpenRAC's generic GS direct renderer, OpenGL/shader support and texture conversion for Sly VIF DIRECT/GIF packets; Sly-specific DMA and window adapters are separate; upstream GPL notices retained |
| `port/renderer/texture_pack.*` (reader thread, cache) | `port/polaris/assets/textures/texture_pack.*` at `ea9882b21a2dcc44b88c5821756e3f1f95532f1a` | written anew, much smaller, after OpenRAC's read-ahead smallest first, urgent queue, least-recently-used budget and per-frame upload limit; no animations, KTX2, SVG, level or PCSX2 packs |
| `port/runtime/kernel.cpp` | `tools/interpreter/src/sys/machine.cpp` | boot subset of the documented EE syscall model (thread setup, heap setup, and single-thread exit) |
| `port/runtime/vu1_native.cpp` | `tools/interpreter/src/ps2/vu.cpp` at `6786a882d6b385458e05dc732af3c1bcd51e7437` | adapts VU instruction semantics including lower-special opcode indexing, ILW/ISW and LQI/SQI/LQD/SQD operands and lane behavior, OPMULA, ERSQRT, WAITP and the documented XGKICK delay; native GIF validation remains strict |
| `launcher/src/app.css`, `launcher/src/components/GameDisc.svelte` | `launcher/src/app.css`, `launcher/docs/STYLE.md`, `launcher/src/components/Disc.svelte` at `79f28d33cb275df8342a91a02ae62d5740355675` | the colour tokens, type, corners, control fills and the shape of the disc adapted; upstream GPL notices retained |
| `launcher/eslint.config.js` | same path at `79f28d33cb275df8342a91a02ae62d5740355675` | the same rules, with this launcher's folders; upstream GPL notice retained |
| `launcher/src/components/Menu.svelte`, `launcher/src/components/BuildProgress.svelte` | `launcher/src/components/Menu.svelte`, `launcher/src/components/JobProgress.svelte` at `79f28d33cb275df8342a91a02ae62d5740355675` | the three-dots menu and the progress strip under the main button, reduced to what this launcher does; upstream GPL notices retained |
| `launcher/src/lib/controller.svelte.ts`, `launcher/src/lib/direction.ts`, `launcher/src/lib/buttons.ts` | `launcher/src/lib/pad.ts` at `b109a0c259d404d7e65803496fdfd312f73a6194` | the choice of the nearest control, the button mapping and the kept focus, reduced to what this launcher does; a held direction speeds up, and the buttons rest while a game runs; upstream GPL notices retained |
| the other components in `launcher/src/components/`, `launcher/src/App.svelte` | the launcher's `Header`, `SideList`, `GameTiles`, `GamePlayer`, `Mods` and `Settings` at `79f28d33cb275df8342a91a02ae62d5740355675` | written anew after the layout of OpenRAC's launcher; none of its pictures, disc prints or logo are used, the pictures here are drawn for this project |
| `launcher/src/update.rs`, `tools/launcher_release.py`, `docs/launcher/RELEASING.md` | `launcher/core/src/update.rs`, `tools/updater_manifest.py`, `launcher/docs/RELEASING.md` at `20909c4ee30ae06d6281b0403db13bfc157df25b` | written anew, much smaller, after OpenRAC's channels, build numbers and three days of "Later"; AppImage only |
| `launcher/src/steam.rs` | `launcher/core/src/steam.rs` at `294bb624a647d0d5395a0b1554922fa75c3a502d` | imported with its tests under OpenThievius' names; without its record of pictures made anew; GPL-3.0-or-later |
| `launcher/src/shortcut.rs`, `launcher/src/components/SteamSetting.svelte`, `launcher/src/lib/look.ts` | `launcher/core/src/shortcut.rs`, `launcher/src/components/AddToSteam.svelte`, `launcher/src/lib/palettes.json` at `294bb624a647d0d5395a0b1554922fa75c3a502d` | written anew, much smaller; the themes' colours are OpenRAC's; GPL-3.0-or-later |
| `launcher/src/downloads.rs` | `launcher/core/src/remote.rs`, `sdk/docs/install-from-link.md` | written anew, much smaller, after OpenRAC's releases of one mod each, their names and `SHA256SUMS`; one repository, no index, links or pinned versions |
| `baserom/README.md`, `toolchains/README.md`, `.gitignore` | the same files | this project's discs, compiler and paths |
| `.github/workflows/checks.yml` | rac3-decomp's `checks.yml` | this repository's checks |

## Fonts

The launcher bundles the Inter typeface (copyright 2020 The Inter Project
Authors) from the npm package `@fontsource-variable/inter`, under the SIL Open
Font License 1.1. The license ships with it as
[`launcher/public/inter-license.txt`](launcher/public/inter-license.txt).

## Game art

The pictures in [`launcher/public/img/`](launcher/public/img/) are official
artwork and disc prints of *Sly Cooper and the Thievius Raccoonus* and *Sly 2:
Band of Thieves*, taken from the LaunchBox Games Database. They belong to Sony
Interactive Entertainment. They are not covered by this project's license, which
gives no right to reuse them.

## From sly1-nx

The project is licensed AGPL-3.0-or-later. Its maintainer has approved use in
OpenThievius. The review snapshot is sly1-nx
`2a7524a47c6fdbf1584469c7d33aaa7731bed17c`, which pins sly1-decomp
`91de6fc6364ea13b3cbe5d530e8857272d23aada`. The detailed reference and
adaptation plan are in
[`docs/port/SLY1_NX_REFERENCE.md`](docs/port/SLY1_NX_REFERENCE.md). Add each
adapted code module here with its source path, revision and changes when code
is imported; retain its original SPDX notice.

| File here | From | Changes |
| --- | --- | --- |
| `port/sly1/host/sound_driver.cpp`, `port/sly1/host/sound_driver.h` | `port/audio/audio.cpp`, `port/include/port/audio.h` at `3e882f249ab5e4684f98a7e5284eb64674210f03` | the output to the Switch is left out; the sound goes to SDL, and the disc is read through the host's services |
| `port/sly1/host/mpeg2_pictures.cpp`, `port/sly1/host/mpeg2_pictures.h` | `port/video/mpeg2.cpp`, `port/include/port/mpeg2.h` at `3e882f249ab5e4684f98a7e5284eb64674210f03` | names only |
| `port/sly1/host/movie_decoder.cpp` | `port/video/movie.cpp` at `3e882f249ab5e4684f98a7e5284eb64674210f03` | the video comes from the game's own DMA; names of the current sly1-decomp |
| `port/sly1/host/memory_card_files.cpp`, `port/sly1/host/memory_card_files.h` | `port/platform/memory_card.cpp`, `port/include/port/memory_card.h` at `3e882f249ab5e4684f98a7e5284eb64674210f03` | the folder is given by the program; names of the current sly1-decomp |
| `port/sly1/host/save_backup.cpp`, `port/sly1/host/save_backup.h` | `port/platform/save_backup.cpp`, `port/include/port/save_backup.h` at `3e882f249ab5e4684f98a7e5284eb64674210f03` | names only |
| `port/sly1/host/include/vu0_math.h` | `port/include/port/vu0_impl.h` at `3e882f249ab5e4684f98a7e5284eb64674210f03` | bodies kept, called from the header that `stage_sly1.py` makes of sly1-decomp's `vu0.h` |
| `port/sly1/host/vu0_microprograms.cpp`, `port/sly1/host/include/vu0_microprograms.h` | `port/platform/vu0_micro.cpp`, `port/include/port/vu0_micro.h` at `3e882f249ab5e4684f98a7e5284eb64674210f03` | names of the current sly1-decomp |
| `port/sly1/host/library_services.cpp` | `port/platform/lib_*.cpp`, `iop.cpp`, `varargs.cpp` at `3e882f249ab5e4684f98a7e5284eb64674210f03` | rewritten over the devices of the Sly 2 host |
| `port/sly2/host/sound_mixer.cpp` | `port/audio/audio.cpp` at `3e882f249ab5e4684f98a7e5284eb64674210f03` | the volume envelope, the ADPCM decoder, a tone's rate, the pan, the levels of the mix and the steps of a bank's sound; rewritten for Sly 2's bank layout, streams and commands |

## From snd989

[`Joseph-DiGiovanni/snd989`](https://github.com/Joseph-DiGiovanni/snd989) is a
clean-room replacement of the games' sound driver, used with its author's
explicit permission. Reviewed: tag `v3.1.3a` (`196bec3`), the driver of
*Sly 2*. No file of it is copied.

| File here | From | Changes |
| --- | --- | --- |
| `port/sly2/host/sound_blocks.cpp`, `port/sly2/host/sound_blocks.h` | `docs/spec/` (30-sounds, 40-banks, 60-blocks, 20-voices) | written anew for the host mixer: the steps of bank sounds, tones, volumes, pans, pitches, oscillators, limits and the random numbers |

It is under the MIT License:

> Copyright (c) 2026 Joseph DiGiovanni
>
> Permission is hereby granted, free of charge, to any person obtaining a copy
> of this software and associated documentation files (the "Software"), to deal
> in the Software without restriction, including without limitation the rights
> to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
> copies of the Software, and to permit persons to whom the Software is
> furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all
> copies or substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
> IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
> FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
> AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
> LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
> OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
> SOFTWARE.
