// SPDX-License-Identifier: AGPL-3.0-or-later
// From a decoded picture to the one the game uploads: colours, the sign for skipping a movie, and the order of the console's picture decoder.
#ifndef SLY2_HOST_MOVIE_PICTURE_H
#define SLY2_HOST_MOVIE_PICTURE_H

#include <cstdint>
#include <vector>

#include "mpeg2_decoder.h"

namespace sly2::host {

struct MoviePixels {
    int width = 0, height = 0;           // whole macroblocks
    std::vector<std::uint32_t> pixels;   // red in the lowest byte; the alpha is the console's 0x80
};

void convert_colours(const VideoPicture& picture, MoviePixels& out);

// Many movies of the disc have a line of light grey in their first column, which spoils the second. A television does not show its edge; a window
// does. Both columns take the pixels of the third.
void cover_left_edge(MoviePixels& out);

// "HOLD START TO SKIP" beside the sign of the Start button, whose ring fills as `held` goes from 0 to 1. `strength` fades all of it, 0 to 1.
void draw_skip_sign(MoviePixels& out, float held, float strength);

// Macroblocks of 16 by 16 pixels, column after column, as the picture decoder writes them and UploadMovieFrame reads them.
void write_macroblocks(const MoviePixels& picture, std::uint8_t* out);

}  // namespace sly2::host
#endif
