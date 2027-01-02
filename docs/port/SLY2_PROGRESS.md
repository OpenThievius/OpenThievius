<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
# Sly 2 port: where it stands

The unattended loop (`port/tools/sly2_agent.py`) reads this file at the start of every step and rewrites it at the end. Keep it
short: what is true now, not a diary. History is in `git log`. What has been seen to work, level by level: `SLY2_COVERAGE.md`.

## Now (2027-01-02, sly2-decomp pin 32d8f4a9: the final code, without the game's artwork)

Every gap is the port's to close. Host edits of a unit are files in `port/sly2/edits/` (format: `port/tools/sly2_edit_blocks.py`); they
are the only place for them, and the reason for an edit is written above its blocks.

`sly2_loop.py check --seconds 90` at this commit: milestone 9 of 9 in three runs, 5496 functions, picture 98.7 %, sound 73 to 81 % (the loudest
sample; 82 to 86 % before the sound processor's interpolation, which softens the highs), 0 units fail, no edit skipped. Always pass `--seconds 90` and keep `SLY2_INPUT` (start_without_card.txt): the saved best was made so, and the default 30 s says WORSE.

**The built-in fonts and the loading logo come from the player's disc** (`port/tools/disc_data.py`). sly2-decomp holds no artwork since #186 and
defines these tables empty for a host; staging only declares them (`without_empty_tables`), and the program fills them. The fonts' colours
are in no table of the executable: the program reads them out of the instructions of `InitStaticBitmapA` and `InitStaticBitmapB`. A build of the
whole game stops when a table sly2-decomp generates is not filled. Without a disc they are all empty.

**The prologue plays to its end and the first Paris job starts, both with scripts that move the player between places.** By input alone: opening,
title (about 40 s), START, briefing, then control: run, jump, climb, camera, cane, gadget grid, pause menu; a hit returns the player to the safe
point. The owner has played from the first hall to the den in Paris by hand; no script does. Keyboard and gamepads work with `--show`; the owner played on a Mac
with an Xbox controller (reported 2026-12-31). Other controllers, and any on Linux or a Steam Deck, were not tried.

The owner also reached first-level free roam from the prologue's end on the
local Linux build. The cutscene transition passed after the focused sequence
start fix. Further play was still in progress at this checkpoint.

**Input scripts** in `port/sly2/input`: `start_without_card.txt`, `start_new_game.txt`, `random_play.txt`, `task_1680.txt` (about 125 s),
`prologue_end.txt` (1689 to the episode selector, 60 s), `first_paris_level.txt` (row 2 to task 1762, 75 s), `paris_job_1760.txt` (the first Paris
job to its end, 125 s), `paris_job_1771_cellar.txt` (1773 to 1780, 118 s), `paris_job_1771_theatre.txt` (1780 to 1788, 110 s). Also
`crawl_space.txt` (row 36 and out through its crawl space) and `binocucom.txt` (45 s). Scripts count reads of the controller, one a frame, 60 a second. Before
2026-12-30 a frame counted two: halve the numbers of older scripts (`scratch/tmp/rs/*.txt`, `sweep.json`). With several runs at once frames are slower, so give each run 40 s more than it needs alone.

**Script words that change the game** (`host/input_script.h`): `goto X Y`, `then`, `await TASK`, `place X Y Z`, `enter VOLUME`, `restart TASK`,
`level ROW`, and `advance`, which puts the player beside what the open tasks of the job wait for (a volume that opens the next task ends the one before
it). Words that only play: `chase OBJECT|guard [within R]`, `tap` (pulses the line's buttons). Many volumes act when the player walks out, so add
`stick 128 0`; add taps too, or Sly stays stuck at a wall. The capture tool does not know `advance`, `chase` and `tap`. The number after `then` is how long the line lasts, not a delay: to wait ten seconds, use `then 600 stick 128 128`. With `SLY2_TRACE_PLAY=1` the log
gives the player's place, tasks as they open and close, and the volumes round the player.

**Every level row loads** with `level ROW` and runs 40 to 58 s, but 18, which no task names and which stays black. **Every task that names a row (304)
starts** with `level HUB`, `restart TASK`: ten stops were found this way and fixed on 2026-12-30. What was not done is to play them.
Every level is entered at its spawn point and plays its entrance since 2026-12-30 (before, the ids of the spawn points were stored in the wrong place). `SLY2_COVERAGE.md` lists the jobs and tasks of all eight episodes.

**The prologue's tasks:** 1664, 1668, 1582, 1583, 1679, 1680, 1684, 1689, 1696, 1699, 1703, 1705, 1707, 1709, 1711, 1713 (job 1671). A sequence ends most of them
and waits, record by record, for volumes the player enters. Enter each only when the trace says the sequence waits (`kind 0x4`); too early, two of its
threads fight over one character and it never ends.
- 1583: (4576 -893 1300) starts 1674 and grabs a point; then (5253 72 1300). It ran past record 77; its end was not seen.
- 1680: `task_1680.txt`. 1684: (13000 4955 1783), then it plays alone for about 100 s and opens 1689. 1689 to 1711: `prologue_end.txt`.
- At 1711 the volume 118395 rides on the van. A player who stands in the road is pushed under the ground by the van and falls for ever.

**The first Paris level (row 2):** opening, tasks 1752 and 1754, briefing on the roof (cross turns its pages), then control on the roofs in task 1756.
The beacon at (-8142 2603) ends 1756 and opens job 1760, which `paris_job_1760.txt` plays to its end: pipe climbed by input (jump, then circle), the
player put at each antenna, circle beside it. It ends in "task 1772 open". `restart 1762` goes to the den, as 1762 names no row: use `restart 1761`; the
briefing holds the player until about read 2440. After it, job 1771 in row 3: `restart 1773`, its scene opens 1776 (Murray clears the cellar), control
returns at about read 1837. The two scripts named above play it to 1788. There the guard with a lamp (11539, two of them) must be beaten, each to put out a
wall of lasers: `place 1628 3050 120`, then `chase 11539 within 100 tap square`, beats the first; the second stands behind the yellow wall near
(6845 -900 -189) and three scripts died there (`scratch/tmp/rs/m1.txt` to `m3.txt`). Something else than walking opens 1789: object 120985. In one random play the player left the street near (-4765 -6883), fell from
z -175 to about -4000 and walked on there in the dark: the water fault below. Played again there since:
the water sends the player back to the street.

**Division as on the console** (`port/tools/console_float.py`): the console has no infinity and no "not a number", so x/0 gives its largest number and the
game's limits then work. The build compiles each unit to LLVM IR and guards its divisions; the cost was not measurable (58.8 frames a second, 59 before). The
same step makes a float too large for an integer the largest one, as on the console, and a short result a whole register: x86 does neither.
What else differs on Linux, and how to build there: [SLY2_LINUX.md](SLY2_LINUX.md).

**One value, two sets of offsets** was again the cause of three faults found in play: the camera cut behind the player after every scene (CPSOURCE), a
turret did not tilt (JOYSTICKVIEW), and the tank of task 2808 was thrown out of the level (the script functions "whole part" and "join flags" used
the console's offsets in a script value). `tests/test_sly2_record_views.py` holds them; add the next one there. Looked through and right: every function of the
script's table, CPATTACHSOURCE, FOCUSOWNER, GOALREACTRANGE, GLOBVIEWS. Not looked at: HOME (PostGuardLoad), JOBMGR, METER, BSPC, MENU, MOVIEFONT.

**An object that flies away:** `SLY2_TRACE_OBJECT=ID` with `SLY2_TRACE_PLAY=1` prints where it stands each time it moved. Then, in lldb, a watchpoint on the
velocity (`scratch/tmp/dbg/watch_velocity.py`) names who wrote it, and `script_values.py` there prints a script's sums, value by value.

**Things the first play-through reported, fixed in this order** (each was a second, private definition of an object the game already declares):
- *Carmelita did not shoot in the chase* (and no guard with an aim object did): `PsenseFindNotice` read the aim object as `NOTICE`, `GoalReact_SetState`,
  `SetGuardAim` and `UpdateGuardAimLook` as `XF`. All use `AIMSTATE` now. Seen: from 1699 on her shots fly at Sly and hit him.
  `SLY2_TRACE_PLAY=1` prints `guard N patrols, state S, node A to B`.
- *Pots and cases did not break* (`FAbsorbStgSwitchWkr`), then the coin's effect crashed (`RIPHUDSPOT`) and its number was missing: the game's `sprintf`
  went to the console through an old stand-in of ours, so every number in a text was. The trace prints `breakable N ... stage A of B`.
- *The den's labels were missing* (`FindHudLabelBlot`, `GetHudLabelPending`: C views with the retail head).
- *Sly's shadow was lighter than a dark floor*: `UploadSwClut` read the three strengths from the 12 bytes before the palette; now by name.
- The window: full screen with `--show`, `--windowed` for a window, Alt+Enter between the two, Start and Select held for two seconds to leave the game, the picture 4:3 with black at the sides unless widescreen is on.
- *Widescreen* is an experimental switch in the launcher, off by default (`settings.txt`): `RecalcCmFrustrum` widens `xScreenRange` by 4/3 (a host edit), so the
  projection and culling see more at the sides, and the same 512 columns are shown at the display's shape (4:3 to 64:27; a change of the window
  works the view out again). The 2D movies (`DrawBlotMovie`) keep their shape, one anchor for each movie (`host/widescreen.h`): the HUD's corners
  stay at the screen's edges, menus and dialogues stay together in the middle; the binocucom's frame stretches. Still stretched: text drawn
  outside a movie (the markers' names in the world), full-screen videos.
- *Saving without a memory card*: with `--show` the card is the folder `saves` beside `settings.txt` (`data_folder.h`), made without a question. A save is
  written beside the card and renamed into place, the one before is kept in `saves.previous`. Two faults had made every first save fail:
  `sceMcGetEntSpace` was the game's own and asked a server that is not there, and the slot items were read at retail offsets (`SLOTITEM`). Seen: slot 1
  saved from the pause menu, then "Press START button to Resume Game" in the next run, and the game goes on. The owner reports
  that the autosave works and loads again (Mac, 2026-12-31).
- *Inverting the camera* is built in: a row on the Options page (`options_menu.cpp`) and a switch in the launcher, kept in `settings.txt`.
- *Movies play, with sound* ([SLY2_MOVIES.md](SLY2_MOVIES.md) names all 46). Start held skips any of them (a switch in the launcher).
- *A scripted binocucom scene can be skipped* (`host/scene_skip.cpp`, a switch in the launcher): the sequence's waits for a voice, a button or a time end after one
  tick and it starts no voice, so everything else still runs. While the scene plays Start does not open the pause menu. Seen: the first briefing in Paris
  (`first_paris_level.txt` with Start held from read 2060) ends in about 3 s and play goes on with the job's marker. Other briefings are not tried; nor is the
  sign without a graphics card doing the drawing. While skipping, waits of other sequences that run at the same time end too. Not done: the same for the
  other scenes the engine plays.

The build now prints `unit left out, it does not compile` for a whole unit (C++98: no `static_assert`); before, only `stubs.c` showed it.

**Current stop:** none on the scripted path. Three random plays of 200 s in Paris ran without one. Known, not chased: `restart 1587` 5 s after
`restart 1819` stops in `PeopidFind`, because it cuts sequence 1823 while it runs; with 660 reads between the two it passes. The player cannot do that.
The log says "one object pairs with itself" (17464) in some levels: harmless so far, cause unknown.
**Open, seldom:** in level 37 (`level_sweep.py 37`) the player's place became "not a number" at read 1641, on the first step after standing still, in one of 13
runs of the same script (2026-12-31). Twelve repeats did not show it, so it hangs on the frame times. No stop follows; the log says `7 at nan nan nan`.

**Getting up again after a zap** (`SetJtZapState`, called at retail's address 0x801A0B40) was a trap until 2026-12-30, seen with Murray in task 2583.


**What is wrong or missing in the picture** (against `scratch/reference`):
1. The binocucom's portraits were empty and now show, in the prologue and in Paris (2026-12-30).
2. Not looked at again since the shadow volumes were fixed: shadows of characters as solid rectangles on some floors, large purple, black and grey
   polygons on the left of the rooftop scene. In doubt, not compared with retail: glass and statues with rainbow-coloured facets in the first corridor.
3. The cane has no hook in the opening (reference 07).
4. The picture has retail's 224 lines. It is drawn by the graphics card at the least multiple of the console's columns and lines
   that covers the window, chosen again when that changes (`--scale N` fixes it; 0 is the
   software GS) and shows 60 frames a second (`random_play.txt`: 59.6 on average), 113 to 123 with `--fps 240`.

**The original game, for comparison** (`port/tools/console_capture.py`, no window, no speakers, about five times real time):
`build` once (done: `scratch/emulator`), `run NAME --input SCRIPT --seconds N` writes pictures, `sound.wav`, `trace.log` and `end.p2s` to
`scratch/reference/NAME`; `compare NAME --log PORTLOG --out SHEET` lays both games side by side by reads since the same task opened (PORTLOG: the port's
output with `SLY2_TRACE_PLAY=1` and `--screenshots`). `--from STATE` starts from a save state, `--watch` logs words of memory. `level`, `restart` and `place`
work there, `enter` does not (use `place` with the point the port's trace gives), and `place` does not let go of a held ledge.
`scratch/tmp/savemem.py STATE OUT` unpacks the memory of a state: read an object there and in the port to see which field differs. Three
faults were found so in one day: the binocucom's reticle, its zoom, and the entrances. *When a script does not end, run it on the original first.*
`scratch/tmp/arrivals.py [ROW ...]` enters every level in the port and says where the player stands (under 3 minutes).

**Dialogue against the original (answered 2026-12-31):** both games play every line whole. The port was ahead because its game clock ran 8.5 % fast,
which is fixed (`sly2_host_frame_clock.h`: 4.035 s counted in 4.033 s), and because the original needs 0.17 to 0.29 s to start each line from the
disc, the port almost none. That delay is left as it is. Task 1680 ends at read 5555 here (4617 before) and at 5726 there.

**Sweeps** (`port/tools/level_sweep.py`): all rows (4 minutes), or `--jobs` (12 to 20 minutes): stops, textures read from where they are not
(`SLY2_TRACE_TEXTURES=1`, `host/texture_check.h`: it cannot see an old texture of the same place and shape) and `[warn] GPU GS`. Run `--jobs` after each change
to `advance` or the game: it found the stop of the hacking game. Once, with ten runs at once, a run did not leave within 60 s of its end; not seen again.

**Next action:** sound first, as the least compared: record a hub and a job in the port and on the original, run `sound_levels.py` on both, and note them in
`SLY2_COVERAGE.md`; then the oscillator shapes 3 and 5 (see Sound). Then play on from the tasks at which `level_sweep.py --jobs` halts, those with a hacking
game first (3423), then 1788, the tank duel 2810 (`scratch/tmp/rs/duel.txt`) and the turret 2305 (compare its tilt with the capture `turret`). One script
from the first hall to 1689 is still missing. `compare` takes `--task` and `--within READS`.

**Milestones to add** (milestones.json is not ours to edit), each with `SLY2_TRACE_PLAY=1`: `task_1680.txt` for 125 s prints `task 1680 done`;
`prologue_end.txt` for 60 s prints `level 1 of 44`; `first_paris_level.txt` for 75 s prints `task 1762 open`; `paris_job_1760.txt` for 125 s prints `task 1772 open`.

**Shadows** are volumes counted in the green channel of the frame. VU1 marks a triangle that crosses the near plane with the integer 0xFFFF9000 in a
float register, multiplies it by one and clips the marked ones in a second pass. The float unit must keep the bits of a number whose exponent
is 255 (`CalculateHuge` in `host/vu1_instructions.h`): when it did not, the volumes the camera stood in lost those triangles.

**Circle to grab:** ropes (kind 3, from a jump), pipes (jump, then circle), ledges (hang, jump up), attach points (kind 5) and crawl spaces (kind 8:
circle in, stick along, triangle or the end out) work; poles and hooks were not played. Sly hanging still at a roof's edge is right: the original does the same.

**Traces:** `SLY2_TRACE_PLAY=1` also prints each guard's states (one bit each) and what circle could reach and each change of the jump's state. It prints tasks, the record each sequence is at, guards' script commands, the volumes round the player, and where driven
characters are. `SLY2_TRACE_SCRIPTS=1` adds every sequence and script of the level (`scr.py LOG NUMBER` finds a number in them).
`SLY2_TRACE_OPTIONS=1` lists the option offsets placed by a guess: read it first when a member that an option should fill is empty.
Sequence kinds are `JSGEK_` in `stepguard-jsg/AddJsgContext_file.cpp`; script commands are `PCMDK_` in `script.h`.

**Two structs for one object** made three of the last stops: LOOKATGOAL and ACT1, CARRY and LIFTPT, a private read of ASEGMSG. When a field reads
nonsense, find the other struct of the same object and compare host offsets. SPAWN and BRK were such a pair: two setters named for one class, readers of the other.
Five more, found from "no guards patrol in Paris" and "Sly falls through the map", each with a test in `tests/test_sly2_record_views.py`:
- *No guard came back in a hub*: `FPosInPathzone` read the zone's graph at the console's 0xE0, so no point was in any zone, every stretch of a guard's path
  was excluded and `PpointChooseSpawn` found no place (a guard is made only when there is one).
- *The game froze when a guard walked round an obstacle*: `GoalFollowCrv_Update` read `OBSTACLE::group` at the console's distance, a number that is never 0
  on a host, and went from state 0 to 1 and back without end.
- *Water did no harm and Sly sank to about z -4600*: `InitBrk` set the damage of a WATER through BRK, and the level's options for water went by BRK too.
- *Water did not notice Sly in some runs*: `UGetWaterSubmerged` read the height of a STEP at the console's distance, halves of pointers on a host, so it
  depended on where the system put the program. A fault that comes in one run of four: run it under lldb with address randomisation left on.
- *Guards saw Sly on a hiding place*: `func_00154770` read the second word of the place's MEMBER at the console's distance.

**A host constructor by placement new can skip the init functions retail calls** (CM_Construct lost those of its look and zoom policies): compare with retail's calls.
**Prints for debugging:** `__builtin_printf` and `dprintf` in game code trap as functions without host code. Declare a print function in
`host/script_text.h`, define it in `script_text.cpp`, and take both out again.

**Speed:** the build translates five VU1 programs from sly2-decomp's source to C++ (`port/tools/vu1_programs.py`, `vu1_translate.cpp`);
the interpreter (`host/vu1.cpp`) runs the rest, and all with `SLY2_INTERPRET_VU1`. The software GS (`--scale 0`) draws in bands on up to eight
threads (`common/parallel.cpp`), also sprites that read their own target when they do not read what they drew. `SLY2_TRACE_FRAMES=1` prints the
frames of each second, the longest gap between two, and the processor time each thread took for a frame: compare that, not the frames, since other work on the
machine changes those. Paris roofs (`first_paris_level.txt`, 2026-12-31, on a fast Mac): 60 in every second (56 before, 43 while the machine was busy), with game 1.0 ms,
VU1 5.9, GS 4.4, window 5.6; the threads run beside one another, so the longest counts. On a Steam Deck (2027-01-02, half a minute of scripted
play in each of the eight hubs) the median is 60 everywhere; VU1 and the GS take up to 15 ms in the heaviest seconds (level rows 2, 8, 12), and 16.7 is the limit. Row 17 stops once for
0.2 to 0.4 s in the same part of the script, which is older than the work on VU1 and not looked into. The translator leaves out the MAC flags that
nothing can read (1120 of 1299), and what is left of an operation is the host's own with denormals flushed. After a change to VU1 run with `SLY2_CHECK_VU1=1`: each program is run by the
interpreter too and compared. A call that gets the VU1 `Machine` has the compiler keep all of it in memory, for the whole program: everything that a step or an end does is inlined.
Flags that show four cycles late are in a `FlagDelay` there, and in a queue in the interpreter. Two runs of one
script drift apart as soon as frames are late, so compare the ratio of two threads' times, of which a change touches one. The game's clock follows real time, between a frame of 1/60 s (less with `--fps` above 60) and one of 1/30 s.

**Late frames:** the game waits for a 60 Hz tick after each frame. One that is late for its tick is shown when it is drawn and the next begins at once;
before 2027-01-01 it waited for the tick after, so frames of 17 ms gave 30 a second. The driver holds a tick back while the window has not taken the frame
before (`host/display_driver.cpp`). To see late frames on a fast computer, shorten the tick: `--fps 300` with `prologue_end.txt`.

**Graphics card:** `host/gpu_gs` draws what the software GS's front end (packets, registers, memory, palettes) hands it. Each frame buffer is a texture;
each 8 KiB page of the memory has an owner, which says whether a texture is read from the memory or from a buffer. Bits masked one by one, sums that
wrap, the test of the frame's alpha and 16-bit pixels over 32-bit ones are done in the shader. On recorded packets, over 99% of the pixels are within 8 of
the software GS at its resolution. When a picture looks wrong, compare with `--scale 0`, and look for `[warn] GPU GS`: it names what is not done.
`SLY2_TRACE_GPU=1` lists what each frame's draws are; `SLY2_NO_TEXTURE_BARRIER=1` takes the way of cards without that extension.

**Interlacing:** staging draws every frame for the same field (`stage_sly2.py`); retail's half-line steps made the picture jump at 60 frames.

**Sound:** `host/sound_mixer` plays the banks and streams the game asks for, to the speakers (`SLY2_SPEAKERS`) or `SLY2_AUDIO_FILE`;
`SLY2_TRACE_SOUND=1` lists the commands with their time. A capture writes the original's commands to `sound.log` beside its `sound.wav`.
`port/tools/sound_levels.py RECORDING.wav LOG` finds each speech line (and with `--bank SECTOR` each bank sound) in a recording: when, how loud, how high.
In task 1680 the original's log needs `--bank 531a0`; the port's recording is about 0.12 s ahead of its log: `--offset 0.10`.
- Loudness is the square of the product of all volumes, with an equal-power pan; streams are at half (`kStreamGain`). Speech: 0.341 a side there,
  0.35 here. A few samples clip in the loudest second.
- Bank sounds, original against the mixer's figure: most are 7 to 19 % off either way. Not explained: 0xa6 -31 % and one 0x45 -49 % (weak matches),
  0x3d about half. The message of a4f37a0 is less exact about this than these figures.
- Samples go through the sound processor's four-point kernel (`Interpolator`); fitted to speech in a capture, it leaves one gain at all heights.
- Bank sounds (`host/sound_blocks.cpp`) follow snd989's specification of the game's driver (tag `v3.1.3a`, see
  `THIRD_PARTY_NOTICES.md`): steps, choices, loops, release parts, child sounds, oscillators, registers, noise, limits. All 12,995
  sounds of the disc's 43 banks play under the address and undefined-behaviour sanitizers. The loudness figures above were
  taken before.
- Compared with the original (`console_capture.py` on `first_paris_level.txt`): its `sound.log` fed to the mixer alone, at
  the log's times, then `sound_levels.py` on both recordings. Five of the six tones heard clearly in the original are within
  9 % (45/3 at 21 s is 47 % louder here: speech starts at the same moment and probably hides part of the original's, not
  proven; the tones it takes in turn come in the original's order); 11 of the 12 sound handles the game names are the ones
  the driver's numbering gives. Quieter tones are hidden under the original's music and speech.
- A sound that loops over a noise step (0xc1 of the bank 5cfc0) keeps the noise of its first pass. In the original's state after 30 s of it, two
  voices play it, one on each half of the sound processor, both begun with the sound. Here each pass added a voice, up to 16: 14 dB too loud in one
  ear while Sly speaks in the cellar of task 1773. With one voice it is 2 dB above the original, and its colour is a little darker: not explained.
- Gaps: no reverb, no ducking, no 48-voice limit or theft, a smooth pan (command 0x21, flag 4) is set at once, the streams do not
  follow the specification yet, the answers to extension commands 0xB and 0xC. The mixer's
  output has not been diffed against snd989 in its simulator.

**Input and card:** `--input FILE` / `SLY2_INPUT` (format: `host/input_script.h`), `--card` / `SLY2_CARD`. Sly 2 reads the two button bytes in the
other order than Sly 1: the swap is in `host/pad_source.cpp`, keep it out of the shared pad code.

**Suite:** CI builds the game, starts it without a disc and runs the tests of its code. What a build leaves out is in `port/sly2/known_gaps.txt`, and
`tests/game_code_known_failures.txt` is for tests that fail already: empty since 2027-01-01, keep it so. `tests/sly2_pointer_types_known.txt` names the units whose pointer types a newer Clang refuses: it only shrinks. `test_port_renderer_e2e` does not build on a Mac. `test_sly2_host_dma` is killed at its start by the
machine's security software on some days (2026-12-29 to 31): signal 9 and the program's file gone. That is not a failure of the code.
On 2026-12-31 it also removed a small C++ measuring tool (`find_streams`, twice) and a copy of the game's program made for a comparison: measure in Python,
and compare two versions by building each in the usual place.

**Tools for pictures:** `--screenshots DIRECTORY` keeps a picture of every second. `try.sh NAME SECONDS INPUT FIRST STEP` (absolute input path) runs
a script and shows a crash trace or makes a sheet of the pictures; `crash2.sh SECONDS` (env INPUT, ALARM) gives an lldb trace. `SLY2_TRACE_DRAWS=1` (every draw of each frame), `SLY2_TRACE_VIF=1` (60 MB in 9 s, keep the tail). In
`port/sly2/scratch/tmp`: `build.sh` (cached build), `go.sh NAME SECONDS ARGS` (one run; `look/NAME.{log,calls,ppm,png,wav}`, `EXE=` picks
the program), `kicks.py`, `frame.py`, `strip.py LOG PROGRAM N`, `vu1dis.py`, `mkedits.py`, `suite.py` (the suite, 6 at a time; `suite.sh` is broken).

**VU1:** program 0x140 still sends packets without an end (quadwords 0xF6 and 0x2DD): dropped with a warning; blot or text.

**A crash that comes and goes with optimisation or layout is a wrong offset, not the compiler:** the last four crashes were views or options at retail
offsets writing over a pointer. `padviews.py CALLS` lists the private views left in functions a run reaches (91). Suspicious: LOTASK,
SAFEMEMBER, JtcsRadius, JTCSINFO, JTALPHA, PATHOBJECT, GOALVIEW, LOCLASS13VIEW, XFSETLINK, SPAWNGOAL, POOLO. Options for members inside an embedded record are placed from the nearest named
member (`TranslateOffset` in `option_services.cpp`) and can land wrong: name the member, as `bentley.h.edit` does.

**Look first at our own stand-ins.** Four stops of this step were host functions from before the decompilation had the real one, or an edit of
ours with a typo that dropped a whole function. Three checks, before reading any game code:
- `<build>/left_out_functions.txt`: a game function there other than `LoadGlobsetBndTreeFromBrx_file` (sdk ones are known) is our bug.
- `host replaces ...` lines in `scratch/loop/build.log`, and `shadow.py` (below): each stand-in whose comment says "draft" or "not
  decompiled" should be compared with the staged source and removed when the game's is typed. Left to do in `so_services.cpp`: CSo_Clone,
  ClonePo, RemapSoXfRef, MeasureCrv, FillCrvcCache, ConstrFromCnstr, EnsureSoOxa, PxfFromAloRef; also CAseg_LoadFromBrx,
  HookupCg, SetStepGravityRatio, LoadOptionFromBrx. Not every one is wrong: some exist for the host's layout.
- Example (2027-01-02): our `GetXfLocalRateMatrix` swapped two axes, so a point under a turning body seemed to move at the spin times its distance.
  Dimitri walked at twice his speed in each turn and fell off the boat of his job.
- `typed edits skipped` in `build.log`: one block that misses drops all the unit's edits. Staging widens padding arrays of view structs
  before edits apply, so an edit must not quote a `u8 unknown_...[...]` line of a view: add a new struct and edit the uses.

## sly1-nx may be used (author's go-ahead, AGENTS.md "Approved project reuse")

SlyC00per's Sly 1 port, AGPL-3.0-or-later; a copy at 3e882f2 is in `port/sly2/scratch/sly1-nx` (ignored by git, read only). Its PS2 model
(VIF1, VU1, GS) is this port's design too. This is an exception to "derive everything yourself": credit what is taken in
`THIRD_PARTY_NOTICES.md`, take no game data, and check that Sly 2 behaves the same before relying on it.

- Sound: `docs/AUDIO.md`, `port/audio/audio.cpp`, `port/platform/iop.cpp`: banks, VAG samples, command replies.
- Picture: `docs/RENDERER.md` (destination alpha, volumes, shadows' small targets), `port/render/gs.cpp`.
- Movies: `docs/VIDEO.md`, `port/video/`. Saves: `port/platform/memory_card.cpp`. 64-bit: `docs/DESIGN.md`.

## GS compared with sly1-nx (3e882f2, 2026-12-29)

`software_gs.cpp` matches sly1-nx's reference rasteriser (`port/render/gs.cpp`) on destination alpha test, blending, FBA/PABE/COLCLAMP,
texture functions and palette layout: no missing fix found there. Not run side by side. Leads from its `docs/RENDERER.md`, untested on Sly 2:

- Sly 1 darkens with volumes: walls write alpha 0x80 with a blend that keeps colour (TEST 0x71001, ALPHA 0x6A), then a dark polygon
  is drawn with DATE. For the black full-screen sprite (seen before the software GS): is DATE set on it, and did an earlier pass write the mask?
- Sly 1 ends each frame with a sprite of the previous frame at FIX 0x30 (motion blur). A possible source of doubled edges.
- It drops the odd field's half line (`ofy & ~15`) in its GPU path only; ours keeps it, as its reference rasteriser does.

## Side queue

- **Blend tables with retail strides that hold `ASEG *`:** `EnsureAsegBlendDynamic` (0xC); plain blends (`ENT`/`BLENDENT` are 48 bytes on a host against
  the 0x20 stride; dropping their 8 padding bytes gives 32), `BuildPlainBlend` (own ASEG/CHN/VT views, an `int pasegbl`). Run blends: `RUNBLEND` is 192
  bytes on a host, its readers use retail's 0x90 to 0xA0 (`func_0020B840`, `ResetRunBlendFootsteps`, `SetRunBlendU`, `UpdateRunBlendFootsteps`).
- Player views still at retail offsets: PLAYERJT in AddJsgContext_file, JTSTANDVIEW, JTJUMPVIEW, `GoalBrain_Update`'s JTVIEW (0xE20), `fun_001453f0`.
  GOAL's subclasses have views whose fields no header names. `BLOTNODE::next` (0xB4).
- `<stage>/unit_views_left.txt` lists the class views `unit_views.py` leaves (84): look there when a unit reads a wrong field.
- `CedgeFindAtPos` (left out: 32-bit tree view, 12-byte nodes) and the pcbsp view of `sm/FPointInAloParts`.
- Views over larger bases: CARRY is an XFM plus bytes, its objects may be SOs (0x180). Local `*VIEW` structs at retail offsets:
  the C views pass covers headers only.
- `LoadSwPzgraphFromBrx_file.cpp` allocations `cpathzone * 4` and `* 8`; `missile_proxy_12eb48.cpp` (`csnd << 2`, slot `<< 4`, sound
  `* 0x14`).
- Calls still short of arguments: `python3 port/sly2/scratch/tmp/missing_args.py STAGED`.
- Option targets: `func_002599F8`, `func_00259A08` to `A78`, `B00`, `B10` return `object + retail offset` as an int: do as the `Pmember*`
  units do (`sly2_host_option_offset`). Still unmapped: `GetCurrentOscillatorWave/Wobble`, `PemitboxEnsure*`, `PvEmit*Ensure*`. The
  `option offset ... names no annotated member` lines (Sly and Bentley 0x554 to 0x614 and 0xE90 to 0xEF4, `PtnfnFromTn`) move with the
  member before them; name the members to be sure.
- Vtables stored by hand: `CloneVehicle`/`AddVehicleGun` (D_002C94A0), the menus and `StaticInitMenus`.
- Menus: list link 0x14 in `jump/StartupJmt__Fv.cpp`; `CGc_PushScreen()`/`PopScreen()` without the screen in `PauseMenu_Show/Hide`.
- Missing arguments: `WakeSo()` (DiscardSoXpsWith), `GetPoVjoyMode()` (FPoHasVjoyMode), `TranslateSoToPos()` (TranslateStepToPos),
  `PauseEmitterIndefinite`, `AdjustCmCpdefi`, `CompleteSaveScan`, `GetSuck_154D88`.
- Pointer arrays sized `<< 2`: `ClearGuardPathMode_file.cpp:137`, `HashTable_Clear/Resize`. `InitIkLimb` has no limb lengths (VU0).
- No unit test covers CSo_Clone's copies of limbs, mirrors and segments.
- 29 units have functions left out for not compiling (start of `port/sly2/scratch/loop/build.log`); each is a trap.
- Guard views still at retail offsets: `UpdateGuardSensor`, `fun_0020a818`, `ClearGuardPathMode`.
- `memset(&x, 0, retail size)` on structs that are larger on a host (WKR, 0x60).

Added 2026-12-29:
- `views.py` lists flat retail views still laid over classes: LASERBEAMLOS, LOCLASS13VIEW, PATHOBJECT, SLYGLOW, JTSTANDVIEW, JTCSINFO, SAFEMEMBER, XFLINKVIEW, OWNED, SOLISTED, WRMATRICES, LOTASK, SPAWNEDRIP, EMITO, ATTACHTARGETVIEW,
  JTALPHA, CLUTTEX0, SURFACEBASE, SPAWNGOAL, SCRIPTOBJ, and the messages BOMBMSG, WKRMSG, GADGETMSG, MSGHIT.
- Narrow pointers: `jt/PloFindScriptObject_file.cpp` (`int asegResult`), `sndsystem.h` field_0x74, `RIP::Init`'s third argument,
  `ReadbackRelitColors`. No host vptr: `g_meter`.
- `SLY::PvPart1320/1C30/1FF0` still return `this` + retail's offset. The bomb PMF D_002A4B10 is virtual (index 0x4e) and would trap.

Scripts in `port/sly2/scratch/tmp` (ignored by git): `go.py N LINES` (build, one run, source of the top N crash functions), `show.sh NAME`,
`d.sh SCRIPT LINES` (lldb), `watch.py` (watchpoint on a field), `off.py HEADER CLASS FIELD` (host offsets), `abi.py` (definitions that take an
integer where a caller passes a pointer), `shadow.py` (host functions that hide a game one), `views.py`, `narrow.py`, `slots.py`,
`symdis.py NAME` (retail disassembly with names: read it, never commit it), `mkedits.py` (`edit(unit, [(old, new)])`), `suite.py` (all
tests, 6 at a time, 8 minutes).

## How the build works

- Host changes go in `port/sly2/host`, edits of staged source in `port/sly2/edits`, aliases in
  `ALIASES` (`port/tools/build_sly2.py`). The staged copy of the last build is `port/sly2/scratch/loop/build/stage/staged`.
- The edits of a unit apply whole or not at all.
- A unit that does not compile is left out without an error.
- Neither Mach-O nor ELF can alias a symbol of another object at an offset (`place_world_aliases`).
- `sly2_host_build.without_host_replaced` renames host-defined names in units that also hold other functions.

- Passes that run by themselves, so do not repeat them by hand: C views of classes at host offsets (`c_views.py`), arguments left in
  registers (`forwarded_arguments.py`), 32-bit words that hold addresses (`pointer_words.py`), callers and functions that disagree on how a
  CRef is returned (`result_conventions.py`; not for variable argument lists: edit those callers), object arguments of script bindings
  (`object_arguments.py`), globals of unnamed struct types (`named_data_types`), arrays of pointers (`widen_pointer_arrays`), matrices by value (`BY_VALUE_RETURNS`), class
  factories (`host_factory`, `chain_factory_units`, `constructor_factory_unit`).
- `jt_parts.py` gives the player's parts their storage in JT and moves raw retail offsets; `unit_views.py` lays out a unit's own view of a class by the
  class (`NAMED_VIEWS` for views under another name); `widen_callback_arguments` types the functions of the world's callback queue.
- A queued interrupt is delivered by whoever leaves the processor idle (`run_idle` in `kernel.cpp`). If runs hang again, `scratch/tmp/hangs.sh BINARY RUNS`
  counts them; start four at once, since the old hang needed a loaded machine (6 of 48 before the fix, 0 of 96 after).
- Every function a header in `port/sly2/host` declares counts as defined by the host, and the game's is then left out. Declare what the
  game defines in the `.cpp` that calls it.
- A host's CRef is 16 bytes with the payload at 8. In a local view, make a number `__attribute__((aligned(8)))` and an address
  `__INTPTR_TYPE__`: the upper half of a number's payload is not written, so never read it at full width.
- `BSP_NO_END` (0x7FFFFFFF) stands for "no end" where retail compares node addresses.
- The object cache (`port/sly2/scratch/loop/object-cache`) keeps a build at about 30 to 40 seconds.
- `scratch/tmp/it.sh` (whole check, under a minute), `d.sh SCRIPT` (lldb, from the repository root), `mkedits.py` (`edit(unit, [(old, new)])`
  writes an edit file), `vudis.py ADDRESS SIZE` (retail disassembly to read, never to commit), `raw.py` (table functions at raw offsets).
- An edit's old text is matched after `widen_xfm_padding`: do not include an `unknown_0x50[...]` line of an LO class.
- A run that ends in a host trap (exit 70) reads as milestone 0: look at the end of `run-1.log` before believing WORSE.
- For many levels and tasks: `sweep.py FIRST LAST [JSON]` (runs of `restart TASK` from `sweep.json`, ten at once, prints each stop with its stack; env EACH = reads
  a task, 600 or 330), `rows.sh SECONDS ROW...`, `play.sh SECONDS NAME...` (scripts in `rs`), `sheet.py OUT STEP PPM...` (one picture of many),
  `covtable.py` (the table of jobs), `private.py` and `private_h.py STAGED` (views at the console's offsets in units and headers), `props.py STAGED` (property lists whose offset names no member), `viewcheck.py STAGED`.
- Quick tools in `port/sly2/scratch/tmp`: `levels.sh SECONDS ROW...` (level rows, four at once), `tour.sh NAME SECONDS TASK "X Y Z"...` (restart at a task and
  visit places), `padunedited.py` (raw views without an edit), `suite.py` (whole test suite in parallel, about 5 minutes), `restage.sh` (stage and syntax check,
  35 seconds), `dbg.sh SCRIPT` (lldb on the last build), `byvalue.py STAGED` (functions whose declarations disagree on by-value results).
- More tools there: `syncmp.py` (new syntax errors of `tmp/st4/staged` against `tmp/st5/staged`), `lostdata.py` (data the build left as
  zeros), `slots.py` (object arguments received in a 32-bit variable). Other work shares the machine: use `check --seconds 90`, since a
  slow run cut at 30 seconds reads as WORSE.
- Known failing tests: `test_port_renderer_e2e` (`TIMER_ABSTIME`), and, when `OPENTHIEVIUS_SOURCE_SLY2` is set (they are skipped otherwise),
  ten whose programs use names older than this pin: `test_sly2_` `frame_loop`, `mmio_game_code`, `dma_game_code`, `direct_renderer`,
  `frame_oracle`, `card_game_code`, `stream`, `gs_bridge`, `display_window`, `heap_game_code`. `test_sly2_vu0` shows how to bring one
  up to date.

## Patterns that keep recurring

Retail 32-bit views (pointers in `s32` parameters or int slots, 8-byte members holding pointers), hard-coded retail offsets
and sizes (heap overflows that vary from run to run), registers the source never writes (pass the object), same-named local
structs in different units, factories declared `void` that must return the object, retail vtables
(`sly2_host_set_vptr_sized`), an object's frame read or assigned at retail's offset 0 (a host has the vptr there: name `pframe`), `memset` and slot sizes
of retail, names the decompilation defines differently from its manifest.

Found this step, each fixed as a pattern: list links and slot sizes as retail literals (host units too); an option offset into a class only a
unit defines, a pointer array, or an array of structs holding pointers; 12-byte blend entries (packed pointer at +4); LO plus bytes for XFM;
`this + 0xNNNN` accessors; a pointer field declared `s32` (the option loader prints `stores an object in a member of 4 bytes`).

- A member shared by a pointer and flags (`GEOM::plvo` and `grf`, `LO::pgrfentry` and `grfSw`): the wide pointer covers the bits after it, or
  the word reads half the pointer. Give the pointer a member of its own, or widen the word. Then search for every test of the old word:
  `ProjectSoTransform` asked the low word of `grf` whether a shape's vertices move, which was 0 from then on. After a crawl Sly's hull stayed
  flat, and every slope held him (fixed 2027-01-02).
- A part embedded as `u8 name[N]` with later members that are really inside it (`SLY::carry`): reserve `sizeof` the part and alias them.

Found on 2026-12-30:

- An option of an object whose table has no class in `src/data/host_class_offsets.cpp` is read at retail's offset, and nothing is said. Look
  there first when a script gets a null or odd value. Tables the units write by hand (`vt`, `D_002CA8A0`, `g_vtableAcgb` and the other
  animation channels) still have none.
- Records passed as `void *` between a sender and its receivers (messages): both must have one layout. Animation events are `ASEGMSG`, with
  the event as a 32-bit word at 12 on a host. A receiver that takes the record as an `int *` is wrong.
- `BASIC` on a host is the vptr and three pointers (32 bytes): a C view of a handle starts with them (`targetholder.h.edit`).
- A C view that pads over a pointer reads another field and stops nothing: `FSpritePaused` read a label's length, so the cover of a level change
  was not seen to end and the scene flashed before the title movie (fixed 2027-01-01, `test_sly2_record_views.py`).
- A field in a C view that hides its base's keeps its own place (`c_views.py`). A virtual slot left as `SLY2_HOST_TRAP` in a header
  (`cmhost.h`, menus) stops the game although the function exists: declare the override.
- Speech is mono "VAGp" streams. Object id 7 is Sly, 8 is Bentley.

- An edit with an error, or a header that clashes, drops the unit without a message in the summary: after each build run
  `grep "do not compile left out" LOG | grep -v " sdk/"`, and read "called a function that has no host code" as the same thing. A `static_assert`
  with `pathzone.h` in `GoalFollowRoute_SetState` dropped it although it compiles alone; the cause is not known.
- Offsets of list links written as `#define ..._OFFSET 0xNN` in a unit, and `count << 2` for an array of pointers.
- Two levels' options in one host slot: the log says `share host storage`. Name the members in the header's edit.

Found while starting every task (2026-12-30), each worth a search before the next hunt:

- An option at an offset no member is annotated with (a macro's members, a second base) is a guess and lands beside: `stage_sly2.py` reads macros and
  several bases now, and `SLY2_TRACE_OPTIONS=1` names the class of each guess.
- An address kept in a word that is 4 bytes wide somewhere on its way: an array's address in an `int` (`CarryThrow_UpdateArc`, `FCanSpotTarget`), an id
  that the loader has already made an object (`CopyEffectSourceIds`), a C view whose member is `s32` where the class has an address (`viewcheck.py`: none left).
- A buffer of bytes that a function fills with a record of addresses (`STEPGUARD::scratch`): it must grow with them.
- A part handed out as another class (`MURRAY::PvCarry`) must be aligned as that class, or its members move when something before it grows.
- MEMBER (`pzo_hide.h`) and TGTDEF (`sw.h`) are one record, with the vptr first on a host.
- In a crash trace the first game frame's `+ N` is the return address of its last call, not the place of the fault: look after it.

## Open gaps

Option type 4 (VU0). `D_002C40A0`-like
data words that hold a retail address are only numbers on a host: name the object in the unit that reads them. The built-in font's
bitmap and palette headers (`InitStaticBitmapA/B`: `PALH`, `BMPH`, `CopyPaletteHeader`) are copied as retail's 32 bytes.

## Dead ends

- A host stand-in in `backfills.cpp` or a host unit replaces the game's function silently: a print in the game's code that never shows means that.
- The matrix product: `A * B` applies B first. Do not swap operands in an edit.
- The game's heap does not check: a level that overflows it shows as a bus error far away. It is 64 MiB now.
- Running built programs from `/private/tmp`: endpoint protection kills them. Keep build and temporary directories in
  `port/sly2/scratch`.

## Proposed milestones

With `start_new_game.txt` or a longer script (1 to 3 hold now):
1. The title screen is left by START and the briefing starts.
2. The player has control (`bevy_player_input_from_pad_cm`), and pushing the stick changes the character's position.
3. `random_play.txt` runs 190 seconds without a stop.
4. 60 frames a second on average over a scripted run.
5. The first level's end is reached by a script (the prologue's end holds now, from its task 1689).
6. A hit is taken and play goes on (holds now).
7. The first Paris level loads and runs 58 seconds (holds now).
