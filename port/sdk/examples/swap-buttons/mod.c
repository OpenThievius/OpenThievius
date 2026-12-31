/* SPDX-License-Identifier: AGPL-3.0-or-later
 * Swaps cross and circle: a pad callback and a setting. */
#include <openthievius/mod.h>

static void swap(ot_pad *pad, void *user) {
    (void)user;
    const uint32_t cross = pad->buttons & OT_CROSS, circle = pad->buttons & OT_CIRCLE;
    pad->buttons &= ~(OT_CROSS | OT_CIRCLE);
    pad->buttons |= (cross ? OT_CIRCLE : 0) | (circle ? OT_CROSS : 0);
}

void openthievius_mod_query(ot_mod_info *info) {
    info->api_major = OPENTHIEVIUS_MOD_API_MAJOR;
    info->api_minor = OPENTHIEVIUS_MOD_API_MINOR;
    info->id = OT_MOD_ID;
}

int openthievius_mod_load(const openthievius_api *api, ot_mod *mod) {
    if (!api->setting_bool(mod, "swap", 1)) return 0;
    return api->on_pad(mod, swap, 0);
}
