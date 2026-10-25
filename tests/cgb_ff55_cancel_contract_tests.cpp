// SPDX-License-Identifier: GPL-3.0-or-later
// Physical IO-stack V1 software-write records 09-N/19-D distinguish 01 -> 81.
// This tests register semantics and replay, not an unmeasured IRQ bus schedule.
#include "gameboy/emulator.hpp"
#include "save_state_dma_test_helpers.hpp"
#include <iostream>
#include <stdexcept>

namespace {
void check(bool value, const char* why) { if (!value) throw std::runtime_error(why); }
std::vector<std::uint8_t> rom() {
    std::vector<std::uint8_t> r(32768); r[0x143] = 0xc0; r[0x100] = 0x10;
    return r;
}
gameboy::Emulator make(bool fast, gameboy::HardwareModel model) {
    gameboy::Emulator e{gameboy::Cartridge{rom()}, model};
    e.bus().write8(0xff40, 0); e.bus().write8(0xffff, 0);
    if (fast) {
        e.bus().write8(0xff4d, 1); (void)e.step();
        while (e.cpu().debug_speed_switch_cycles_remaining()) (void)e.step();
        (void)e.step();
    }
    auto r = e.cpu().registers(); r.pc = 0x200; e.set_cpu_registers(r);
    return e;
}
void run(bool fast, gameboy::HardwareModel model, bool after_block, unsigned value) {
    auto e = make(fast, model); auto& b = e.bus();
    for (unsigned i = 0; i < 32; ++i) b.write8(0xc000 + i, 0x40 + i);
    b.write8(0xff40, 0x91); b.tick(fast ? 240 : 120);
    b.write8(0xff51, 0xc0); b.write8(0xff52, 0);
    b.write8(0xff53, 0x10); b.write8(0xff54, 0); b.write8(0xff55, 0x81);
    check(b.read8(0xff55) == 1, "two blocks are armed before cancellation");
    if (after_block) {
        unsigned guard = 0;
        while (b.read8(0xff55) != 0 || e.save_state()[dma_test::phase_offset(e.save_state())] != 0) {
            check(++guard < 300, "one-block setup is bounded"); (void)e.step();
        }
        check(b.debug_read_vram(0, 0x1000) == 0x40 && b.debug_read_vram(0, 0x1010) == 0,
              "one block was committed, not two");
    }
    b.write8(0xff55, static_cast<std::uint8_t>(value));
    check(b.read8(0xff55) == (0x80 | value),
          "cancel write latches its low bits: physical 01 -> 81; established 00 -> 80");
    const auto saved = e.save_state();
    check(saved[8] == 49, "existing v49 represents the corrected canceled count");
    for (unsigned version : {44U, 45U, 46U, 47U, 48U, 49U}) {
        auto replay = make(false, model), control = make(false, model);
        replay.load_state(version == 49 ? saved : dma_test::legacy(saved, e.rom_fingerprint(), version));
        control.load_state(saved);
        check(replay.save_state() == saved, "canceled counter loads without invented legacy history");
        for (unsigned i = 0; i < 256; ++i) {
            const auto total = control.cpu().total_cycles();
            const auto clocks = control.bus().debug_normalized_clocks();
            const auto n = control.step();
            check(replay.step() == n && control.cpu().total_cycles() - total == n &&
                  control.bus().debug_normalized_clocks() - clocks == n * (fast ? 1U : 2U),
                  "cancelled DMA adds no CPU wait and clocks are accounted once");
        }
        check(replay.save_state() == control.save_state(), "native and legacy deterministic continuation agrees");
        check(replay.bus().read8(0xff55) == (0x80 | value) &&
              replay.bus().debug_read_vram(0, 0x1010) == 0 &&
              replay.bus().debug_read_vram(0, 0x1000) == (after_block ? 0x40 : 0),
              "latched cancellation status persists without a phantom transfer");
    }
}
}
int main() {
    try {
        for (auto model : {gameboy::HardwareModel::cgb_c, gameboy::HardwareModel::cgb_e})
        for (bool fast : {false, true}) for (bool after : {false, true})
        for (unsigned value : {0U, 1U}) run(fast, model, after, value);
        std::cout << "16 FF55 cancel cases; v49 and v44-v48 canceled-count replay pass\n";
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
