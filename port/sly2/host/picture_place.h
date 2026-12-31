// SPDX-License-Identifier: AGPL-3.0-or-later
// Where the game's picture goes in a window: as large as fits at the television's shape, in the middle, with black beside or above it; and how
// finely it is drawn for that place.
#pragma once

namespace sly2::host {

constexpr int kPictureShapeAcross = 4, kPictureShapeDown = 3;  // the game's 512 columns and 224 lines are shown at this shape
constexpr int kPictureColumns = 512, kPictureLines = 224;
constexpr int kLargestScale = 10;  // a display of 2160 lines

struct PicturePlace {
    int left = 0, bottom = 0, right = 0, top = 0;
};

constexpr PicturePlace place_picture(int width, int height) {
    int across = width, down = height;
    if (width * kPictureShapeDown > height * kPictureShapeAcross) across = height * kPictureShapeAcross / kPictureShapeDown;
    else down = width * kPictureShapeDown / kPictureShapeAcross;
    const int left = (width - across) / 2, bottom = (height - down) / 2;
    return {left, bottom, left + across, bottom + down};
}

// How many pixels are drawn for each of the console's, in each direction: its lines are twice as far apart as its columns.
struct PictureScale {
    int across = 1, down = 1;
    bool operator==(const PictureScale&) const = default;
};

// The smallest scale at which the picture has as many pixels as its place.
constexpr PictureScale covering_scale(const PicturePlace& place) {
    const auto times = [](int pixels, int of_the_console) {
        const int covering = (pixels + of_the_console - 1) / of_the_console;
        return covering < 1 ? 1 : covering > kLargestScale ? kLargestScale : covering;
    };
    return {times(place.right - place.left, kPictureColumns), times(place.top - place.bottom, kPictureLines)};
}

}  // namespace sly2::host
