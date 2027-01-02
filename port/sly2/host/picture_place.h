// SPDX-License-Identifier: AGPL-3.0-or-later
// Where the game's picture goes in a window: as large as fits at its shape, in the middle, with black beside or above it; and how
// finely it is drawn for that place.
#pragma once

namespace sly2::host {

struct PictureShape {
    int across = 4, down = 3;
};
constexpr PictureShape kTelevision{4, 3};   // the game's 512 columns and 224 lines are shown at this shape
constexpr PictureShape kWidescreen{16, 9};  // the same columns and lines, with a wider view drawn into them
constexpr PictureShape kWidest{64, 27};  // a display wider than this has black at its sides
// the shape of a widescreen picture in a display of this size: the display's own, from the television's to the widest
constexpr PictureShape display_shape(int width, int height) {
    if (width * kTelevision.down <= height * kTelevision.across) return kTelevision;
    if (width * kWidest.down >= height * kWidest.across) return kWidest;
    return {width, height};
}
// how much wider than the television's a picture of `shape` is: the camera's view is widened by this
constexpr float picture_wider(const PictureShape& shape) {
    return static_cast<float>(shape.across * kTelevision.down) / static_cast<float>(shape.down * kTelevision.across);
}
constexpr int kPictureColumns = 512, kPictureLines = 224;
constexpr int kLargestScale = 10;  // a display of 2160 lines

struct PicturePlace {
    int left = 0, bottom = 0, right = 0, top = 0;
};

constexpr PicturePlace place_picture(int width, int height, const PictureShape& shape = kTelevision) {
    int across = width, down = height;
    if (width * shape.down > height * shape.across) across = height * shape.across / shape.down;
    else down = width * shape.down / shape.across;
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
