// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "save_state_container.hpp"
#include <stdexcept>

namespace dma_test {
inline std::size_t phase_offset(const std::vector<std::uint8_t>& state) {
    return state.size() - (state[8] >= 49 ? 6 : state[8] >= 48 ? 5 : 4);
}
// Legacy fixtures must not silently discard a live opportunity. Tests for
// that information loss construct their explicit no-opportunity control first.
inline std::vector<std::uint8_t> legacy(const std::vector<std::uint8_t>& state,
                                      std::uint64_t fingerprint, unsigned version) {
    auto decoded = gameboy::save_state_container::decode(state, fingerprint);
    if (decoded.version >= 49 && version < 49) {
        if (decoded.payload.back()) throw std::logic_error("legacy fixture cannot represent a pending HALT recognition cycle");
        decoded.payload.pop_back();
    }
    if (decoded.version >= 48 && version < 48) {
        if (decoded.payload.back()) throw std::logic_error("legacy fixture cannot represent a pending HBlank opportunity");
        decoded.payload.pop_back();
    }
    if (version < 45) decoded.payload.resize(decoded.payload.size() - 4);
    auto old = gameboy::save_state_container::encode(fingerprint, decoded.payload);
    old[8] = static_cast<std::uint8_t>(version);
    return old;
}
}
