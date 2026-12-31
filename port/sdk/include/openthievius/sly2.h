/* SPDX-License-Identifier: AGPL-3.0-or-later
 *
 * Sly 2's hook points: a name, a signature and the C type of each (port/sly2/hooks.tsv). Pointers are the game's objects: their
 * layouts are the decompilation's, and experimental.
 */
#ifndef OPENTHIEVIUS_SLY2_H
#define OPENTHIEVIUS_SLY2_H

#include <stdint.h>

/* The player character's update, once a frame: (character, seconds). */
#define OT_SLY2_JT_UPDATE "sly2.jt.update", "void(ptr,f32)"
typedef void (*ot_sly2_jt_update)(void *character, float seconds);

/* A gadget takes its share of the gadget power: (character, gadget). */
#define OT_SLY2_JT_SPEND_GADGET_POWER "sly2.jt.spend_gadget_power", "void(ptr,i32)"
typedef void (*ot_sly2_jt_spend_gadget_power)(void *character, int32_t gadget);

/* The game sets the number of coins: (game, coins). */
#define OT_SLY2_GAME_SET_COINS "sly2.game.set_coins", "void(ptr,i32)"
typedef void (*ot_sly2_game_set_coins)(void *game, int32_t coins);

/* Whether a gadget is owned: (gadget) -> 0 or 1. */
#define OT_SLY2_GAME_GADGET_ACQUIRED "sly2.game.gadget_acquired", "i32(i32)"
typedef int32_t (*ot_sly2_game_gadget_acquired)(int32_t gadget);

/* A clock's rate changes: (clock, which, rate). */
#define OT_SLY2_CLOCK_SET_RATE "sly2.clock.set_rate", "void(ptr,i32,f32)"
typedef void (*ot_sly2_clock_set_rate)(void *clock, int32_t which, float rate);

#endif
