// SPDX-License-Identifier: GPL-3.0-or-later
// Bounded, authored-ROM-only CPU-read probe. No battery files or state mutation.
#include "gameboy/emulator.hpp"
#include <algorithm>
#include <charconv>
#include <cstdio>
#include <fstream>
#include <iterator>
#include <string_view>
#include <vector>
int main(int argc, char** argv) {
    if (argc != 4) return 2;
    unsigned count{};
    const std::string_view text{argv[3]};
    auto parsed = std::from_chars(text.data(), text.data() + text.size(), count);
    if (parsed.ec != std::errc{} || parsed.ptr != text.data() + text.size() || !count || count > 512) return 2;
    try {
        std::ifstream input(argv[1], std::ios::binary), boot_input(argv[2], std::ios::binary);
        if (!input || !boot_input) return 2;
        std::vector<std::uint8_t> rom{std::istreambuf_iterator<char>{input}, {}};
        std::vector<std::uint8_t> boot{std::istreambuf_iterator<char>{boot_input}, {}};
        if (rom.size() != 32768 || !(rom[0x143] & 0x80) || rom[0x147] != 0 || boot.size() != 256) return 2;
        gameboy::Emulator e{gameboy::Cartridge{std::move(rom)}, gameboy::HardwareModel::cgb_e,
                           gameboy::BootRomMode::replacement};
        // Require the same independently authored boot on both sides.
        if (!std::equal(boot.begin(), boot.end(), gameboy::cgb_boot_rom().begin())) return 2;
        while (e.bus().debug_normalized_clocks() < 100000000) {
            if (!e.bus().boot_rom_enabled() && e.cpu().registers().pc == 0x7000) {
                std::printf("{\"pc\":28672,\"clocks_8mhz\":%llu,\"values\":[",
                    static_cast<unsigned long long>(e.bus().debug_normalized_clocks()));
                for (unsigned i = 0; i < count; ++i)
                    std::printf("%s%u", i ? "," : "", e.bus().read8(static_cast<std::uint16_t>(0xc000 + i)));
                std::puts("]}"); return 0;
            }
            (void)e.step();
            if (e.frame_ready()) { e.consume_frame(); (void)e.take_audio_samples(); }
        }
    } catch (...) { return 3; }
    return 3;
}
