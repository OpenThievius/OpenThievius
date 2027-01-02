// SPDX-License-Identifier: AGPL-3.0-or-later
// Fills the globals of disc_data.h from the boot executable of the player's disc.

#include "disc_data.h"

#include <cstring>
#include <vector>

#include "cd_services.h"

namespace {

constexpr const char* kBootExecutable = "SCUS_973.16;1";  // the version whose addresses sly2-decomp names
constexpr uint32_t kSectorSize = 2048;
constexpr uint32_t kProgramHeaderSize = 32;
constexpr uint32_t kSegmentLoad = 1;
constexpr uint32_t kImageFirst = 0x100000, kImageEnd = 0x4F0000;  // what a word that is an address of the executable lies in

uint32_t Word(const uint8_t* bytes) {
    uint32_t value;
    std::memcpy(&value, bytes, sizeof value);
    return value;
}

bool HoldsAddress(const uint8_t* bytes, uint32_t size) {
    for (uint32_t offset = 0; offset + 4 <= size; offset += 4) {
        const uint32_t value = Word(bytes + offset);
        if (value >= kImageFirst && value < kImageEnd && value % 4 == 0) return true;
    }
    return false;
}

// the file bytes of [address, address + size), or null when a loaded segment's file part does not hold them all
const uint8_t* FileBytes(const uint8_t* elf, uint32_t elf_size, uint32_t address, uint32_t size) {
    const uint32_t headers = Word(elf + 28);
    uint16_t count;
    std::memcpy(&count, elf + 44, sizeof count);
    for (uint32_t index = 0; index < count; ++index) {
        const uint64_t header = uint64_t{headers} + index * kProgramHeaderSize;
        if (header + kProgramHeaderSize > elf_size) return nullptr;
        const uint32_t type = Word(elf + header), offset = Word(elf + header + 4), start = Word(elf + header + 8), length = Word(elf + header + 16);
        if (type != kSegmentLoad || address < start || uint64_t{address} + size > uint64_t{start} + length) continue;
        const uint64_t from = uint64_t{offset} + (address - start);
        return from + size <= elf_size ? elf + from : nullptr;
    }
    return nullptr;
}

int32_t SignedImmediate(uint32_t instruction) { return static_cast<int16_t>(instruction & 0xFFFF); }

// The bytes that straight-line startup code stores in [address, address + size), each a constant: follows the constants through the
// registers (lui, addiu, ori) up to the store of the last byte. False when a byte is not stored, or is not a constant.
bool BytesStoredByCode(const uint8_t* code, uint32_t code_size, uint32_t address, uint32_t size, std::vector<uint8_t>& stored) {
    constexpr uint32_t kBranchEqual = 4, kBranchNotEqual = 5, kAddImmediate = 9, kOrImmediate = 13, kLoadUpper = 15, kStoreQuad = 31, kStoreByte = 40,
                       kStoreWord = 43, kStoreDouble = 63, kCall = 3;
    uint32_t values[32] = {};
    bool known[32] = {true};  // register 0 is always 0
    std::vector<bool> written(size);
    stored.assign(size, 0);
    uint32_t left = size;
    uint32_t end = code_size;
    for (uint32_t offset = 0; offset + 4 <= end && left != 0; offset += 4) {
        const uint32_t instruction = Word(code + offset);
        const uint32_t operation = instruction >> 26, source = instruction >> 21 & 31, target = instruction >> 16 & 31;
        if (operation == kBranchEqual || operation == kBranchNotEqual || operation == kStoreQuad || operation == kStoreWord || operation == kStoreDouble) continue;
        if (operation == kStoreByte) {
            const uint32_t at = values[source] + static_cast<uint32_t>(SignedImmediate(instruction)) - address;
            if (!known[source] || at >= size) continue;
            if (!known[target]) return false;
            stored[at] = static_cast<uint8_t>(values[target]);
            if (!written[at]) --left;
            written[at] = true;
            continue;
        }
        if (operation == kCall) {  // the instruction after a call runs before it; what the function leaves in the registers is not known
            end = end < offset + 8 ? end : offset + 8;
            continue;
        }
        if (operation != kLoadUpper && operation != kAddImmediate && operation != kOrImmediate) {
            // what else the code does is not followed: no register it may change is a constant any more
            for (uint32_t index = 1; index < 32; ++index) known[index] = false;
            continue;
        }
        if (target == 0) continue;
        known[target] = operation == kLoadUpper || known[source];
        values[target] = operation == kLoadUpper      ? instruction << 16
                         : operation == kAddImmediate ? values[source] + static_cast<uint32_t>(SignedImmediate(instruction))
                                                      : values[source] | (instruction & 0xFFFF);
    }
    return left == 0;
}

}  // namespace

extern "C" {

int sly2_host_copy_disc_data(const Sly2DiscDatum* table, const uint8_t* elf, uint32_t elf_size) {
    static const uint8_t kIdentity[6] = {0x7F, 'E', 'L', 'F', 1, 1};
    if (elf_size < 52 || std::memcmp(elf, kIdentity, sizeof kIdentity) != 0) return -1;
    int copied = 0;
    for (const Sly2DiscDatum* datum = table; datum->destination != nullptr; ++datum) {
        if (datum->code != 0) {
            const uint8_t* code = FileBytes(elf, elf_size, datum->code, datum->code_size);
            std::vector<uint8_t> stored;
            if (code == nullptr || !BytesStoredByCode(code, datum->code_size, datum->address, datum->size, stored)) continue;
            std::memcpy(datum->destination, stored.data(), stored.size());
            ++copied;
            continue;
        }
        const uint8_t* bytes = FileBytes(elf, elf_size, datum->address, datum->size);
        if (bytes == nullptr || (datum->may_point && HoldsAddress(bytes, datum->size))) continue;
        std::memcpy(datum->destination, bytes, datum->size);
        ++copied;
    }
    return copied;
}

int sly2_host_load_disc_data(void) {
    uint32_t sector = 0, size = 0;
    if (!sly2_host_cd_find_file(kBootExecutable, &sector, &size)) return 0;
    std::vector<uint8_t> elf((size + kSectorSize - 1) / kSectorSize * kSectorSize);
    if (!sly2_host_cd_read_sectors(sector, static_cast<uint32_t>(elf.size() / kSectorSize), elf.data())) return 0;
    return sly2_host_copy_disc_data(sly2_host_disc_data, elf.data(), size);
}

}  // extern "C"
