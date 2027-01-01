// SPDX-License-Identifier: AGPL-3.0-or-later
// Skipping a scripted binocucom scene. The game has no skip for it: the scene is a sequence of the engine, so while it is skipped its waits
// (for a voice, a button, a time) end after one tick and it starts no voice; everything else runs, and sets what it sets.
#ifndef SLY2_HOST_SCENE_SKIP_H
#define SLY2_HOST_SCENE_SKIP_H

extern "C" {
// The binoculars a script raises (mode 1): 1 when they go up, -1 when they are away.
void sly2_host_scene_binoculars(int change);
// Once a tick, on the game's thread. `binoculars` is the world's count, which the keypad raises too; `buttons` the game's. Non-zero while a
// mod watches a scene (cutscene.h): Start is then not the pause menu's.
int sly2_host_scene_skip_update(int binoculars, unsigned buttons);
int sly2_host_scene_skipping(void);
}

namespace sly2::host {
// The sign to draw over the picture; `strength` 0 for none. From any thread.
void scene_skip_sign(float& held, float& strength);
}  // namespace sly2::host
#endif
