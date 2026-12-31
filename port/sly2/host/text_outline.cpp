// SPDX-License-Identifier: AGPL-3.0-or-later
#include "sly2_host_text_outline.h"

#include <algorithm>
#include <cmath>
#include <vector>

namespace {

constexpr float kStep = 1.0f;          // of the 640 units across: less than two pixels of a Steam Deck
constexpr float kFarthest = 0.25f;     // of a line's height: copies farther apart are not an outline
constexpr float kSamePlace = 0.05f;
constexpr std::size_t kMostCopies = 16;

struct Outline {
    OUTLINETEXT text{};
    std::vector<OUTLINETEXT> copies;
} g_outline;

bool same_text(const OUTLINETEXT &one, const OUTLINETEXT &other) {
    return one.movie == other.movie && one.kind == other.kind && one.id == other.id && one.time == other.time && one.xx == other.xx && one.xy == other.xy &&
           one.yx == other.yx && one.yy == other.yy && one.height == other.height;
}

bool near(float one, float other) { return std::fabs(one - other) < kSamePlace; }

bool between(float value, float one, float other) { return value > std::min(one, other) + kSamePlace && value < std::max(one, other) - kSamePlace; }

}  // namespace

int sly2_host_outline_places(const OUTLINETEXT *text, float (*places)[2]) {
    auto &copies = g_outline.copies;
    const auto here = [&](const OUTLINETEXT &copy) { return near(copy.x, text->x) && near(copy.y, text->y); };
    if (!same_text(g_outline.text, *text) || copies.size() == kMostCopies || std::any_of(copies.begin(), copies.end(), here)) copies.clear();
    g_outline.text = *text;
    const float farthest = kFarthest * text->height * std::fabs(text->yy);
    int count = 0;
    for (const OUTLINETEXT &copy : copies) {
        const float across = copy.x - text->x, down = copy.y - text->y, distance = std::fabs(across) + std::fabs(down);
        const bool in_a_row = near(copy.y, text->y), in_a_column = near(copy.x, text->x);
        if ((!in_a_row && !in_a_column) || distance > farthest) continue;
        const bool interrupted = std::any_of(copies.begin(), copies.end(), [&](const OUTLINETEXT &other) {
            return in_a_row ? near(other.y, text->y) && between(other.x, copy.x, text->x) : near(other.x, text->x) && between(other.y, copy.y, text->y);
        });
        if (interrupted) continue;
        const int steps = static_cast<int>(std::ceil(distance / kStep));
        for (int step = 1; step < steps && count < OUTLINE_PLACES; ++step, ++count) {
            const float part = static_cast<float>(step) / static_cast<float>(steps);
            places[count][0] = text->x + across * part;
            places[count][1] = text->y + down * part;
        }
    }
    copies.push_back(*text);
    return count;
}
