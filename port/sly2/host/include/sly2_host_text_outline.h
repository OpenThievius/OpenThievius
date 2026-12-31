// SPDX-License-Identifier: AGPL-3.0-or-later
// The outline of the pause menu's title. The menu's movie puts the same black text at seven places around the red one, four units apart: at the
// console's 224 lines that is a border, drawn finer it is a row of bumps. The text is drawn at the places between two of them too.
#pragma once

extern "C" {

struct OUTLINETEXT {
    const void *movie;  // the movie the text is in
    int kind, id;       // which text it is (TEXTCHARACTER)
    float time;         // of the frame
    float xx, xy, yx, yy, x, y;  // the text's transform
    float height;       // of a line
};

enum { OUTLINE_PLACES = 64 };

// For a black text that is about to be drawn: how many times more, and where, for the outline to be closed towards its copies before it in this
// frame. `places` takes x and y for each.
int sly2_host_outline_places(const struct OUTLINETEXT *text, float (*places)[2]);
}
