// SPDX-License-Identifier: AGPL-3.0-or-later
// SDL input adapter for Sly's native launcher; DS2 report encoding is shared with OpenRAC.
#pragma once

#include "platform/pad.h"

#include <SDL3/SDL.h>

#include <array>

namespace sly1::platform {

class Input {
public:
    Input();
    ~Input();
    Input(const Input&) = delete;
    Input& operator=(const Input&) = delete;

    void handle_event(const SDL_Event& event);
    void update();
    void test_press_cross_once();
    void test_press_buttons_once(unsigned int buttons, int frames = 1);
    void test_set_left_stick(std::uint8_t x, std::uint8_t y, int frames = 1);
    void test_release_buttons();
    const openrac::platform::Pad& pad(int port) const;

private:
    void refresh_pad(int port);
    void apply_test_buttons(openrac::platform::Pad& pad);
    void apply_test_stick(openrac::platform::Pad& pad, int port);
    std::array<SDL_Gamepad*, 2> m_gamepads{};
    std::array<openrac::platform::Pad, 2> m_pads{};
    bool m_test_cross_pending{};
    unsigned int m_test_buttons_pending{};  // bitmask of platform::Button
    int m_test_button_frames{};
    std::uint8_t m_test_left_x{openrac::platform::kStickCentre};
    std::uint8_t m_test_left_y{openrac::platform::kStickCentre};
    int m_test_left_stick_frames{};
};

}  // namespace sly1::platform
