// SPDX-License-Identifier: AGPL-3.0-or-later
#include "options_menu.h"

#include "mods.h"
#include "openthievius/mod.h"

extern "C" {
void CycleOptionItem(PAUSEITEM *item);
void RefreshOptionItem(PAUSEITEM *item);

static int row_of(int kind) {
    const int row = (kind - HOSTOPTION_First) / 2;
    return kind >= HOSTOPTION_First && row < sly2::host::mod_option_count() ? row : -1;
}

PAUSEITEM *sly2_host_options_page(PAUSEITEM *items, int *count) {
    constexpr int kGameRows = 11;  // the game's list of the page (OpenOptionsMenu), which has no room for more
    static PAUSEITEM page[kGameRows + OT_OPTIONS_MOST];
    static s32 kinds[OT_OPTIONS_MOST][2];
    const int rows = sly2::host::mod_option_count();
    if (rows == 0) return items;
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
    item->kind = HOSTOPTION_First + 2 * row + sly2::host::mod_option_chosen(row);
    return 1;
}

int sly2_host_apply_option(PAUSEITEM *item) {
    const int row = row_of(item->kind);
    if (row < 0) return 0;
    sly2::host::choose_mod_option(row, (item->kind - HOSTOPTION_First) % 2 != 0);
    return 1;
}

const char *sly2_host_option_text(int kind) {
    const int row = row_of(kind);
    return row < 0 ? nullptr : sly2::host::mod_option_text(row, (kind - HOSTOPTION_First) % 2 != 0);
}

float sly2_host_camera_pan_sign(void) { return sly2::host::mod_camera_pan_sign(); }
}
