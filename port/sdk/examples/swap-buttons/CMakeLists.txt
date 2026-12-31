# SPDX-License-Identifier: AGPL-3.0-or-later
cmake_minimum_required(VERSION 3.20)
project(swap_buttons C)
find_package(OpenThieviusMod REQUIRED CONFIG PATHS "${CMAKE_CURRENT_SOURCE_DIR}/../../cmake" NO_DEFAULT_PATH)
openthievius_add_mod(swap_buttons MANIFEST openthievius-mod.json SOURCES mod.c)
