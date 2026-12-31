/* SPDX-License-Identifier: AGPL-3.0-or-later
 * Gadgets take no gadget power: a hook that replaces the game's function and never calls it. */
#include <openthievius/mod.h>
#include <openthievius/sly2.h>

static ot_function original;

static void spend_nothing(void *character, int32_t gadget) {
    (void)character;
    (void)gadget;
}

void openthievius_mod_query(ot_mod_info *info) {
    info->api_major = OPENTHIEVIUS_MOD_API_MAJOR;
    info->api_minor = OPENTHIEVIUS_MOD_API_MINOR;
    info->id = OT_MOD_ID;
}

int openthievius_mod_load(const openthievius_api *api, ot_mod *mod) {
    return api->hook(mod, OT_SLY2_JT_SPEND_GADGET_POWER, (ot_function)spend_nothing, &original);
}
