# Sly 2 on Linux x86-64

The Steam Deck's build. Two images hold the tools; neither holds game data, and what they build from your disc stays on your computer.

```sh
docker build --platform linux/amd64 -t openthievius-linux port/packaging/linux
docker run --rm --platform linux/amd64 -v "$PWD:/project:ro" -v "$PWD/build/linux:/out" -v /path/to/discs:/discs:ro -w /project \
    openthievius-linux python3 port/tools/prepare_sly2.py --disc "/discs/DISC.iso" --out /out
```

The program is `build/linux/sly2`. It holds code translated from your disc: do not share it. It needs a C library of 2.38 or later and
OpenGL; SDL is linked in. On a Linux computer with Clang 20 and SDL 3 the same command runs without an image.

`launcher/packaging/linux` is the image for the launcher: `launcher/packaging/build-appimage.sh` runs in it. Without an argument its AppImage holds no game code.

## On a Mac with Apple silicon

Docker runs these images through Rosetta. Three things go wrong there and nowhere else:

- Python can lock up when several threads start programs: set `subprocess._USE_VFORK = False` before `prepare_sly2` runs.
- The tools Tauri downloads to pack an AppImage do not start: set the bytes 8 to 10 of each `~/.cache/tauri/*.AppImage` to zero and build again.
- Without a graphics card Mesa draws on the processor (some 13 pictures a second at `--scale 1`): it shows that the game runs, not how fast.

## What differs from macOS

Each of these stopped the game or changed what it did on Linux, and showed nothing on a Mac:

- **A short result** (`short`, `char`, `bool`) fills the register on the console and on macOS, not on Linux. `console_float.with_whole_results`.
- **A pointer passed as an `int`** is cut on x86-64; an arm64 processor passes the whole register on. `POINTERS_KEPT_WHOLE` in `stage_sly2.py`.
- **A float too large for an integer** gives the largest one on the console and arm64, the smallest on x86. `with_console_conversions`.
- **A function without its `return`** goes on on macOS and traps on Linux: `-fno-strict-return`.
- **The order of the files in a folder** is another one on each computer: always `sorted(...)` before anything takes the first match.
- **The game's own `exit`, `printf` and others** took the place of the system's for the graphics driver: `own_names` keeps back the names the
  system has too, and shows the others to mods.
- **Aliases**: ELF has no alias of a symbol in another object; data goes through `--defsym` and the world's members through `stubs.c`.
- **An address that is not a multiple of 16**: x86-64 stops the program at an aligned load or store there, arm64 does not mind. The game's structs
  have another layout on a host, so it happens anywhere: a laser of the museum closed the game after half a minute on the title screen. On Linux the
  units are assembled with unaligned loads and stores only (`UNALIGNED_MEMORY` in `link_report.py`), and AVX does the arithmetic, so the program needs
  a processor of 2011 or later. **Rosetta does not mind either**: a container on a Mac cannot show such a crash. `SLY2_SANITIZE=alignment` names the
  places on a Mac, and `qemu-x86_64 -cpu max` stops where a PC does.
- **An object defined twice**, once weakly in `stubs.c` and once in a host module: ELF keeps the host's and leaves the names of its members in the
  weak one. The game queued its sounds on a list no one read, so it was silent. The build now refuses an object of `MEMBER_NAMES` that a host module defines.

## Finding where two systems part

Build on both with `SLY2_TRACE_CALLS=1`, run both with the same input script and `SLY2_CALLS_LOG=FILE`, then:

```sh
python3 port/tools/compare_calls.py mac.log mac.names linux.log linux.names   # the names: what nm prints of each program
```

It walks both lists of calls together and stops at the first place they do not come together again. Its list of detours matters as much: a call that
only one side makes, once, was the first sign of the short results. `diff -r` of the two staged trees must print nothing.
