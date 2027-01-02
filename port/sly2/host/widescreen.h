// SPDX-License-Identifier: AGPL-3.0-or-later
// What a picture wider than the television's asks of the game: a wider view from the camera, and a 2D picture that keeps its shape.
#pragma once

namespace sly2::host {

constexpr float kScreenAcross = 640.0f;  // the columns the game lays its 2D picture out in

// The 2D picture is moved by whole movies (the game's blots), so that what belongs together stays together. A movie whose pieces all
// stand in the left or in the right third of the screen keeps to that side (the corners of the HUD); any other keeps the television's
// shape in the middle.
struct HudSpread {
    float left = kScreenAcross, right = 0.0f;

    constexpr void add(float at) {
        left = at < left ? at : left;
        right = at > right ? at : right;
    }
    constexpr float anchor() const {
        if (right < kScreenAcross / 3) return 0.0f;
        return left > kScreenAcross * 2 / 3 ? kScreenAcross : kScreenAcross / 2;
    }
};

// where a piece that stands `at` goes in a picture `wider` times the television's; it is narrowed by as much
constexpr float hud_place(float at, float anchor, float wider) { return anchor + (at - anchor) / wider; }

// The binocucom's frame (its object id): drawn over the whole of a wider picture, where its bars would otherwise end short of it.
constexpr int kStretchedMovie = 863;
// The movie with the black bars of a scene: its shapes are drawn over the whole picture too, its words keep theirs.
constexpr int kBarsMovie = 883;
constexpr int kTextPiece = 3;  // MOVIE_CHARACTER_TEXT

void set_picture_wider(float wider);  // by the window, from the shape it shows the picture at
float picture_wider_now();

// a video is made for the television: while one plays, the picture has that shape, with black at its sides
void set_video_playing(bool playing);
bool video_playing();

// the pause menu is drawn on the television's shape: while it is up, what a wider picture shows beside that is black
bool pause_menu_up();

}  // namespace sly2::host
