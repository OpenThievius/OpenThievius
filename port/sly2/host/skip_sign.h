// SPDX-License-Identifier: AGPL-3.0-or-later
// Start held down to skip a movie or a scene, and the sign that tells of it, which any button brings up.
#pragma once

#include <algorithm>
#include <chrono>

#include "openthievius/mod.h"

namespace sly2::host {

class SkipSign {
public:
    // True when Start has been held long enough in movie or scene `number`. A press from before it began does not count.
    // `buttons` as in ot_pad.
    bool update(unsigned number, unsigned buttons) {
        if (number != m_number) {
            *this = {};
            m_number = number;
        }
        const auto now = std::chrono::steady_clock::now();
        const unsigned pressed = buttons & ~m_buttons;
        m_buttons = buttons;
        if (pressed != 0) m_shown = now;
        if ((buttons & OT_START) == 0) m_holding = false;
        if ((pressed & OT_START) != 0) {
            m_holding = true;
            m_since = now;
        }
        m_held = m_holding ? static_cast<float>(Seconds(now - m_since).count() / kSecondsToSkip) : 0.0f;
        if (m_holding) m_shown = now;
        return m_held >= 1.0f;
    }
    // How far the ring is filled, 0 to 1.
    float held() const { return m_held; }
    // How strongly the sign shows, 0 (not at all) to 1.
    float strength() const {
        const double left = kSecondsOfSign - Seconds(std::chrono::steady_clock::now() - m_shown).count();
        return static_cast<float>(std::clamp(left / kSecondsOfFade, 0.0, 1.0));
    }

private:
    using Seconds = std::chrono::duration<double>;
    static constexpr double kSecondsToSkip = 1.0, kSecondsOfSign = 2.5, kSecondsOfFade = 0.4;

    unsigned m_number = 0, m_buttons = ~0u;
    bool m_holding = false;
    float m_held = 0.0f;
    std::chrono::steady_clock::time_point m_since, m_shown;
};

}  // namespace sly2::host
