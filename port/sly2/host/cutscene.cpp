// SPDX-License-Identifier: AGPL-3.0-or-later
#include "cutscene.h"

namespace sly2::host {
namespace {
CutsceneJudge g_judge = nullptr;
}

void set_cutscene_judge(CutsceneJudge judge) { g_judge = judge; }
bool cutscenes_are_judged() { return g_judge != nullptr; }

CutsceneAnswer judge_cutscene(unsigned kind, unsigned number, unsigned game_buttons) {
    if (g_judge == nullptr) return {};
    return g_judge(kind, number, (game_buttons << 8 | game_buttons >> 8) & 0xFFFFu);
}

}  // namespace sly2::host
