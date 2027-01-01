// SPDX-License-Identifier: AGPL-3.0-or-later
#include "scene_skip.h"

#include <atomic>
#include <cstdio>

#include "skip_sign.h"

namespace {

int g_raised = 0;
bool g_skipping = false;
sly2::host::SkipSign g_sign;
std::atomic<float> g_held{0.0f}, g_strength{0.0f};

}  // namespace

void sly2_host_scene_binoculars(int change) {
    g_raised = g_raised + change > 0 ? g_raised + change : 0;
    std::fprintf(stderr, "scene: binoculars %s\n", change > 0 ? "up" : "away");
}

int sly2_host_scene_skip_update(int binoculars, unsigned buttons) {
    // a world that was left with the binoculars up has no count of them any more
    if (binoculars <= 0) g_raised = 0;
    if (g_raised == 0) {
        g_skipping = false;
        g_sign = {};
        g_held = 0.0f;
        g_strength = 0.0f;
        return 0;
    }
    if (g_sign.update(buttons) && !g_skipping) {
        g_skipping = true;
        std::fprintf(stderr, "scene: skipped\n");
    }
    g_held = g_sign.held();
    g_strength = g_skipping ? 0.0f : g_sign.strength();
    return 1;
}

int sly2_host_scene_skipping() { return g_skipping; }

namespace sly2::host {
void scene_skip_sign(float& held, float& strength) {
    held = g_held;
    strength = g_strength;
}
}  // namespace sly2::host
