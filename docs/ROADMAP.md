# Roadmap

## Done

- [x] The organisation's two repositories, on `master`, under the AGPL-3.0-or-later.
- [x] `games/sly1/game.json`: the NTSC-U, PAL and prototype discs, with every checksum.
- [x] `tools/openthievius.py`: recognises your discs, sets up sly1-decomp, generates the README tables and checks the two repositories agree.
- [x] Both retail executables split by splat and rebuilt byte for byte.
- [x] **Matching:** every function of both versions, from exact C or original assembly: US 4,807/4,807; PAL 4,831/4,831. US data is 99.97% C; PAL data is partly still built from disassembly. See [sly1-decomp's roadmap](https://github.com/OpenThievius/sly1-decomp/blob/master/docs/ROADMAP.md).
- [x] **Asset research** ([sly1-decomp's DISC.md](https://github.com/OpenThievius/sly1-decomp/blob/master/docs/DISC.md)): disc layout and loading, level textures, objects, geometry, collision, animations and events, PAL language copies, and sound bank formats.
- [x] **Sly 2 matching:** all 6,463 functions of the NTSC-U version in C, beside 373 that stay assembly.
- [x] **Native port foundation:** CMake host build, SDL window and OpenGL renderer, decomp host generation, disc loading, input and save-card prompts. See [port status](../port/README.md).

## In progress

- **Sly 1 port:** the NTSC-U version runs on macOS and Linux from the launcher, with sound, movies and saves. Every level loads and draws; the game
  has not been played through. See [where it stands](port/SLY1_PROGRESS.md).
- **Sly 2 port:** the NTSC-U version runs on macOS and on Linux, the Steam Deck included, from the launcher, with sound, movies and saves.
  Every level loads; the game has not been played through. See [where it stands](port/SLY2_PROGRESS.md) and [what has been seen to work](port/SLY2_COVERAGE.md).

## Next

1. Play the jobs of Sly 2 to their end, episode by episode, and close what stops or looks wrong.
2. Compare its sound with the original's in a hub and a job.
3. Measure it on a Steam Deck: 60 frames a second is the aim.
4. Play Sly 1 from its start to its end, and close what stops or looks wrong; then its reverb, and a comparison with the original's picture.
