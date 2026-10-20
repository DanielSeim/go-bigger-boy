// SPDX-License-Identifier: GPL-3.0-or-later
// HALT gates *new* HBlank blocks; it does not gate the PPU/timer/APU clocks.
// Pan Docs CGB registers and Mealybug hdma_during_halt-C hardware observations.
#include "gameboy/emulator.hpp"
#include "save_state_container.hpp"
#include <iostream>
#include <stdexcept>
#include <vector>

namespace {
void check(bool ok, const char* message) { if (!ok) throw std::runtime_error(message); }
std::vector<std::uint8_t> rom() {
    std::vector<std::uint8_t> r(32768); r[0x143] = 0xc0;
    r[0x100] = 0x10; // STOP 0
    r[0x200] = 0x76; // HALT; NOP
    r[0x210] = 0xfb; // EI; NOP
    r[0x50] = 0xd9; // Timer interrupt returns to the suspended main program.
    return r;
}
gameboy::Emulator make(bool fast, gameboy::HardwareModel model) {
    gameboy::Emulator e{gameboy::Cartridge{rom()}, model};
    e.bus().write8(0xff40, 0); e.bus().write8(0xffff, 0); e.bus().write8(0xff0f, 0);
    if (fast) {
        e.bus().write8(0xff4d, 1); (void)e.step();
        while (e.cpu().debug_speed_switch_cycles_remaining()) (void)e.step();
        (void)e.step();
    }
    auto r = e.cpu().registers(); r.pc = 0x200; e.set_cpu_registers(r);
    return e;
}
void arm(gameboy::MemoryBus& b, bool hblank) {
    for (unsigned i = 0; i < 32; ++i) b.write8(0xc000 + i, 0x40 + i);
    b.write8(0xff4f, 1); b.write8(0xff51, 0xc0); b.write8(0xff52, 0);
    b.write8(0xff53, 0x10); b.write8(0xff54, 0);
    b.write8(0xff55, hblank ? 0x81 : 1);
}
void fetch(void* p, std::uint16_t, std::uint8_t) noexcept { ++*static_cast<unsigned*>(p); }
void halt_gates_blocks(bool fast, gameboy::HardwareModel model, bool ime) {
    auto e = make(fast, model); auto& b = e.bus();
    if (ime) {
        auto r = e.cpu().registers(); r.pc = 0x210; e.set_cpu_registers(r);
        (void)e.step(); (void)e.step(); r = e.cpu().registers(); r.pc = 0x200; e.set_cpu_registers(r);
    }
    b.write8(0xff40, 0x91);
    while (b.debug_ppu_scanline() != 1 || b.debug_ppu_dot() < 8) b.tick(1);
    arm(b, true);
    (void)e.step(); check(e.cpu().halted(), "HALT is entered before the first eligible HBlank");
    auto clone = make(fast, model); clone.load_state(e.save_state());
    auto control = make(fast, model); control.load_state(e.save_state());
    // The clock control has no DMA request, but exactly the same peripherals.
    control.bus().write8(0xff55, 0);
    unsigned fetches = 0; e.debug_set_cpu_instruction_observer(fetch, &fetches);
    const auto start = b.debug_normalized_clocks();
    for (unsigned i = 0; i < (fast ? 500U : 250U); ++i) {
        const auto total = e.cpu().total_cycles(), clock = b.debug_normalized_clocks();
        check(e.step() == 4 && e.cpu().total_cycles() - total == 4 &&
              b.debug_normalized_clocks() - clock == (fast ? 4U : 8U),
              "HALT clocks have no spurious HBlank DMA hold");
        check(clone.step() == 4, "restored HALT has identical elapsed clocks");
        control.bus().tick(4);
        check(e.cpu().halted() && e.cpu().registers().pc == 0x201 && fetches == 0 &&
              b.read8(0xff55) == 1 && b.debug_read_vram(1, 0x1000) == 0,
              "HALT inhibits new HBlank blocks without executing or changing DMA data/status");
        check(b.debug_divider_counter() == control.bus().debug_divider_counter() &&
              b.debug_apu_clock_state() == control.bus().debug_apu_clock_state() &&
              b.debug_ppu_scanline() == control.bus().debug_ppu_scanline() &&
              b.debug_ppu_dot() == control.bus().debug_ppu_dot(),
              "HALT gating leaves divider, APU and PPU progression intact");
    }
    check(b.debug_normalized_clocks() - start == 2000 && e.save_state() == clone.save_state(),
          "HALT remains deterministic across multiple HBlanks and a state round trip");
    b.write8(0xffff, 4); b.write8(0xff0f, 4); // Wake away from the HBlank boundary.
    clone.bus().write8(0xffff, 4); clone.bus().write8(0xff0f, 4);
    const auto pc = e.cpu().registers().pc;
    const auto wake = e.step(); check(clone.step() == wake, "restored HALT wakes identically");
    check(!e.cpu().halted() && e.cpu().registers().pc == (ime ? 0x50 : pc + 1) &&
          (ime ? !(b.read8(0xff0f) & 4) : (b.read8(0xff0f) & 4)),
          "HALT wake services an enabled IME once, or preserves IF with IME off");
    for (unsigned i = 0; i < 600; ++i) {
        check(e.step() == clone.step(), "resumed DMA execution has identical elapsed clocks");
        if (i % 100 == 99) check(e.save_state() == clone.save_state(), "resumed HBlank transfers replay exactly");
    }
    check(b.read8(0xff55) == 0xff && b.debug_read_vram(1, 0x101f) == 0x5f,
          "pending HBlank blocks resume after HALT wake and finish without deadlock");
}
void general_dma_precedes_halt(bool fast, gameboy::HardwareModel model) {
    auto e = make(fast, model); auto& b = e.bus(); arm(b, false);
    unsigned fetches = 0; e.debug_set_cpu_instruction_observer(fetch, &fetches);
    const unsigned ticks = fast ? 132 : 136;
    for (unsigned i = 0; i < ticks / (fast ? 4U : 8U); ++i) {
        check(e.step() == 4 && !e.cpu().halted() && e.cpu().registers().pc == 0x200 && fetches == 0,
              "GDMA blocks the HALT opcode fetch until all bytes complete");
    }
    check(b.read8(0xff55) == 0xff && e.step() == 4 && e.cpu().halted() && fetches == 1,
          "HALT executes once after GDMA release");
}
void ordinary_stop_clock_domain(bool fast, gameboy::HardwareModel model) {
    auto e = make(fast, model); auto& b = e.bus();
    auto r = e.cpu().registers(); r.pc = 0x100; e.set_cpu_registers(r);
    (void)e.step(); check(e.cpu().stopped(), "unprepared STOP enters the ordinary stopped state");
    b.write8(0xff40, 0x91);
    while (b.debug_ppu_scanline() != 1 || b.debug_ppu_dot() < 8) b.tick(1);
    arm(b, true);
    auto clone = make(fast, model); clone.load_state(e.save_state());
    const auto clock = b.debug_normalized_clocks(), total = e.cpu().total_cycles();
    const auto div = b.debug_divider_counter(); const auto apu = b.debug_apu_clock_state();
    for (unsigned i = 0; i < 20; ++i) {
        check(e.step() == 4 && clone.step() == 4 && e.cpu().stopped(), "STOP polling remains bounded");
    }
    check(b.debug_normalized_clocks() == clock && b.debug_divider_counter() == div &&
          b.debug_apu_clock_state() == apu && b.read8(0xff55) == 1 &&
          e.cpu().total_cycles() - total == 80 && e.save_state() == clone.save_state(),
          "ordinary STOP polling credits CPU budget while oscillator-domain clocks and pending HDMA remain frozen");
    // This preserves the existing STOP host-budget convention, not a claim
    // that hardware executed 80 clocks while its oscillator was stopped.
}
void legacy_suspension(bool fast, gameboy::HardwareModel model, unsigned kind) {
    auto e = make(fast, model); auto& b = e.bus();
    auto r = e.cpu().registers(); r.pc = kind == 0 ? 0x200 : 0x100; e.set_cpu_registers(r);
    if (kind == 2) b.write8(0xff4d, 1);
    (void)e.step();
    b.write8(0xff40, 0x91);
    while (b.debug_ppu_scanline() != 1 || b.debug_ppu_dot() < 8) b.tick(1);
    arm(b, true); const auto saved = e.save_state();
    for (unsigned version : {44U, 45U, 46U}) {
        auto old = saved;
        if (version == 44) {
            auto payload = gameboy::save_state_container::decode(saved, e.rom_fingerprint()).payload;
            payload.resize(payload.size() - 4);
            old = gameboy::save_state_container::encode(e.rom_fingerprint(), payload);
        }
        old[8] = static_cast<std::uint8_t>(version);
        auto replay = make(fast, model), current = make(fast, model);
        replay.load_state(old); current.load_state(saved);
        check(replay.save_state() == saved, "legacy suspension and waiting DMA retain their v47 representation");
        for (unsigned i = 0; i < 150; ++i) {
            check(replay.step() == current.step(), "legacy HALT/STOP/switch accounting replays exactly");
            if (i % 50 == 49) check(replay.save_state() == current.save_state(),
                                      "legacy suspension preserves peripheral, IRQ, DMA and total-cycle state");
        }
    }
}
void halt_bug_is_not_halt(bool fast, gameboy::HardwareModel model) {
    auto e = make(fast, model); auto& b = e.bus();
    b.write8(0xff40, 0x91);
    while (b.debug_ppu_scanline() != 1 || b.debug_ppu_dot() < 8) b.tick(1);
    arm(b, true); b.write8(0xffff, 4); b.write8(0xff0f, 4);
    (void)e.step(); check(!e.cpu().halted(), "buffered IRQ with IME off triggers the HALT bug instead of HALT");
    check(e.step() == 4 && e.cpu().registers().pc == 0x201,
          "HALT bug suppresses one PC increment without inhibiting HBlank requests");
    for (unsigned i = 0; i < 600; ++i) (void)e.step();
    check(b.read8(0xff55) == 0xff && b.debug_read_vram(1, 0x101f) == 0x5f,
          "HALT-bug execution permits both scheduled blocks to complete");
}
void active_dma_suspension_replay(bool fast, gameboy::HardwareModel model, unsigned kind, bool hblank) {
    auto e = make(fast, model); auto& b = e.bus();
    if (kind != 0) {
        auto r = e.cpu().registers(); r.pc = kind == 1 ? 0x200 : 0x100; e.set_cpu_registers(r);
        if (kind == 3) b.write8(0xff4d, 1);
        (void)e.step();
    }
    // Construct a representable suspension/active-byte combination through
    // host test hooks. A stopped CPU cannot itself write FF55. This verifies
    // codec/step ordering, not a physical way to initiate DMA from STOP.
    arm(b, hblank); b.tick(1);
    b.write8(0xffff, 4); b.write8(0xff0f, 4);
    auto clone = make(fast, model); clone.load_state(e.save_state());
    const auto pc = e.cpu().registers().pc;
    const auto remaining = e.cpu().debug_speed_switch_cycles_remaining();
    unsigned fetches = 0, steps = 0; e.debug_set_cpu_instruction_observer(fetch, &fetches);
    const auto active = [&] { const auto state = e.save_state(); return state[state.size() - 4] != 0; };
    while (active()) {
        const auto total = e.cpu().total_cycles(), clock = b.debug_normalized_clocks();
        const auto div = b.debug_divider_counter();
        check(e.step() == 4 && clone.step() == 4 && ++steps < 40,
              "partial active DMA is bounded through every CPU suspension state");
        check(e.cpu().total_cycles() - total == 4 &&
              b.debug_normalized_clocks() - clock == (b.double_speed() ? 4U : 8U) &&
              static_cast<std::uint16_t>(b.debug_divider_counter() - div) == 4,
              "active DMA advances CPU accounting and divider exactly once");
        check(e.cpu().registers().pc == pc && fetches == 0 &&
              e.cpu().debug_speed_switch_cycles_remaining() == remaining && (b.read8(0xff0f) & 4) &&
              e.save_state() == clone.save_state(),
              "active byte holds preserve PC, suspension countdown, pending IRQ and full state continuation");
    }
    check(b.debug_read_vram(1, 0x100f) == 0x4f &&
          b.debug_read_vram(1, 0x101f) == (hblank ? 0 : 0x5f),
          "active HDMA releases after one block while GDMA completes the entire request");
}
}
int main() {
    try {
        for (auto model : {gameboy::HardwareModel::cgb_c, gameboy::HardwareModel::cgb_e})
        for (bool fast : {false, true}) {
            for (bool ime : {false, true}) halt_gates_blocks(fast, model, ime);
            general_dma_precedes_halt(fast, model); ordinary_stop_clock_domain(fast, model);
            halt_bug_is_not_halt(fast, model);
            for (unsigned kind : {0U, 1U, 2U}) legacy_suspension(fast, model, kind);
            for (unsigned kind : {0U, 1U, 2U, 3U}) for (bool hblank : {false, true})
                active_dma_suspension_replay(fast, model, kind, hblank);
        }
    } catch (const std::exception& error) { std::cerr << error.what() << '\n'; return 1; }
}
