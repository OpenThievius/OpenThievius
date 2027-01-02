// SPDX-License-Identifier: AGPL-3.0-or-later
#include "cutscene.h"

#include <algorithm>

#include "skip_sign.h"

namespace sly2::host {
namespace {
CutsceneJudge g_judge = nullptr;
bool g_movies = false, g_scenes = false;
SkipSign g_movie_sign, g_scene_sign;  // movies and scenes are each counted from one
}

void set_cutscene_judge(CutsceneJudge judge) { g_judge = judge; }
void set_port_skips(bool movies, bool scenes) {
    g_movies = movies;
    g_scenes = scenes;
}
bool cutscenes_are_judged() { return g_judge != nullptr || g_scenes; }

CutsceneAnswer judge_cutscene(unsigned kind, unsigned number, unsigned game_buttons) {
    const unsigned buttons = (game_buttons << 8 | game_buttons >> 8) & 0xFFFFu;
    CutsceneAnswer answer = g_judge == nullptr ? CutsceneAnswer{} : g_judge(kind, number, buttons);
    if (kind == OT_CUTSCENE_MOVIE ? g_movies : g_scenes) {
        SkipSign &sign = kind == OT_CUTSCENE_MOVIE ? g_movie_sign : g_scene_sign;
        answer.skip |= sign.update(number, buttons);
        answer.held = std::max(answer.held, sign.held());
        answer.strength = std::max(answer.strength, sign.strength());
    }
    return answer;
}

}  // namespace sly2::host
