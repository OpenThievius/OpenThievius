// SPDX-License-Identifier: AGPL-3.0-or-later
// The display timing and the frame flip: see display_driver.h.

#include "display_driver.h"

#include <utility>

#include "kernel.h"
#include "mmio.h"

namespace sly2::host {

namespace {
constexpr std::uint32_t kGsStatus = 0x12001000;   // CSR
constexpr std::uint64_t kStatusVsync = 1u << 3;   // the vertical-blank flag
constexpr std::uint64_t kStatusField = 1u << 13;  // the field being drawn
constexpr std::uint32_t kDispFb1 = 0x12000070;
constexpr std::uint32_t kDispFb2 = 0x12000090;
constexpr int kVblankCause = 2;                    // INTC: vertical-blank start
}  // namespace

DisplayDriver::DisplayDriver(Presenter presenter, double hertz)
    : m_presenter(std::move(presenter)),
      m_period(std::chrono::nanoseconds(static_cast<std::int64_t>(1e9 / (hertz > 0 ? hertz : 60.0)))) {}

DisplayDriver::~DisplayDriver() { stop(); }

void DisplayDriver::start() {
    if (m_running.exchange(true)) return;
    m_thread = std::thread(&DisplayDriver::run, this);
}

void DisplayDriver::stop() {
    if (!m_running.exchange(false)) return;
    m_tick.notify_all();
    m_taken.notify_all();
    m_thread.join();
}

void DisplayDriver::run() {
    std::uint64_t last_buffers[2] = {sly2_host_mmio_read64(kDispFb1), sly2_host_mmio_read64(kDispFb2)};
    auto next = std::chrono::steady_clock::now() + m_period;
    while (m_running.load()) {
        std::this_thread::sleep_until(next);
        next += m_period;
        std::uint64_t status = sly2_host_mmio_read64(kGsStatus);
        status = (status ^ kStatusField) | kStatusVsync;
        sly2_host_mmio_write64(kGsStatus, status);
        const std::uint64_t buffers[2] = {sly2_host_mmio_read64(kDispFb1), sly2_host_mmio_read64(kDispFb2)};
        sly2_host_note_shown_buffers(buffers[0], buffers[1]);
        if (buffers[0] != last_buffers[0] || buffers[1] != last_buffers[1]) {
            last_buffers[0] = buffers[0];
            last_buffers[1] = buffers[1];
            if (m_capture) m_capture();
            ++m_flips;
        }
        {
            std::lock_guard<std::mutex> lock(m_mutex);
            ++m_vblanks;
        }
        m_tick.notify_all();
        {
            // A game that hears of the tick goes on to its next frame. While the window is still at an earlier frame that would fill its queue, and it
            // draws all that wait before it shows the last: the game hears of it once the window has taken this one, and by the next tick at the latest.
            std::unique_lock<std::mutex> lock(m_mutex);
            m_taken.wait_until(lock, next, [&] { return m_flips_shown.load() == m_flips.load() || !m_running.load(); });
        }
        sly2_host_raise_intc(kVblankCause);
    }
}

bool DisplayDriver::pump(std::chrono::milliseconds timeout, const std::function<void()>& after_draw) {
    {
        std::unique_lock<std::mutex> lock(m_mutex);
        m_tick.wait_for(lock, timeout, [&] { return m_vblanks.load() != m_vblanks_seen || !m_running.load(); });
        m_vblanks_seen = m_vblanks.load();
    }
    const std::uint64_t flips = m_flips.load();
    if (flips == m_flips_shown.load()) return false;
    {
        std::lock_guard<std::mutex> lock(m_mutex);
        m_flips_shown = flips;
    }
    m_taken.notify_all();
    if (m_presenter) m_presenter(after_draw);
    ++m_presented;
    return true;
}

}  // namespace sly2::host
