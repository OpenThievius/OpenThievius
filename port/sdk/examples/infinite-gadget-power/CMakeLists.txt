# SPDX-License-Identifier: AGPL-3.0-or-later
cmake_minimum_required(VERSION 3.20)
project(infinite_gadget_power C)
find_package(OpenThieviusMod REQUIRED CONFIG PATHS "${CMAKE_CURRENT_SOURCE_DIR}/../../cmake" NO_DEFAULT_PATH)
openthievius_add_mod(infinite_gadget_power MANIFEST openthievius-mod.json SOURCES mod.c)
