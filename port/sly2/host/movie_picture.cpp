// SPDX-License-Identifier: AGPL-3.0-or-later
// What is done to a movie's picture before the game uploads it: see movie_picture.h.

#include "movie_picture.h"

#include <algorithm>
#include <cmath>
#include <cstring>

namespace sly2::host {

namespace {

constexpr int kMacroblock = 16;
constexpr std::uint32_t kOpaque = 0x80000000u;

std::uint32_t clamp_byte(int value) { return static_cast<std::uint32_t>(std::clamp(value, 0, 255)); }

struct Point { float x, y; };

float distance_to_segment(Point point, Point start, Point end) {
    const float across = end.x - start.x, down = end.y - start.y;
    const float length = across * across + down * down;
    const float along = length > 0 ? std::clamp(((point.x - start.x) * across + (point.y - start.y) * down) / length, 0.0f, 1.0f) : 0.0f;
    return std::hypot(point.x - start.x - along * across, point.y - start.y - along * down);
}

// Letters as strokes on a grid of 4 by 6: each point is two digits, across and down; a comma lifts the pen.
const char* strokes(char letter) {
    switch (letter) {
        case 'A': return "062046,1434";
        case 'D': return "00062635312000";
        case 'H': return "0006,4046,0343";
        case 'I': return "2026";
        case 'K': return "0006,4003,1346";
        case 'L': return "000646";
        case 'O': return "103041453616050110";
        case 'P': return "06003041423303";
        case 'R': return "06003041423303,2346";
        case 'S': return "413010010213334445361605";
        case 'T': return "0040,2026";
        default: return "";
    }
}

}  // namespace

void convert_colours(const VideoPicture& picture, MoviePixels& out) {
    out.width = (picture.width + kMacroblock - 1) / kMacroblock * kMacroblock;
    out.height = (picture.height + kMacroblock - 1) / kMacroblock * kMacroblock;
    out.pixels.resize(static_cast<std::size_t>(out.width) * out.height);
    const int colour_stride = picture.stride / 2;
    for (int row = 0; row < out.height; ++row) {
        const std::uint8_t* luma = picture.luma.data() + static_cast<std::size_t>(row) * picture.stride;
        const std::uint8_t* blue = picture.blue.data() + static_cast<std::size_t>(row / 2) * colour_stride;
        const std::uint8_t* red = picture.red.data() + static_cast<std::size_t>(row / 2) * colour_stride;
        std::uint32_t* pixels = out.pixels.data() + static_cast<std::size_t>(row) * out.width;
        // ITU-R BT.601 with the video range, in 256ths
        for (int column = 0; column < out.width; ++column) {
            const int light = 298 * (luma[column] - 16) + 128, from_blue = blue[column / 2] - 128, from_red = red[column / 2] - 128;
            pixels[column] = clamp_byte((light + 409 * from_red) >> 8) | clamp_byte((light - 100 * from_blue - 208 * from_red) >> 8) << 8 |
                             clamp_byte((light + 516 * from_blue) >> 8) << 16 | kOpaque;
        }
    }
}

void cover_left_edge(MoviePixels& out) {
    constexpr int kSpoiled = 2;
    if (out.width <= kSpoiled) return;
    for (int row = 0; row < out.height; ++row) {
        std::uint32_t* pixels = out.pixels.data() + static_cast<std::size_t>(row) * out.width;
        std::fill(pixels, pixels + kSpoiled, pixels[kSpoiled]);
    }
}

void draw_skip_sign(MoviePixels& out, float held, float strength) {
    // for a picture of 640 by 480, whose edges a television hides: well inside
    constexpr float kLetterScale = 2.0f, kLetterStep = 6.4f * kLetterScale, kPenRadius = 1.15f, kPanelRadius = 26.0f, kRingRadius = 18.0f, kRingWidth = 2.6f;
    constexpr float kRightEdge = 40.0f, kBottomEdge = 40.0f, kPi = 3.14159265f;
    static const char text[] = "HOLD START TO SKIP";
    constexpr int kLetters = static_cast<int>(sizeof text) - 1;
    struct Colour { float red, green, blue; };
    constexpr Colour kWhite{255, 255, 255}, kTrack{110, 120, 135}, kBlue{70, 170, 255};
    const Point centre{static_cast<float>(out.width) - kRightEdge - kPanelRadius, static_cast<float>(out.height) - kBottomEdge - kPanelRadius};
    const Point text_start{centre.x - kPanelRadius - kLetters * kLetterStep + 4.0f, centre.y - 3.0f * kLetterScale};
    const float panel_left = text_start.x + 4.0f;
    held = std::clamp(held, 0.0f, 1.0f);
    const int left = std::max(0, static_cast<int>(panel_left - kPanelRadius) - 1), right = std::min(out.width, static_cast<int>(centre.x + kPanelRadius) + 2);
    const int top = std::max(0, static_cast<int>(centre.y - kPanelRadius) - 1), bottom = std::min(out.height, static_cast<int>(centre.y + kPanelRadius) + 2);
    for (int row = top; row < bottom; ++row) {
        for (int column = left; column < right; ++column) {
            const Point point{static_cast<float>(column) + 0.5f, static_cast<float>(row) + 0.5f};
            std::uint32_t& pixel = out.pixels[static_cast<std::size_t>(row) * out.width + column];
            float colours[3] = {static_cast<float>(pixel & 0xFF), static_cast<float>(pixel >> 8 & 0xFF), static_cast<float>(pixel >> 16 & 0xFF)};
            // `distance` to the edge of a shape, negative inside: the edge takes one pixel
            const auto paint = [&](float distance, Colour colour, float opacity) {
                const float cover = std::clamp(0.5f - distance, 0.0f, 1.0f) * opacity * strength;
                colours[0] += (colour.red - colours[0]) * cover;
                colours[1] += (colour.green - colours[1]) * cover;
                colours[2] += (colour.blue - colours[2]) * cover;
            };
            paint(distance_to_segment(point, {panel_left, centre.y}, centre) - kPanelRadius, {0, 0, 0}, 0.65f);
            const float across = point.x - centre.x, down = point.y - centre.y, ring = std::fabs(std::hypot(across, down) - kRingRadius) - kRingWidth;
            paint(ring, kTrack, 0.8f);
            const float turn = std::atan2(across, -down) / (2 * kPi);  // from the top, clockwise
            if ((turn < 0 ? turn + 1 : turn) < held) paint(ring, kBlue, 1.0f);
            // the Start button's sign, a triangle that points to the right
            paint(std::max(-4.5f - across, 0.5f * across + 0.866f * std::fabs(down) - 4.0f), kWhite, 1.0f);
            if (point.x > centre.x - kPanelRadius || std::fabs(down) > 3.0f * kLetterScale + 3.0f) {
                // no letters here
            } else if (const int letter = static_cast<int>((point.x - text_start.x + 2.0f) / kLetterStep); point.x + 2.0f >= text_start.x && letter < kLetters) {
                float nearest = 100.0f;
                const char* pen = strokes(text[letter]);
                Point before{};
                for (bool lifted = true; *pen != 0;) {
                    if (*pen == ',') {
                        lifted = true;
                        ++pen;
                        continue;
                    }
                    const Point next{text_start.x + static_cast<float>(letter) * kLetterStep + static_cast<float>(pen[0] - '0') * kLetterScale,
                                     text_start.y + static_cast<float>(pen[1] - '0') * kLetterScale};
                    if (!lifted) nearest = std::min(nearest, distance_to_segment(point, before, next));
                    before = next;
                    lifted = false;
                    pen += 2;
                }
                paint(nearest - kPenRadius, kWhite, 1.0f);
            }
            pixel = clamp_byte(static_cast<int>(colours[0] + 0.5f)) | clamp_byte(static_cast<int>(colours[1] + 0.5f)) << 8 |
                    clamp_byte(static_cast<int>(colours[2] + 0.5f)) << 16 | kOpaque;
        }
    }
}

void write_macroblocks(const MoviePixels& picture, std::uint8_t* out) {
    for (int column = 0; column < picture.width; column += kMacroblock) {
        for (int row = 0; row < picture.height; ++row, out += kMacroblock * sizeof(std::uint32_t)) {
            std::memcpy(out, &picture.pixels[static_cast<std::size_t>(row) * picture.width + column], kMacroblock * sizeof(std::uint32_t));
        }
    }
}

}  // namespace sly2::host
