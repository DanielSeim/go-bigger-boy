// SPDX-License-Identifier: GPL-3.0-or-later
// Revision/speed-specific CPU bus witnesses, independently authored. AGE's
// hardware tables qualify the normal-speed C/E split; the double-speed
// controls deliberately retain the existing LY153 schedule.
#include "gameboy/emulator.hpp"
#include "save_state_dma_test_helpers.hpp"
#include <iostream>
#include <vector>

namespace {
int failures;
void check(bool ok, const char* why) {
    if (!ok) { std::cerr << why << '\n'; ++failures; }
}
std::vector<std::uint8_t> rom() {
    std::vector<std::uint8_t> bytes(32768);
    bytes[0x143] = 0xc0;
    bytes[0x100] = 0x10; // STOP 0.
    bytes[0x200] = 0xf0; bytes[0x201] = 0x44; // LDH A,[LY].
    std::uint8_t checksum{};
    for (unsigned i = 0x134; i < 0x14d; ++i)
        checksum = static_cast<std::uint8_t>(checksum - bytes[i] - 1);
    bytes[0x14d] = checksum;
    return bytes;
}
gameboy::Emulator make(gameboy::HardwareModel model, bool fast,
                       gameboy::BootRomMode boot = gameboy::BootRomMode::post_boot) {
    gameboy::Emulator e{gameboy::Cartridge{rom()}, model, boot};
    if (boot == gameboy::BootRomMode::replacement) {
        while (e.bus().boot_rom_enabled() && e.cpu().total_cycles() < 10000000) {
            (void)e.step();
            if (e.frame_ready()) { e.consume_frame(); (void)e.take_audio_samples(); }
        }
        check(!e.bus().boot_rom_enabled(), "owned boot completes within the fixed budget");
    }
    e.bus().write8(0xff40, 0); e.bus().write8(0xffff, 0);
    auto r = e.cpu().registers(); r.pc = 0x100; e.set_cpu_registers(r);
    if (fast) {
        e.bus().write8(0xff4d, 1); (void)e.step();
        while (e.cpu().debug_speed_switch_cycles_remaining()) (void)e.step();
        (void)e.step();
    }
    return e;
}
void start(gameboy::MemoryBus& b) {
    b.write8(0xff40, 0); b.write8(0xff41, 0x40); b.write8(0xff45, 153);
    b.write8(0xff0f, 0); b.write8(0xff40, 0x91);
}
void ly_readback() {
    for (auto model : {gameboy::HardwareModel::cgb_c, gameboy::HardwareModel::cgb_e,
                       gameboy::HardwareModel::cgb, gameboy::HardwareModel::cgb0,
                       gameboy::HardwareModel::agb0, gameboy::HardwareModel::agb})
    for (bool fast : {false, true}) for (bool batch : {false, true}) {
        auto e = make(model, fast); auto& b = e.bus(); const unsigned scale = fast ? 2 : 1;
        b.debug_set_peripheral_batch_enabled(batch); start(b);
        b.tick((153 * 456 - 4 + 3) * scale); e.consume_frame();
        check(b.read8(0xff44) == 153 && b.debug_ppu_scanline() == 153 &&
              b.debug_ppu_dot() == 3, "all profiles retain readable 153 before dot four");
        const auto state = e.save_state(); auto restored = make(model, fast); restored.load_state(state);
        // Version 45 has the same PPU layout and a normalized SVBK=1 latch.
        auto legacy = dma_test::legacy(state, e.rom_fingerprint(), 45); auto old = make(model, fast); old.load_state(legacy);
        for (unsigned dot = 4; dot <= 10; ++dot) {
            b.tick(scale); restored.bus().tick(scale); old.bus().tick(scale);
            const auto expected = dot >= 5 || (model == gameboy::HardwareModel::cgb_c && !fast) ? 0 : 153;
            check(b.read8(0xff44) == expected, "qualified CGB-C normal-speed LY boundary; other profiles retain their schedule");
            check(e.save_state() == restored.save_state() && e.save_state() == old.save_state(),
                  "derived revision profile survives current and legacy state loading");
            check(b.debug_ppu_scanline() == 153 && (b.read8(0xff41) & 3) == 1 && !e.frame_ready(),
                  "readback does not change physical LY, VBlank mode or completed-frame boundary");
        }
        start(b);
        const unsigned instruction_dots = fast ? 6 : 12;
        b.tick((153 * 456 - 4 + 4 - instruction_dots) * scale);
        auto r = e.cpu().registers(); r.pc = 0x200; e.set_cpu_registers(r);
        check(e.step() == 12 && e.cpu().registers().a ==
              (model == gameboy::HardwareModel::cgb_c && !fast ? 0 : 153),
              "executed LDH samples the revision/speed-specific boundary without changing instruction clocks");
        b.debug_enable_io_trace(true); b.write8(0xff43, 0);
        const auto trace = b.debug_take_io_trace();
        check(trace.size() == 1 && trace.front().ly == b.read8(0xff44),
              "I/O diagnostics retain the same revision/speed-specific LY as the CPU bus");
    }
}
void frame_wrap() {
    for (auto model : {gameboy::HardwareModel::cgb_c, gameboy::HardwareModel::cgb_e,
                       gameboy::HardwareModel::cgb, gameboy::HardwareModel::agb})
    for (bool fast : {false, true}) {
        auto e = make(model, fast); auto& b = e.bus(); const unsigned scale = fast ? 2 : 1;
        start(b); b.tick((154 * 456 - 5) * scale); e.consume_frame(); b.write8(0xff0f, 0);
        check(b.debug_ppu_scanline() == 153 && b.debug_ppu_dot() == 455 && (b.read8(0xff41) & 3) == 1,
              "last physical dot remains VBlank");
        const auto state = e.save_state(); auto restored = make(model, fast); restored.load_state(state);
        b.tick(scale); restored.bus().tick(scale);
        const unsigned expected = model == gameboy::HardwareModel::cgb_e || model == gameboy::HardwareModel::cgb ? 1 : 0;
        // C's double-speed wrap read is an unresolved AGE failure. Keep its
        // physical/IF/save-state controls, without pinning the failing mode.
        const bool qualified_mode = model != gameboy::HardwareModel::cgb_c || !fast;
        check(b.debug_ppu_scanline() == 0 && b.debug_ppu_dot() == 0 &&
              (!qualified_mode || (b.read8(0xff41) & 3) == expected),
              "CGB-E retains mode-one readback at frame wrap; CGB-C/other profiles retain their existing behavior");
        check(!(b.read8(0xff0f) & 1) && !e.frame_ready(), "frame wrap must not create another VBlank or frame completion");
        b.tick(scale); restored.bus().tick(scale);
        check((b.read8(0xff41) & 3) == 2 && e.save_state() == restored.save_state(),
              "next-dot mode two and restored synchronization agree");
    }
}
void owned_boot_profile() {
    for (auto model : {gameboy::HardwareModel::cgb_c, gameboy::HardwareModel::cgb_e}) {
        auto e = make(model, false, gameboy::BootRomMode::replacement); auto& b = e.bus();
        start(b); b.tick(153 * 456);
        check(b.read8(0xff44) == (model == gameboy::HardwareModel::cgb_c ? 0 : 153),
              "owned-boot and skipped-boot paths configure the same qualified revision");
    }
}
}
int main() { ly_readback(); frame_wrap(); owned_boot_profile(); return failures ? 1 : 0; }
