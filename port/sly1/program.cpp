// SPDX-License-Identifier: AGPL-3.0-or-later
// The native Sly 1 program: opens the window, starts the display driver and the host services of the Sly 2 port, then runs the game's own
// main loop (sly1-decomp, src/game/main_loop.cpp) on a guest thread until the player quits.
//
//     sly1 --disc IMAGE [--card DIRECTORY] [--input FILE] [--show] [--windowed] [--seconds N] [--screenshots DIRECTORY] [--scale auto|0-8]
//          [--level EPISODE.LEVEL]
//
// --show opens a visible window and plays the sound; without it the game runs unseen, for tests. --input holds the controller as a script says
// (port/sly2/host/input_script.h). --level enters a level at once, such as 1.3. --screenshots keeps a picture of every second. SLY1_AUDIO_WAV
// names a file that gets the sound.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include <atomic>
#include <chrono>
#include <functional>
#include <memory>
#include <string>
#include <thread>
#include <vector>

#include <SDL3/SDL.h>

#include "cd_services.h"
#include "display_driver.h"
#include "display_window.h"
#include "dma_address.h"
#include "gs_bridge.h"
#include "input_script.h"
#include "kernel.h"
#include "mmio.h"
#include "openrac/native_gs.h"
#include "pad_source.h"
#include "platform/audio.h"
#include "player_input.h"
#include "renderer/renderer.h"
#include "../sly1/host/memory_card_files.h"
#include "../sly1/host/sound_driver.h"

// hooks of the older Sly 1 runtime that the texture pool offers, and the adapter sdl_renderer.cpp gives for a multisampled target: nothing here
extern "C" void sly1_native_trace_texture_lookup(uint32_t, uint32_t, uint32_t, uint32_t, uint32_t) {}
struct NativeSlyTextureRecords;
extern "C" int sly1_native_get_texture_records(uint32_t, uint32_t, uint32_t, NativeSlyTextureRecords *) { return 0; }
namespace openrac::renderer { unsigned readable(const RenderTarget &target) { return target.framebuffer; } }

extern "C" void RunMainLoop(int argument_count, char **arguments);
extern "C" void sly1_host_connect_vif0(void);
extern "C" int sly1_host_enter_level(int episode, int level);
extern "C" void sly1_host_enter_thread(const void *stack, size_t size);

namespace {

constexpr int kMainThreadPriority = 64;

std::string default_save_folder() {
    const char *home = getenv("HOME");
    if (home == nullptr || *home == 0) return "";
#if defined(__APPLE__)
    return std::string(home) + "/Library/Application Support/OpenThievius/sly1/saves";
#else
    const char *data = getenv("XDG_DATA_HOME");
    return (data != nullptr && *data == '/' ? std::string(data) : std::string(home) + "/.local/share") + "/openthievius/sly1/saves";
#endif
}

void make_folders(const std::string &path) {
    for (size_t slash = path.find('/', 1); slash != std::string::npos; slash = path.find('/', slash + 1)) SDL_CreateDirectory(path.substr(0, slash).c_str());
    SDL_CreateDirectory(path.c_str());
}

void write_picture(const std::string &path, const std::vector<uint8_t> &pixels, int width, int height) {
    FILE *file = pixels.empty() ? nullptr : fopen(path.c_str(), "wb");
    if (!file) return;
    fprintf(file, "P6\n%d %d\n255\n", width, height);
    for (size_t pixel = 0; pixel + 3 < pixels.size(); pixel += 4) fwrite(&pixels[pixel], 1, 3, file);
    fclose(file);
}

openrac::platform::AudioOutput *g_speakers;

// The mixer hands its sound over and waits while the speakers have a twentieth of a second of it.
void play(const int16_t *samples, int frames) {
    while (g_speakers->queued_frames() > 48000 / 20) std::this_thread::sleep_for(std::chrono::milliseconds(2));
    g_speakers->queue({samples, static_cast<size_t>(frames) * 2});
}

// Ends the program with threads of its own still running, which a return from main would have to wait for.
[[noreturn]] void leave(int code) {
    fflush(nullptr);
    _exit(code);
}

}  // namespace

int main(int argument_count, char **arguments) {
    const char *disc = getenv("SLY1_DISC"), *input = nullptr, *screenshots = nullptr;
    std::string card;
    bool show = false, windowed = false, threads = false;
    int seconds = 0, scale = sly2::host::kScaleOfWindow;
    for (int index = 1; index < argument_count; index++) {
        const auto is = [&](const char *name) { return !strcmp(arguments[index], name); };
        const bool has_value = index + 1 < argument_count;
        if (is("--show")) show = true;
        else if (is("--windowed")) windowed = true;
        else if (is("--threads")) threads = true;
        else if (is("--level") && has_value) {
            int episode = 0, level = 0;
            if (sscanf(arguments[++index], "%d.%d", &episode, &level) != 2 || !sly1_host_enter_level(episode, level)) {
                fprintf(stderr, "no such level: %s\n", arguments[index]);
                return 2;
            }
        }
        else if (is("--disc") && has_value) disc = arguments[++index];
        else if (is("--card") && has_value) card = arguments[++index];
        else if (is("--input") && has_value) input = arguments[++index];
        else if (is("--screenshots") && has_value) screenshots = arguments[++index];
        else if (is("--seconds") && has_value) seconds = atoi(arguments[++index]);
        else if (is("--scale") && has_value) scale = !strcmp(arguments[++index], "auto") ? sly2::host::kScaleOfWindow : atoi(arguments[index]);
        else {
            fprintf(stderr, "usage: sly1 --disc IMAGE [--card DIRECTORY] [--input FILE] [--show] [--windowed] [--seconds N] [--screenshots DIRECTORY] [--scale auto|0-8] [--level EPISODE.LEVEL] [--threads]\n");
            return 2;
        }
    }
    sly2_host_mmio_reset();
    sly2_host_dma_reset_regions();
    openrac_guest_gs_reset();
    sly2_host_gs_connect();
    sly1_host_connect_vif0();
    sly2_host_mmio_start();
    if (disc == nullptr || sly2_host_cd_open(disc) != 0) {
        fprintf(stderr, "no disc image: %s\n", disc ? disc : "name one with --disc");
        leave(2);
    }
    if (card.empty()) card = show ? default_save_folder() : "";
    if (card.empty()) card = std::string(SDL_GetPrefPath("OpenThievius", "sly1-tests")) + "saves";
    make_folders(card);
    sly1_host::SetSaveFolder(card);

    static sly2::host::InputScript script;
    static sly2::host::PlayerInput player;
    static std::atomic<uint64_t> reads{0};
    static const bool has_script = input != nullptr;
    static const bool has_player = show;
    std::string error;
    if (has_script && !script.load(input, error)) {
        fprintf(stderr, "the input script: %s\n", error.c_str());
        leave(2);
    }
    sly2::host::use_platform_pad([](int port, int slot) {
        openrac::platform::Pad pad;
        if (port != 0 || slot != 0) return pad;
        if (has_player) pad = player.pad();
        if (has_script) {
            const openrac::platform::Pad scripted = script.pad(reads++, {});
            pad = has_player ? sly2::host::both_pads(scripted, pad) : scripted;
        }
        pad.connected = true;
        return pad;
    }, [](int, int, bool small_motor, uint8_t large_motor) { player.set_rumble(small_motor, large_motor); },
    [](int port, int slot) { return port == 0 && slot == 0; });

    std::unique_ptr<openrac::platform::AudioOutput> speakers;
    if (show) {
        if (SDL_InitSubSystem(SDL_INIT_AUDIO)) speakers = openrac::platform::AudioOutput::open(error);
        if (!speakers) fprintf(stderr, "no sound output: %s\n", error.c_str());
        g_speakers = speakers.get();
        if (g_speakers) sly1_host::audio::SetOutput(play);
    }
    if (sly1_host::audio::Wanted()) std::thread(sly1_host::audio::MixerMain).detach();

    sly2::host::DisplayWindowConfig config;
    config.hidden = !show;
    config.fullscreen = !windowed;
    config.width = show ? 960 : 640;
    config.height = show ? 720 : 480;
    config.vsync = false;
    config.picture_width = 640;
    config.software = true;
    config.scale = scale;
    auto window = sly2::host::DisplayWindow::open(config, error);
    if (!window) {
        fprintf(stderr, "no window: %s\n", error.c_str());
        leave(3);
    }
    window->connect();
    if (has_player) {
        SDL_InitSubSystem(SDL_INIT_GAMEPAD);
        window->raise();
    }
    std::vector<uint8_t> picture;
    int picture_width = 0, picture_height = 0;
    bool wants_picture = false;
    sly2::host::DisplayDriver driver([&](const std::function<void()> &after_draw) {
        window->present([&] {
            if (after_draw) after_draw();
            if (wants_picture && window->last_draws() != 0) window->read_frame(picture, picture_width, picture_height);
        });
    });
    driver.set_capture([&] { window->capture(); });
    driver.start();
    sly2_host_set_stack_registrar([](const void *stack, size_t size) -> uint32_t {
        sly1_host_enter_thread(stack, size);
        return 0;
    });
    std::thread([] {
        sly2_host_adopt_main_thread(kMainThreadPriority);
        RunMainLoop(0, nullptr);
    }).detach();

    const auto started = std::chrono::steady_clock::now();
    const auto elapsed = [&] { return static_cast<int>(std::chrono::duration_cast<std::chrono::seconds>(std::chrono::steady_clock::now() - started).count()); };
    int last_second = 0;
    bool quit = false;
    while (!quit && (seconds == 0 || elapsed() < seconds)) {
        wants_picture = screenshots != nullptr;
        driver.pump(std::chrono::milliseconds(50));
        for (SDL_Event event; SDL_PollEvent(&event);) {
            quit |= event.type == SDL_EVENT_QUIT;
            if (event.type == SDL_EVENT_KEY_DOWN && event.key.scancode == SDL_SCANCODE_RETURN && (event.key.mod & SDL_KMOD_ALT) != 0) {
                if (!event.key.repeat) window->toggle_fullscreen();
                continue;  // not the game's Start
            }
            if (has_player) player.handle_event(event, SDL_GetTicks());
        }
        if (has_player) player.update(SDL_GetTicks());
        quit |= player.asks_to_quit();
        if (screenshots && elapsed() != last_second) {
            last_second = elapsed();
            char name[32];
            snprintf(name, sizeof name, "/%04d.ppm", last_second);
            write_picture(screenshots + std::string(name), picture, picture_width, picture_height);
        }
    }
    printf("vblanks %llu\npresented %llu\n", static_cast<unsigned long long>(driver.vblanks()), static_cast<unsigned long long>(driver.presented()));
    if (threads) {
        printf("gs quadwords %llu\n", static_cast<unsigned long long>(sly2_host_gs_quadwords()));
        sly2_host_dump_threads(stdout);
    }
    sly1_host::audio::Finish();
    leave(0);
}
