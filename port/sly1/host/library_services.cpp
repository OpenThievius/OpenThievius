// SPDX-License-Identifier: AGPL-3.0-or-later
// The console's libraries as sly1-decomp's code calls them, for the host: the disc, the pad, the IOP's modules and remote calls, the
// formatted output's argument slots, memory and strings. The devices themselves are the Sly 2 host's (port/sly2/host). After sly1-nx
// (port/platform/lib_*.cpp, iop.cpp and varargs.cpp at 3e882f249ab5e4684f98a7e5284eb64674210f03).

#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <mutex>
#include <new>

#include "common.h"
#include "functions/iop_commands.h"
#include "functions/iop_file_client.h"
#include "functions/iop_module_loader.h"
#include "functions/iop_reset.h"
#include "functions/global_constructors.h"
#include "functions/remote_call.h"
#include "functions/pad.h"
#include "functions/cdvd.h"
#include "functions/memory_set.h"
#include "functions/memory_copy.h"
#include "remote_call_client.h"
#include "sly1_host.h"

#include "../../sly2/host/cd_services.h"
#include "../../sly2/host/dma_address.h"
#include "../../sly2/host/mmio.h"
#include "../../sly2/host/pad_services.h"
#include "sound_driver.h"
#include "vu0_microprograms.h"

extern s32* g_iopReplyBuffer;  // where the sound driver writes its reply (iop_commands.cpp)
extern s32 g_iopReplyWordCount;

namespace {

constexpr u32 kSoundCommands = 0x123456;   // the sound driver's two services
constexpr u32 kSoundBanks = 0x123457;
constexpr s32 kCommandBuffer = 0x4D;       // several commands in one call
constexpr s32 kLoadBank = 3;
constexpr u32 kReplyMarker = 0xFFFFFFFF;   // around a reply, which the game waits for
constexpr s32 kPlayStation2Dvd = 0x14;
constexpr s32 kDriveReady = 2;
constexpr size_t kHeapSize = 0x06000000;   // the console has 32 MiB less the program; a host's records are up to twice as large

std::mutex g_serviceMutex;
std::map<const RemoteCallClient*, u32> g_services;
u32 g_sectorsRead;
ServiceRecord* const g_boundServer = reinterpret_cast<ServiceRecord*>(&g_sectorsRead);  // only compared with null

void* Heap()
{
    static void* const block = [] {
        void* memory = std::aligned_alloc(4096, kHeapSize);
        std::memset(memory, 0, kHeapSize);
        sly2_host_dma_register_region(memory, kHeapSize);
        return memory;
    }();
    return block;
}

void AnswerSoundCommands(s32 command, const u8* data, s32 size)
{
    if (!g_iopReplyBuffer) {
        sly1_host::audio::Command(command, data, size);
        return;
    }
    u32* reply = reinterpret_cast<u32*>(g_iopReplyBuffer);
    const s32 words = g_iopReplyWordCount;
    std::memset(reply + 1, 0, sizeof(u32) * static_cast<size_t>(words > 0 ? words : 0));
    if (command == kCommandBuffer && data && size >= 4) {
        s32 count;
        std::memcpy(&count, data, 4);
        s32 at = 4;
        for (s32 index = 0; index < count && index < words && at + 4 <= size; index++) {
            s16 header[2];  // the command's number and its data's length
            std::memcpy(header, data + at, 4);
            if (header[1] < 0 || at + 4 + header[1] > size) {
                break;
            }
            reply[1 + index] = sly1_host::audio::Command(header[0], data + at + 4, header[1]);
            at += 4 + ((header[1] + 3) & ~3);
        }
    } else if (words >= 1) {
        reply[1] = sly1_host::audio::Command(command, data, size);
    }
    reply[0] = kReplyMarker;
    reply[words + 1] = kReplyMarker;
}

// VIF0 takes one chain, at start-up: the upload of VU0's microprograms and their first run.
void RunVif0(void*, const Sly2DmaTransfer* transfer)
{
    constexpr u32 kUpload = 0x4A, kStart = 0x14;
    const u32* tag = static_cast<const u32*>(sly2_host_dma_pointer(transfer->tag_address));
    if (!tag) {
        return;
    }
    const u32* word = tag + 2;  // the tag's upper half holds the first codes
    const u32* const end = tag + 4 + (tag[0] & 0xFFFF) * 4;
    while (word < end) {
        const u32 code = *word++;
        const u32 name = code >> 24 & 0x7F, address = code & 0xFFFF;
        if (name == kUpload) {
            const u32 count = (code >> 16 & 0xFF) ? (code >> 16 & 0xFF) : 256;
            std::memcpy(&sly1_host::vu0::Vu0().micro[address * 2], word, count * 8);
            word += count * 2;
        } else if (name == kStart) {
            sly1_host::vu0::Run(address * 8);
        }
    }
}

}  // namespace

extern "C" {

// --- what the edits of port/sly1/edits call

volatile unsigned int* sly1_host_register(unsigned int address)
{
    return reinterpret_cast<volatile unsigned int*>(SLY2_MMIO(address));
}
void sly1_host_connect_vif0(void) { sly2_host_dma_set_handler(0, RunVif0, nullptr); }
void* sly1_host_heap_begin(void) { return Heap(); }
void* sly1_host_heap_end(void) { return static_cast<char*>(Heap()) + kHeapSize; }
void sly1_host_set_shared_packet(void*) {}
void sly1_host_write_iop_memory(int address, const void* source, int size)
{
    sly1_host::audio::MovieRingWrite(static_cast<u32>(address), static_cast<const u8*>(source), static_cast<u32>(size));
}

// The format language is that of ParseFormatSpec (text_format.cpp).
void sly1_host_format_slots(void* destination, const void* formatText, va_list arguments)
{
    u64* slots = static_cast<u64*>(destination);
    int used = 0;
    const auto put = [&](u64 value) {
        if (used == SLY1_HOST_FORMAT_SLOTS) {
            sly1_host_fail("a format with too many arguments");
        }
        slots[used++] = value;
    };
    const auto putPointer = [&] { put(reinterpret_cast<u64>(va_arg(arguments, void*))); };
    const auto putInteger = [&] { put(static_cast<u64>(static_cast<s64>(va_arg(arguments, int)))); };
    const auto digits = [](const char* at) {
        if (*at == '-') at++;
        while (*at >= '0' && *at <= '9') at++;
        return at;
    };
    for (const char* at = static_cast<const char*>(formatText); *at;) {
        if (*at++ != '%') continue;
        if (*at == '%') {
            at++;
            continue;
        }
        while (*at && std::strchr("-+ #0", *at)) at++;
        if (*at == '*') putInteger(), at++;
        else at = digits(at);
        if (*at == '.') {
            at++;
            if (*at == '*') putInteger(), at++;
            else at = digits(at);
        }
        bool isLong = false, isVector = false;
        if (*at == 'h') at++;
        else if (*at == 'l' || *at == 'L' || *at == 'q') isLong = true, at += at[0] == 'l' && at[1] == 'l' ? 2 : 1;
        else if (*at && std::strchr("vVmM", *at)) isVector = true, at++;
        if (!*at) break;
        switch (*at++ | 0x20) {
        case 'b': case 'd': case 'i': case 'o': case 'u': case 'x':
            if (isLong) put(static_cast<u64>(va_arg(arguments, long long)));
            else putInteger();
            break;
        case 'c': putInteger(); break;
        case 's': case 'n': case 'p': putPointer(); break;
        case 'e': case 'f': case 'g':
            if (isVector) {
                putPointer();
            } else {
                const double value = va_arg(arguments, double);
                u64 bits;
                std::memcpy(&bits, &value, sizeof bits);
                put(bits);
            }
            break;
        default: break;
        }
    }
}

// --- the disc

s32 InitDiscLibrary(s32) { return 1; }
s32 WaitDiscReady(s32) { return kDriveReady; }
s32 SyncDiscNCommand(s32) { return 0; }
s32 GetDiscType(void) { return kPlayStation2Dvd; }
s32 GetDiscError(void) { return 0; }
s32 StopDiscRead(void) { return 1; }
s32 GetDiscReadPosition(void) { return static_cast<s32>(g_sectorsRead); }
u32 SetDiscMediaMode(u32) { return 1; }
s32 RequestDiscTray(s32, s32* opened)
{
    if (opened) *opened = 0;
    return 1;
}
s32 ReadDiscSectors(s32 first, s32 count, void* buffer, const DiscReadMode*)
{
    if (!sly2_host_cd_read_sectors(static_cast<u32>(first), static_cast<u32>(count), buffer)) {
        std::fprintf(stderr, "sly1: %d sectors at %d could not be read\n", count, first);
        return 0;
    }
    g_sectorsRead += static_cast<u32>(count);
    return 1;
}

// --- the pad

s32 InitPadLibrary(s32 mode) { return scePadInit(mode); }
s32 OpenPadPort(s32 port, s32 slot, u8* buffer) { return scePadPortOpen(port, slot, buffer); }
s32 GetPadSlotState(s32 port, s32 slot) { return func_00243388(port, slot); }
s32 GetPadRequestState(s32 port, s32 slot) { return scePadGetState(port, slot); }
s32 GetPadModeInfo(s32 port, s32 slot, s32 kind, s32 index) { return scePadInfoMode(port, slot, kind, index); }
s32 RequestPadMode(s32 port, s32 slot, s32 mode, s32 lock) { return scePadSetMainMode(port, slot, mode, lock); }
s32 GetPadActuatorInfo(s32 port, s32 slot, s32 index, s32 kind) { return scePadInfoAct(port, slot, index, kind); }
s32 RequestPadActuatorMap(s32 port, s32 slot, u8* source) { return scePadSetActAlign(port, slot, source); }
s32 SupportsPadPressure(s32 port, s32 slot) { return scePadInfoPressMode(port, slot); }
s32 RequestPadPressure(s32 port, s32 slot) { return scePadEnterPressMode(port, slot); }
s32 SetPadActuatorBytes(s32 port, s32 slot, u8* source) { return scePadSetActDirect(port, slot, source); }
s32 ReadPadReport(s32 port, s32 slot, u8* destination)
{
    sly1_host_level_entry_step();
    return scePadRead(port, slot, destination);
}

// --- the IOP's remote calls: each ends before it returns

void InitRemoteCalls(s32) {}
s32 IsRemoteCallPending(RemoteCallClient*) { return 0; }
s32 BindRemoteService(RemoteCallClient* client, u32 service, s32)
{
    std::lock_guard<std::mutex> lock(g_serviceMutex);
    g_services[client] = service;
    client->packet = nullptr;
    client->server = g_boundServer;
    return 0;
}
s32 CallRemoteService(RemoteCallClient* client, s32 command, s32, void* send, s32 sendSize, void* receive, s32 receiveSize,
                      RemoteCallEndFn callback, void* callbackArg)
{
    if (receive && receiveSize > 0) {
        std::memset(receive, 0, static_cast<size_t>(receiveSize));
    }
    u32 service;
    {
        std::lock_guard<std::mutex> lock(g_serviceMutex);
        service = g_services[client];
    }
    if (service == kSoundCommands) {
        AnswerSoundCommands(command, static_cast<const u8*>(send), sendSize);
    } else if (service == kSoundBanks && command == kLoadBank && send && sendSize >= 4 && receive && receiveSize >= 4) {
        u32 sector;
        std::memcpy(&sector, send, 4);
        const u32 bank = sly1_host::audio::LoadBank(sector);
        std::memcpy(receive, &bank, 4);
    }
    if (callback) {
        callback(callbackArg);
    }
    return 0;
}

// --- memory, strings and the log

void* CopyBytes(void* destination, const void* source, u32 size) { return std::memmove(destination, source, size); }
void* MoveMemory(void* destination, const void* source, s32 size) { return std::memmove(destination, source, static_cast<size_t>(size)); }
void* FillMemory(void* destination, s32 value, u32 size) { return std::memset(destination, value, size); }
s32 CompareMemory(const void* first, const void* second, s32 size) { return std::memcmp(first, second, static_cast<size_t>(size)); }
s32 CompareStrings(const char* first, const char* second) { return std::strcmp(first, second); }
void PrintBuffered(const char* format, ...)
{
    va_list arguments;
    va_start(arguments, format);
    std::vfprintf(stderr, format, arguments);
    va_end(arguments);
}

s32 ReadFile(s32, void*, s32) { return 0; }
s32 CloseFile(s32) { return 0; }

}  // extern "C"

s32 WriteFile(s32 handle, void* buffer, s32 size)
{
    if ((handle == 1 || handle == 2) && size > 0) {
        std::fwrite(buffer, 1, static_cast<size_t>(size), stderr);
    }
    return size;
}
s32 ControlFile(s32, s32, u32*) { return 0; }
s32 ForgetFileClient(void) { return 0; }
s32 ForgetModuleLoader(void) { return 0; }
s32 LoadIopModuleFile(const char*, s32, const void*) { return 0; }
s32 ResetIop(char*) { return 1; }
s32 IsIopResetDone(void) { return 1; }
void RunConstructorsOnce(void) {}  // the host's own start-up has run them
