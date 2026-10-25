// SPDX-License-Identifier: GPL-3.0-or-later
// Cold-boot observer: ROM MODEL MARKER_PC OUTPUT.ppm [PRIVATE_2304_BYTE_BOOT].
// Without the optional firmware, exercises the shipped replacement boot at PC0.
// Full firmware needs the isolated overlay object made by cgb_full_boot_build.py.
// Never serializes state or emits firmware bytes/instructions.
#include "gameboy/emulator.hpp"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

static std::vector<std::uint8_t> extended_boot;
std::uint8_t gbb_hardware_boot_overlay(std::uint16_t a) noexcept {
    return a < extended_boot.size() ? extended_boot[a] : 0xff;
}
static std::vector<std::uint8_t> load(const char* path) {
    std::ifstream f(path, std::ios::binary);
    if (!f) throw std::runtime_error("input unavailable");
    return {std::istreambuf_iterator<char>{f}, {}};
}
int main(int argc, char** argv) {
    if (argc != 5 && argc != 6) return 2;
    try {
        const std::string model = argv[2];
        if (model != "cgb-c" && model != "cgb-e") return 2;
        std::size_t consumed = 0;
        const auto marker = std::stoul(argv[3], &consumed, 0);
        if (consumed != std::string(argv[3]).size() || marker < 0x150 || marker >= 0x3000) return 2;
        auto rom = load(argv[1]);
        if (rom.size() != 32768 || rom[marker] != 0x40) return 2;
        gameboy::Emulator e{gameboy::Cartridge{rom}, model == "cgb-c" ?
            gameboy::HardwareModel::cgb_c : gameboy::HardwareModel::cgb_e,
            gameboy::BootRomMode::replacement};
        if (argc == 6) {
#ifdef GBB_FULL_BOOT_OVERLAY
            extended_boot = load(argv[5]);
            if (extended_boot.size() != 2304) return 2;
            gameboy::DiagnosticBootRom first{};
            std::copy_n(extended_boot.begin(), first.size(), first.begin());
            e.bus().install_boot_rom(first);
#else
            std::fputs("full CGB firmware requires isolated overlay build\n", stderr);
            return 2;
#endif
        }
        if (e.cpu().registers().pc != 0 || !e.bus().boot_rom_enabled()) return 3;
        bool handoff = false, entry = false, measurement = false, ready = false;
#ifdef GBB_IO_STACK_OBSERVER
        constexpr unsigned record_size = 14;
        const bool measurement_only = std::getenv("GBB_IO_STACK_MEASUREMENT_ONLY") &&
            std::string(std::getenv("GBB_IO_STACK_MEASUREMENT_ONLY")) == "1";
#else
        constexpr unsigned record_size = 3;
#endif
        unsigned frames = 0, raw[record_size]{};
        std::uint64_t measured_at = 0;
        while (e.bus().debug_normalized_clocks() < 120000000) {
            const auto pc = e.cpu().registers().pc;
            if (!e.bus().boot_rom_enabled() && pc == 0x100) handoff = true;
            if (handoff && pc == 0x150) entry = true;
            if (entry && pc == marker && !measurement) {
                measurement = true;
                measured_at = e.bus().debug_normalized_clocks();
                for (unsigned i = 0; i < record_size; ++i) raw[i] = e.bus().read8(0xc000 + i);
#ifdef GBB_IO_STACK_OBSERVER
                if (measurement_only) break;
#endif
            }
            (void)e.step();
            ready = measurement && e.bus().read8(0xc010) == 0xd0 &&
                e.bus().read8(0xc011) == 0x4e && e.bus().read8(0xc012) == 2;
            if (e.frame_ready()) {
                e.consume_frame();
                (void)e.take_audio_samples();
                if (ready && ++frames >= 2) break;
            }
        }
        std::printf("{\"core\":\"gbb\",\"model\":\"%s\",\"boot\":\"%s\","
            "\"initial_pc\":0,\"handoff\":%s,\"entry\":%s,\"measurement\":%s,"
            "\"presentation\":%s,\"frames\":%u,\"measurement_clock\":%llu,"
            "\"raw\":[", argv[2], argc == 6 ? "private-full-overlay" : "replacement",
            handoff ? "true" : "false", entry ? "true" : "false", measurement ? "true" : "false",
            ready && frames >= 2 ? "true" : "false", frames, (unsigned long long)measured_at);
        for (unsigned i = 0; i < record_size; ++i) std::printf("%s%u", i ? "," : "", raw[i]);
#ifdef GBB_IO_STACK_OBSERVER
        std::printf("],\"measurement_only\":%s,\"raw_after\":[", measurement_only ? "true" : "false");
        for (unsigned i = 0; i < record_size; ++i)
            std::printf("%s%u", i ? "," : "", e.bus().read8(0xc000 + i));
        std::printf("],\"post_recovery\":[");
        for (unsigned i = 0; i < 3; ++i)
            std::printf("%s%u", i ? "," : "", e.bus().read8(0xc020 + i));
#endif
        std::printf("],\"rows\":[");
        for (unsigned y = 0; y < 18; ++y) {
            std::printf("%s\"", y ? "," : "");
            for (unsigned x = 0; x < 20; ++x) {
                const auto v = e.bus().read8(0x9800 + y * 32 + x) + 32;
                std::putchar(v >= 32 && v <= 90 && v != '"' && v != '\\' ? v : '?');
            }
            std::putchar('"');
        }
        std::puts("]}");
#ifdef GBB_IO_STACK_OBSERVER
        if (measurement_only) return handoff && entry && measurement ? 0 : 3;
#endif
        if (!handoff || !entry || !measurement || !ready || frames < 2) return 3;
        std::ofstream out(argv[4], std::ios::binary);
        out << "P6\n160 144\n255\n";
        for (auto pixel : e.framebuffer()) {
            for (int shift : {16, 8, 0}) out.put(static_cast<char>((pixel >> shift) & 255));
        }
        return out ? 0 : 3;
    } catch (const std::exception& error) {
        std::fprintf(stderr, "boot observation failed: %s\n", error.what());
        return 3;
    }
}
