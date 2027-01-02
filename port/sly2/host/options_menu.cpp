// SPDX-License-Identifier: AGPL-3.0-or-later
#include "options_menu.h"

#include "mods.h"
#include "openthievius/mod.h"
#include "picture_place.h"
#include "settings.h"

extern "C" {
void CycleOptionItem(PAUSEITEM *item);
void RefreshOptionItem(PAUSEITEM *item);

// The port's row, the camera's, comes first; the mods' follow.
static constexpr int kPortRows = 1;

static int row_count() { return kPortRows + sly2::host::mod_option_count(); }

static int row_of(int kind) {
    const int row = (kind - HOSTOPTION_First) / 2;
    return kind >= HOSTOPTION_First && row < row_count() ? row : -1;
}

PAUSEITEM *sly2_host_options_page(PAUSEITEM *items, int *count) {
    constexpr int kGameRows = 11;  // the game's list of the page (OpenOptionsMenu), which has no room for more
    static PAUSEITEM page[kGameRows + kPortRows + OT_OPTIONS_MOST];
    static s32 kinds[kPortRows + OT_OPTIONS_MOST][2];
    const int rows = row_count();
    for (int index = 0; index < *count; ++index) page[index] = items[index];
    for (int row = 0; row < rows; ++row) {
        kinds[row][0] = HOSTOPTION_First + 2 * row;
        kinds[row][1] = HOSTOPTION_First + 2 * row + 1;
        PAUSEITEM item{};
        item.kind = kinds[row][0];
        item.pfnActivate = CycleOptionItem;
        item.citemSub = 2;
        item.aitemSub = reinterpret_cast<PAUSEITEM *>(kinds[row]);  // CycleOptionItem reads a list of kinds here
        item.pfnEnter = RefreshOptionItem;
        page[(*count)++] = item;
    }
    return page;
}

int sly2_host_refresh_option(PAUSEITEM *item) {
    const int row = row_of(item->kind);
    if (row < 0) return 0;
    const bool on = row < kPortRows ? sly2::host::settings().camera_reversed : sly2::host::mod_option_chosen(row - kPortRows);
    item->kind = HOSTOPTION_First + 2 * row + on;
    return 1;
}

int sly2_host_apply_option(PAUSEITEM *item) {
    const int row = row_of(item->kind);
    if (row < 0) return 0;
    const bool on = (item->kind - HOSTOPTION_First) % 2 != 0;
    if (row < kPortRows) {
        sly2::host::settings().camera_reversed = on;
        sly2::host::store_settings();
    } else {
        sly2::host::choose_mod_option(row - kPortRows, on);
    }
    return 1;
}

const char *sly2_host_option_text(int kind) {
    const int row = row_of(kind);
    if (row < 0) return nullptr;
    const bool on = (kind - HOSTOPTION_First) % 2 != 0;
    if (row < kPortRows) return on ? "Invert Camera Left/Right: On" : "Invert Camera Left/Right: Off";
    return sly2::host::mod_option_text(row - kPortRows, on);
}

float sly2_host_picture_wider(void) {
    return sly2::host::settings().widescreen ? sly2::host::picture_wider(sly2::host::kWidescreen) : 1.0f;
}

float sly2_host_camera_pan_sign(void) { return (sly2::host::settings().camera_reversed ? -1.0f : 1.0f) * sly2::host::mod_camera_pan_sign(); }
}
