# Sly 1: where the port stands

The native 64-bit port of *Sly Cooper and the Thievius Raccoonus*, NTSC-U (`SCUS_971.98`), built from sly1-decomp at the revision that
`games/sly1/game.json` names (`project.port_revision`). State of 2027-01-01.

It runs on macOS (Apple silicon) and Linux x86-64, and the launcher builds and plays it. **Nobody has played it from start to end yet**: what
follows was seen in runs that a script played, and the game's first minutes by script with the window open.

## What works

| Part | What was seen |
|---|---|
| Start | logos, movies, title screen, save prompt, the Paris opening: walking, jumping, the Binocucom, the pause menu |
| Levels | all 45 of the game's level table can be entered (`--level`), draw their world, sky, characters and display, and run under 45 seconds of random play: on foot, driving, in minigames and against bosses (1.4, 3.0, 3.4 and 4.8 for 110 seconds, as their play stayed at the save prompt before) |
| Sound | the music, the banks' sounds, speech and the movies' sound |
| Saves | in a folder that stands for the memory card, with copies of what the game writes over (`saves-backups` beside it) |
| Controller, keyboard | those of the Sly 2 port |
| Memory checks | a sweep of 15 seconds a level with Clang's address sanitizer, which for some levels ends at the save prompt, finds only what the original reads too (`HARMLESS` in `level_sweep_sly1.py`) |
| Linux | ten levels, from all five episodes, in the container, drawn by the processor |

## What is missing or unknown

- **A full playthrough**: whether each level can be finished, and the order of the story, was not tried.
- **Reverb**: the sound driver's commands 0x51, 0xE and 0xF set it up; they are answered and not played.
- **PAL** (`SCES_509.17`) is not built.
- **Mods and texture packs**: for Sly 2 only.
- **A real PC or Steam Deck**: Linux ran in a container on a Mac, which does not show the speed, nor every fault of an address that is not a
  multiple of 16 ([SLY2_LINUX.md](SLY2_LINUX.md)).
- **The picture against the original's**: the start of levels 1.0 and 1.1 was compared with the original in an emulator; the other levels were only
  looked at.

## Building and running

```sh
python3 port/tools/prepare_sly1.py --out "$PWD/build/sly1-port"     # the source at its pinned revision, the build, the program
build/sly1-port/sly1 --disc IMAGE --show --windowed
```

`prepare_sly1.py` is what the launcher runs. It needs what Sly 2 needs (Python 3, git, Clang 20 or Apple's, pkg-config, SDL 3); a whole build takes
well under a minute on a recent Mac, a later one compiles what changed. `OPENTHIEVIUS_SOURCE_SLY1` names another checkout to build. On Linux the
same command runs in the image of [SLY2_LINUX.md](SLY2_LINUX.md).

| Option of `sly1` | What it does |
|---|---|
| `--disc IMAGE` | the player's disc image, read while the game runs (or `SLY1_DISC`) |
| `--card DIRECTORY` | the saves |
| `--show`, `--windowed` | a visible window with sound, instead of an unseen run; not the whole screen |
| `--scale auto\|0-8` | the picture's size, in multiples of the console's |
| `--level EPISODE.LEVEL` | enters a level at once, such as `1.3` |
| `--input FILE`, `--seconds N`, `--screenshots DIRECTORY` | a scripted controller, an end, a picture of every second: for tests |

`SLY1_AUDIO_WAV=FILE` writes the sound to a file.

## How it is made

```
sly1-decomp (C++, CC0) --stage_sly1.py--> copy with port/sly1/edits --sly1_console_floats.py--> objects
port/sly1/host     Sly 1's own services: libraries, saves, sound driver, movies, VU0
port/sly2/host     the devices it shares with Sly 2: kernel, DMA, VIF1, VU1, GS, display, disc, pad
```

- `stage_sly1.py` copies the source and changes the copy: pointer-wide `sptr`, no retail layout assertions, and the edit files. The checkout is only
  read. An edit file says why, then gives `old` and `new` blocks; a block that matches no longer stops the build.
- `sly1_console_floats.py` rewrites the compiler's intermediate code: a division by zero gives the largest float, a conversion saturates, and no
  access needs an address that is a multiple of 16.
- The vector units' microprograms are sly1-decomp's own (`src/vu/`), assembled by its `tools/vu.py` into the program. The Sly 2 host's VU1 and
  `vu0_microprograms.cpp` interpret them. Nothing of them comes from the disc.

## Checking a change

```sh
python3 port/tools/level_sweep_sly1.py --program build/sly1-port/sly1 --disc IMAGE --out /a/folder --seconds 45 --together 10
```

enters every level, plays it at random and names those that stop or whose picture stands still; look at the pictures it leaves too, since a world
that is not drawn stops nothing, and a short run may end at the save prompt.
Build with `build_sly1.py --sanitize address` into another folder and sweep that program as well. CI builds the program and starts it without a disc.

## What went wrong on 64 bits

Worth checking first when something else does:

- **A flag in bit 31 of a pointer.** The visibility tree marks its leaves so. A host address has that bit by chance, so some levels lost their
  world in some runs only. Test the sign of the whole pointer.
- **Half a pointer written.** `StateEdge` shares one place between a flag of 32 bits and the pointer it becomes: the other half kept what the heap
  held. Clear the pointer first.
- **A link in spare bytes.** Lists keep `previous` in the reserved bytes or the padding of a structure, which are too small for a host pointer:
  `TextureProjector`, `ParticleSystem`. Give it a field.
- **A copy through another type.** A `ModelPartRequest` is queued as a `DeferredRequest`. x86-64 does not copy the padding at a structure's end, and
  the last pointer lost its upper half there, on Linux only.
- **A buffer on the stack** for a packet has to ask for its alignment.
- **A device that is asked for more than it does.** VIF0 was written for the start-up upload alone, and dropped the lights' volumes that the game sends
  it in every frame: no point or spot light reached anything, and the levels were dark and nearly without colour. `FeedVif` reports a code it does not
  know.
- **Order of two DMA channels.** The sky's images go through the GIF channel, the drawing that needs them through VIF1: the sender waits.
