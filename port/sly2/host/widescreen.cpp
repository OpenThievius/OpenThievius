// SPDX-License-Identifier: AGPL-3.0-or-later
#include "widescreen.h"

#include <atomic>
#include <cstring>

namespace {
std::atomic<float> g_wider{1.0f};  // set by the window's thread, read by the game's
std::atomic<bool> g_changed{false};
std::atomic<bool> g_video{false};
std::atomic<bool> g_paused{false};
// the movie being drawn, on the game's thread
sly2::host::HudSpread g_spread;
bool g_stretched = false;
bool g_bars = false;
// the place the text being drawn is narrowed about, while one is
float g_text_at = 0.0f;
bool g_text = false;
}  // namespace

namespace sly2::host {
void set_picture_wider(float wider) {
    if (g_wider.exchange(wider) != wider) g_changed = true;
}
float picture_wider_now() { return g_wider; }
void set_video_playing(bool playing) { g_video = playing; }
bool video_playing() { return g_video; }
bool pause_menu_up() { return g_paused; }
}  // namespace sly2::host

extern "C" {
// for the game's units (port/sly2/edits)
float sly2_host_picture_wider(void) { return g_wider; }

void sly2_host_pause_menu(int up) { g_paused = up != 0; }

int sly2_host_take_picture_change(void) { return g_changed.exchange(false); }

// Before a movie is drawn: its object id, then where each of its pieces stands across.
void sly2_host_hud_movie(int oid) {
    g_spread = {};
    g_stretched = oid == sly2::host::kStretchedMovie;
    g_bars = oid == sly2::host::kBarsMovie;
}

void sly2_host_hud_piece(float at) { g_spread.add(at); }

// A 2D transform of the movie (a b c d e f, and two words it pads with: x = a*u + c*v + e) as it goes into the picture. The copy
// is good until the next call.
const float *sly2_host_hud_transform(const float *transform, int type) {
    const float wider = g_wider;
    if (wider == 1.0f || g_stretched || (g_bars && type != sly2::host::kTextPiece)) return transform;
    alignas(16) static float moved[8];
    std::memcpy(moved, transform, sizeof moved);
    moved[0] /= wider;
    moved[2] /= wider;
    moved[4] = sly2::host::hud_place(moved[4], g_spread.anchor(), wider);
    return moved;
}

void sly2_host_text_begin(float at) {
    g_text_at = at;
    g_text = true;
}

void sly2_host_text_end(void) { g_text = false; }
}

// declared by a unit of the game's without C linkage's braces around it (port/sly2/edits/font@DrawFontGlyph.cpp.edit)
extern "C" float sly2_host_text_across(float x) {
    const float wider = g_wider;
    return g_text && wider != 1.0f ? sly2::host::hud_place(x, g_text_at, wider) : x;
}
