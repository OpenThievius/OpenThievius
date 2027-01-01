// SPDX-License-Identifier: AGPL-3.0-or-later
// Saves without a memory card (memory_card_files.cpp): the folder that stands for the card.
#ifndef SLY1_HOST_MEMORY_CARD_FILES_H
#define SLY1_HOST_MEMORY_CARD_FILES_H

#include <string>

namespace sly1_host {

// The folder the game's card files go in ("save" in the working folder unless set).
void SetSaveFolder(const std::string& path);
// A save file (0x1A00 bytes) put in slot 1 to 3, the one there backed up first (memory_card_files.cpp).
bool InstallSave(int slot, const unsigned char* data, std::size_t size);

}  // namespace sly1_host

#endif
