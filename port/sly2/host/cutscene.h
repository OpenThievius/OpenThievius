// SPDX-License-Identifier: AGPL-3.0-or-later
// What the port asks about a running movie or scripted scene: whether to end it, and what to show of the sign that tells of it. The mods
// answers itself for the skips that are on (settings.h), and asks the mods (mods.h).
#pragma once

namespace sly2::host {

struct CutsceneAnswer {
    bool skip = false;
    float held = 0.0f, strength = 0.0f;  // of the sign (movie_picture.h)
};

// `kind` is OT_CUTSCENE_* of openthievius/mod.h, `number` another for each movie or scene, `buttons` the controller's as in ot_pad.
using CutsceneJudge = CutsceneAnswer (*)(unsigned kind, unsigned number, unsigned buttons);

void set_cutscene_judge(CutsceneJudge judge);  // the mods'; null for none
void set_port_skips(bool movies, bool scenes);  // the port's own; off until said
bool cutscenes_are_judged();
CutsceneAnswer judge_cutscene(unsigned kind, unsigned number, unsigned game_buttons);  // the game's bits: their two bytes are swapped

}  // namespace sly2::host
