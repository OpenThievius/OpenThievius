// SPDX-License-Identifier: AGPL-3.0-or-later
// Enters a level at once, for a test (`sly1 --level EPISODE.LEVEL`): asks the game to load it as the game's own exits do (QueueWorldLoad), a
// second after the first level is up. The level is known by its place in the game's own table (include/level_definition.h).

#include "sly1_host.h"

#include <cstdio>

#include "common.h"
#include "functions/game_progress.h"
#include "functions/world.h"
#include "functions/world_load.h"
#include "game_progress.h"
#include "level_definition.h"
#include "screen_fade.h"

namespace {
constexpr int kFramesBefore = 60;
int g_level = -1;
int g_frames = 0;
}  // namespace

extern "C" {

int sly1_host_enter_level(int episode, int level)
{
    g_level = LEVEL_ID(episode, level);
    return GetLevelFileKey(g_level) != nullptr;
}

// Called on the game's main thread, once a frame (library_services.cpp, ReadPadReport).
void sly1_host_level_entry_step(void)
{
    if (g_level < 0 || !g_currentWorld || ++g_frames < kFramesBefore || g_worldLoadRequest.queued) {
        return;
    }
    std::fprintf(stderr, "level: entering %d.%d, %s\n", LEVEL_EPISODE(g_level), LEVEL_INDEX(g_level), GetLevelName(g_level));
    QueueWorldLoad(&g_worldLoadRequest, GetLevelFileKey(g_level), OBJECT_ID_NONE, OBJECT_ID_NONE, 0);
    g_level = -1;
}

}  // extern "C"
