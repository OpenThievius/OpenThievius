<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
# Mod candidates

What the port adds to a game that the original does not have, to move into mods once the mods repository is ready. Add a row
when such an addition lands. What the port needs to run on a computer (window, saves, controllers, graphics) is not listed.

| Game | Addition | Where it is now | What a mod needs from the SDK |
| --- | --- | --- | --- |
| Sly 2 | "Invert Camera Left/Right" row on the Options page | `port/sly2/host/options_menu.{h,cpp}`, `settings.{h,cpp}`, `port/sly2/edits/include@pausemenu.h.edit` | a way to add an Options row and to turn the camera's left and right; a setting the player can change in the game |
| Sly 2 | Hold Start for 1 s to skip any movie, with an on-screen sign (the console skips only the first movies, once seen) | `port/sly2/host/movie_services.cpp` (`SkipSign`, `draw_skip_sign`) | a way to end the running movie, to read the controller while it plays, and to draw over its picture |
| Sly 2 | Hold Start for 1 s to skip a scripted binocucom scene, with the same sign (the console has no skip) | `port/sly2/host/{scene_skip,skip_sign}.{h,cpp}`, `draw_scene_sign` in `display_window.cpp`, `port/sly2/edits/` (`CGc_Update`, `AddJsgContext_file`, `bevy_player_p15_binoc_default_file`) | a way to know that a scripted scene runs, to end its waits, to keep Start from the pause menu, and to draw over the picture |

## Potential additions

Not in the port yet.

| Game | Addition | What is known |
| --- | --- | --- |
| Sly 2 | Widescreen support | the port's picture is always 4:3, with black at the sides |

## To decide

| Game | Addition | Question |
| --- | --- | --- |
| Sly 2 | `--fps` above 60 | part of the port, or a mod? |
| Sly 2 | `--scale` (resolution above the console's) | part of the port, or a mod? |
