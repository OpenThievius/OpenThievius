/* SPDX-License-Identifier: MIT
 *
 * The interface between OpenThievius' native ports and a native mod (docs/port/MODS.md). The design follows OpenRAC's mod SDK.
 *
 * A mod is a shared library (.dylib, .so) that exports openthievius_mod_query and openthievius_mod_load. The port opens it before the
 * game runs, asks which interface it was built for, and calls load with the table of what the port offers. A mod uses nothing of the
 * port but that table: it is built against these headers alone.
 *
 * A change or removal in the table raises the major version, and a mod built for another major is refused. Additions go at the end of
 * the table and raise the minor; a mod built for a newer minor than the port's is refused.
 */
#ifndef OPENTHIEVIUS_MOD_H
#define OPENTHIEVIUS_MOD_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define OPENTHIEVIUS_MOD_API_MAJOR 1
#define OPENTHIEVIUS_MOD_API_MINOR 1

#define OPENTHIEVIUS_EXPORT __attribute__((visibility("default")))

#define OT_LOG_INFO 0
#define OT_LOG_WARNING 1
#define OT_LOG_ERROR 2

#define OT_OK 0
#define OT_E_UNKNOWN (-1)   /* no hook point of that name */
#define OT_E_SIGNATURE (-2) /* the hook point has another signature */
#define OT_E_TOO_LATE (-3)  /* hooks, callbacks and rows are taken in openthievius_mod_load only */
#define OT_E_FULL (-4)      /* no room for another row */

#define OT_OPTIONS_MOST 4

/* The bits of ot_pad.buttons: set while the button is held. */
#define OT_SELECT 0x0001u
#define OT_L3 0x0002u
#define OT_R3 0x0004u
#define OT_START 0x0008u
#define OT_UP 0x0010u
#define OT_RIGHT 0x0020u
#define OT_DOWN 0x0040u
#define OT_LEFT 0x0080u
#define OT_L2 0x0100u
#define OT_R2 0x0200u
#define OT_L1 0x0400u
#define OT_R1 0x0800u
#define OT_TRIANGLE 0x1000u
#define OT_CIRCLE 0x2000u
#define OT_CROSS 0x4000u
#define OT_SQUARE 0x8000u

/* The first controller as the game is about to read it. A mod may change the buttons and the sticks. */
typedef struct ot_pad {
    uint32_t size; /* sizeof(ot_pad) in the port */
    uint32_t buttons;
    uint8_t left_x, left_y, right_x, right_y; /* 0 left or up, 128 at rest, 255 right or down */
} ot_pad;

typedef struct ot_mod ot_mod; /* the port's handle for one loaded mod */

typedef struct ot_mod_info {
    uint32_t size; /* set by the port */
    uint32_t api_major, api_minor;
    const char *id; /* as in openthievius-mod.json */
} ot_mod_info;

typedef void (*ot_function)(void);
typedef void (*ot_pad_callback)(ot_pad *pad, void *user);

/* What ot_cutscene.kind says. */
#define OT_CUTSCENE_MOVIE 1u /* a movie of the disc */
#define OT_CUTSCENE_SCENE 2u /* a scene a script plays through the binoculars */

/* A movie or scene that is running. */
typedef struct ot_cutscene {
    uint32_t size; /* sizeof(ot_cutscene) in the port */
    uint32_t kind;
    uint32_t number;    /* another for each movie or scene, so that a mod can start afresh */
    uint32_t buttons;   /* the first controller's, as in ot_pad */
    float sign_held;    /* set by the mod: how far the ring of the port's "hold start to skip" sign is filled, 0 to 1 */
    float sign_strength; /* set by the mod: how strongly that sign shows, 0 (not at all) to 1 */
} ot_cutscene;

/* Returns non-zero to skip the rest. */
typedef int (*ot_cutscene_callback)(ot_cutscene *cutscene, void *user);
typedef void (*ot_option_callback)(int on, void *user);

typedef struct openthievius_api {
    uint32_t size;
    uint32_t api_major, api_minor;
    const char *game;    /* "sly2" */
    const char *version; /* "us" */

    void (*log)(ot_mod *mod, int level, const char *message);
    /* The mod's own folder. */
    const char *(*mod_folder)(ot_mod *mod);

    /* A setting of the manifest: the player's value, or else its default, or else `fallback` when the manifest has no such setting. */
    int (*setting_bool)(ot_mod *mod, const char *key, int fallback);
    double (*setting_number)(ot_mod *mod, const char *key, double fallback);
    const char *(*setting_string)(ot_mod *mod, const char *key, const char *fallback);

    /* Called on the game's thread each time the game reads the first controller (once a frame). */
    int (*on_pad)(ot_mod *mod, ot_pad_callback callback, void *user);

    /* Takes a hook point (openthievius/<game>.h): `replacement` runs where the game would call the function, and `original` gets what
     * to call to go on. Several mods chain: the one loaded last runs first. */
    int (*hook)(ot_mod *mod, const char *name, const char *signature, ot_function replacement, ot_function *original);

    /* Experimental: the address of a global or function of the program by its decompilation name, or NULL. Names and layouts follow
     * the decompilation and the host, and may change in any release. */
    void *(*symbol)(ot_mod *mod, const char *name);

    /* Since 1.1. */

    /* A row "label: Off" or "label: On" on the game's Options page, starting at `on`. `changed` is called on the game's thread when the
     * player changes it; the mod keeps the choice, if it is to last. The page has room for OT_OPTIONS_MOST rows of mods. */
    int (*add_option)(ot_mod *mod, const char *label, int on, ot_option_callback changed, void *user);
    /* Turns the camera's left and right the other way round. Any time. */
    void (*set_camera_reversed)(ot_mod *mod, int reversed);
    /* Called on the game's thread once a tick while a movie or a scripted scene runs. While a mod has one, Start does not open the pause
     * menu during a scene. */
    int (*on_cutscene)(ot_mod *mod, ot_cutscene_callback callback, void *user);
} openthievius_api;

/* The two functions a mod exports. load returns 0 when the mod is loaded; anything else undoes its hooks and callbacks. */
OPENTHIEVIUS_EXPORT void openthievius_mod_query(ot_mod_info *info);
OPENTHIEVIUS_EXPORT int openthievius_mod_load(const openthievius_api *api, ot_mod *mod);

#ifdef __cplusplus
}
#endif

#endif
