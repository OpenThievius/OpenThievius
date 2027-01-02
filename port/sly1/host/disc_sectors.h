// SPDX-License-Identifier: AGPL-3.0-or-later
// The disc's sectors as the sound driver reads them (sound_driver.cpp), from the image the disc services opened.
#pragma once

#include <cstdint>

#include "../../sly2/host/cd_services.h"

namespace sly1_host {

inline bool ReadSectors(std::uint32_t first, std::uint32_t count, void *buffer) { return sly2_host_cd_read_sectors(first, count, buffer) != 0; }

}  // namespace sly1_host
