<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
# The movies of Sly 2

The US disc has 46 movies. They have no names there: a level or the program keeps a record for each, with its first sector, its size and a number.
The names below are ours, from what the movies show; a title in one is the title on the screen. The program prints the name when a movie starts
(`port/sly2/host/movie_names.cpp` has the same list, and a test compares the two).

Within an episode the numbers run in one order: the briefings of the jobs, the opening, the ending.

| Number | What it shows | First sector | Length | When it plays |
| --- | --- | --- | --- | --- |
| 0x7D4 | Bonus: the television advert | 29785 | 0:30 | Square in the selector, with episode 5 at 100 % |
| 0x7D5 | Credits | 1141785 | 2:14 | after the finale; Square in the selector, with episode 8 at 100 % |
| 0x7D6 | Episode 1, first briefing | 939580 | 0:51 | warp 1798 |
| 0x7D7 | Episode 1, second briefing | 250635 | 0:52 | warp 1834 |
| 0x7D8 | Episode 1, third briefing: Operation: Thunder Beak | 209416 | 0:57 | warp 1887 |
| 0x7D9 | Episode 1, opening: The Black Chateau | 1298436 | 1:26 | the episode is started from the selector |
| 0x7DA | Episode 1, ending | 58380 | 0:43 | warp 1933 |
| 0x7DB | Episode 2, first briefing | 1261345 | 0:40 | warp 1998 |
| 0x7DC | Episode 2, second briefing | 196446 | 0:45 | warp 2061 |
| 0x7DD | Episode 2, third briefing: Operation: Hippo Drop | 48779 | 0:51 | warp 2087 |
| 0x7DE | Episode 2, opening: A Starry Eyed Encounter | 1326206 | 1:26 | the episode is started from the selector |
| 0x7DF | Episode 2, ending | 92343 | 0:41 | warp 2129 |
| 0x7E0 | Episode 3, first briefing | 327393 | 0:42 | warp 2185 |
| 0x7E1 | Episode 3, second briefing | 80766 | 1:09 | warp 2278 |
| 0x7E2 | Episode 3, third briefing: Operation: Wet Tiger | 293878 | 0:40 | warp 2294 |
| 0x7E3 | Episode 3, opening: The Predator Awakes | 124137 | 1:19 | the episode is started from the selector |
| 0x7E4 | Episode 3, ending | 220097 | 1:09 | warp 2349 |
| 0x7E5 | Episode 4, first briefing | 68821 | 1:05 | warp 2442 |
| 0x7E6 | Episode 4, second briefing | 1195905 | 0:54 | warp 2532 |
| 0x7E7 | Episode 4, opening: Jailbreak | 260612 | 1:36 | the episode is started from the selector |
| 0x7E8 | Episode 4, ending | 36306 | 0:52 | warp 2604 |
| 0x7E9 | Episode 5, first briefing | 186069 | 0:58 | warp 2641 |
| 0x7EA | Episode 5, second briefing | 301079 | 1:11 | warp 2690 |
| 0x7EB | Episode 5, third briefing | 283269 | 0:59 | warp 2743 |
| 0x7EC | Episode 5, opening: A Tangled Web | 1268530 | 1:12 | the episode is started from the selector |
| 0x7ED | Episode 5, ending | 1285755 | 0:53 | warp 2824 |
| 0x7EE | Episode 6, first briefing | 927147 | 1:04 | warp 2864 |
| 0x7EF | Episode 6, second briefing | 949645 | 0:52 | warp 2916 |
| 0x7F0 | Episode 6, third briefing: Operation: "Choo-Choo" | 1318189 | 0:40 | warp 2946 |
| 0x7F1 | Episode 6, opening: He Who Tames the Iron Horse | 102160 | 1:32 | the episode is started from the selector |
| 0x7F2 | Episode 6, ending | 961247 | 0:49 | warp 2969 |
| 0x7F3 | Episode 7, first briefing | 143138 | 1:23 | warp 3042 |
| 0x7F4 | Episode 7, second briefing | 314144 | 1:14 | warp 3117 |
| 0x7F5 | Episode 7, third briefing | 1182368 | 1:12 | warp 3188 |
| 0x7F6 | Episode 7, opening: Menace from the North, Eh! | 878801 | 1:16 | the episode is started from the selector |
| 0x7F7 | Episode 7, ending | 236634 | 1:02 | warp 3292 |
| 0x7F8 | Episode 8, first briefing | 1169591 | 1:07 | warp 3377 |
| 0x7F9 | Episode 8, second briefing | 176772 | 0:58 | warp 3451 |
| 0x7FA | Episode 8, opening: Anatomy for Disaster | 159131 | 1:15 | the episode is started from the selector |
| 0x7FB | Episode 8, ending | 1346895 | 2:55 | warp 3494 |
| 0x801 | Bonus: the making of the game | 973088 | 9:38 | Square in the selector, with episode 7 at 100 % |
| 0x802 | Bonus: the presenter in Paris | 204695 | 0:20 | Square in the selector, with episode 3 at 100 % |
| 0x806 | Prologue, ending: the title sequence | 3232 | 1:52 | warp 150652 |
| 0x808 | Start: the publisher presents | 959782 | 0:04 | the game starts |
| 0x80A | Start: the developer's logo | 1388808 | 0:09 | nothing found that asks for it |
| 0x80B | Bonus: the gang's introduction | 897202 | 2:14 | Square in the selector, with episode 1 at 100 % |

"Warp" is the object of a level that leads to another level, or to the same one again; `SLY2_TRACE_PLAY=1` lists those of a level with their
movies. An opening can be seen again from the selector. The levels name the warps of their whole episode, so any level of it can start them.

## The files

A movie is an MPEG-2 program stream (ISO/IEC 13818-1): one video stream (ISO/IEC 13818-2; 640 by 480, one of 720 by 480, 29.97 pictures a second,
frame pictures of all three kinds, interlaced in form) and one sound track in the first private stream, whose packets begin with `FF A1 00 00`. The
track is the sound processor's ADPCM in two channels, 0x20 bytes each in turn, after a header of 40 bytes: `SShd`, 24, the kind (0x10), the rate, the
channels, the interleave, two words of the loop, `SSbd`, the size. The briefings are at 22050 Hz, two bonus movies at 48000 and the rest at 44100.

## How the port plays them

The game's own code queues a movie, reads the controller, draws the picture and shows it. The port stands in for what a computer lacks: it takes the
file apart (`movie_file.cpp`), decodes the pictures (`mpeg2_decoder.cpp`, written from the standard) and mixes the sound (`sound_mixer.cpp`).
`movie_services.cpp` puts them together. The sound keeps the time; a picture that is late is left out. On a console the first movies can be skipped
once they have been seen, and no other. With the mod `skip-movies` (OpenThievius-mods), Start held for a second skips any movie; a press of any button shows the sign for it.

The first two columns of the pictures on the disc are spoiled: a white or grey line on the left, which a television hides behind its edge. They take the
third column's pixels (`cover_left_edge`).

`SLY2_MOVIES=0` passes all movies over. A run with an input script does so too, because the times in the scripts are those of a game without movies;
`SLY2_MOVIES=1` plays them there. The word `warp OBJECT` of an input script takes a warp of the level with its movies: `900 1 warp 1798` in the
level row 2 shows the first briefing of the first episode.

## What was checked

- All 46 movies decoded from the disc have as many pictures as another decoder finds, and the same ones: the mean squared error of a picture is at
  most 0.15. A picture takes 0.3 ms on an Apple M5 Pro.
- The sound of the first movie in the port's recording is as loud as in the console's (0.50 and 0.49 of the samples).
- In the game: the publisher's movie; the title sequence after the prologue; the opening of the first episode, from the selector; a briefing from its
  start to its end, with the sound at the same distance all along; the finale and the credits, each skipped.
- Not seen in the game: the bonus movies, and subtitles, which the US version does not have.
