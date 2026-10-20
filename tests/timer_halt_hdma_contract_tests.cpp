// SPDX-License-Identifier: GPL-3.0-or-later
// Timer overflow/IF/HALT boundaries and deterministic replay. This contract
// deliberately does not qualify the unresolved same-HBlank DMA arbitration.
#include "gameboy/emulator.hpp"
#include "save_state_container.hpp"
#include "save_state_dma_test_helpers.hpp"
#include <iostream>
#include <stdexcept>
#include <vector>

namespace {
void check(bool ok, const char* message) { if (!ok) throw std::runtime_error(message); }
std::vector<std::uint8_t> rom() {
    std::vector<std::uint8_t> r(32768); r[0x143] = 0xc0;
    r[0x100] = 0x10; r[0x200] = 0xfb; r[0x210] = 0x76;
    r[0x50] = 0xd9; // RETI
    return r;
}
gameboy::Emulator make(gameboy::HardwareModel model) {
    return gameboy::Emulator{gameboy::Cartridge{rom()}, model};
}
void replay(gameboy::Emulator& e, gameboy::HardwareModel model, bool legacy) {
    const auto saved = e.save_state();
    legacy = legacy && saved[dma_test::phase_offset(saved)] == 0;
    for (unsigned version : {49U, 48U, 47U, 46U, 45U, 44U}) {
        if (!legacy && version < 47) continue;
        auto control = saved;
        if (version < 49) {
            auto payload = gameboy::save_state_container::decode(control, e.rom_fingerprint()).payload;
            payload.back() = 0; // Explicit already-entered-HALT legacy control.
            control = gameboy::save_state_container::encode(e.rom_fingerprint(), payload);
        }
        if (version < 48) {
            // V47 and older never stored this history. Their explicit control
            // has no pending opportunity, even if mode-zero readback agrees.
            auto payload = gameboy::save_state_container::decode(control, e.rom_fingerprint()).payload;
            payload[payload.size() - 2] = 0;
            control = gameboy::save_state_container::encode(e.rom_fingerprint(), payload);
        }
        const auto state = version == 49 ? saved : dma_test::legacy(control, e.rom_fingerprint(), version);
        auto a = make(model), b = make(model); a.load_state(control); b.load_state(state);
        check(a.save_state() == b.save_state(), "timer/HALT legacy state retains its native representation");
        for (unsigned i = 0; i < 64; ++i)
            check(a.step() == b.step(), "timer/HALT/DMA replay returns identical elapsed clocks");
        check(a.save_state() == b.save_state(), "timer pipeline, IF, suspension and DMA replay byte-identically");
    }
}
struct Observation { unsigned fetches{}, irqs{}; std::uint16_t first{}; };
void fetched(void* p, std::uint16_t pc, std::uint8_t) noexcept {
    auto& o = *static_cast<Observation*>(p); if (!o.fetches++) o.first = pc;
}
void irq(void* p, std::uint16_t, std::uint8_t, bool) noexcept { ++static_cast<Observation*>(p)->irqs; }
unsigned step(gameboy::Emulator& e) {
    const auto cpu = e.cpu().total_cycles(), clocks = e.bus().debug_normalized_clocks();
    const auto div = e.bus().debug_divider_counter(); const bool fast = e.bus().double_speed();
    const auto cycles = e.step();
    check(e.cpu().total_cycles() - cpu == cycles &&
          e.bus().debug_normalized_clocks() - clocks == cycles * (fast ? 1U : 2U) &&
          static_cast<std::uint16_t>(e.bus().debug_divider_counter() - div) == cycles,
          "elapsed CPU budget, normalized time and DIV include every hold exactly once");
    return cycles;
}
void run(gameboy::HardwareModel model, bool fast, bool ime, bool active, bool masked, unsigned phase) {
    auto e = make(model); auto& b = e.bus();
    b.write8(0xff40, 0); b.write8(0xff07, 0); b.write8(0xffff, 0); b.write8(0xff0f, 0);
    if (fast) {
        b.write8(0xff4d, 1); (void)e.step();
        while (e.cpu().debug_speed_switch_cycles_remaining()) (void)e.step();
        (void)e.step();
    }
    auto r = e.cpu().registers(); r.pc = 0x200; e.set_cpu_registers(r);
    if (ime) { (void)e.step(); (void)e.step(); }
    r = e.cpu().registers(); r.pc = 0x210; e.set_cpu_registers(r);
    b.write8(0xff40, 0x91);
    for (unsigned guard = 0; b.debug_ppu_scanline() != 1 || b.debug_ppu_dot() < 8; ++guard) {
        check(guard < 1000, "LCD reaches the authored setup boundary"); b.tick(1);
    }
    if (active) {
        for (unsigned i = 0; i < 32; ++i) b.write8(0xc000 + i, 0x40 + i);
        b.write8(0xff4f, 1); b.write8(0xff51, 0xc0); b.write8(0xff52, 0);
        b.write8(0xff53, 0x10); b.write8(0xff54, 0); b.write8(0xff55, 0x81);
    }
    (void)e.step(); check(e.cpu().halted(), "HALT enters before the HBlank notification");
    while (b.debug_ppu_dot() < 300) check(step(e) == 4, "HALT advances without starting HDMA");
    check(b.debug_ppu_scanline() == 1 && b.debug_ppu_mode() == 0, "timer witness starts inside HBlank");
    b.write8(0xff04, 0); b.tick(phase); // Host setup of all four timer sub-cycle alignments.
    b.write8(0xff05, 0xff); b.write8(0xff06, 0x5a); b.write8(0xff07, 5);
    b.write8(0xff0f, 0); b.write8(0xffff, masked ? 0 : 4);
    Observation o; e.debug_set_cpu_instruction_observer(fetched, &o); e.debug_set_cpu_interrupt_observer(irq, &o);
    replay(e, model, true);
    for (unsigned elapsed = 4; elapsed <= 20; elapsed += 4) {
        check(step(e) == 4 && e.cpu().halted() && o.fetches == 0 && o.irqs == 0,
              "overflow and IF request do not execute an instruction in the HALT idle step");
        if (elapsed < 16 - phase)
            check(b.read8(0xff05) == 0xff && !(b.read8(0xff0f) & 4), "TIMA waits for the falling edge");
        else if (elapsed < 20 - phase)
            check(b.read8(0xff05) == 0 && !(b.read8(0xff0f) & 4), "overflow is distinct from four-clock reload/IF");
        else
            check(b.read8(0xff05) == 0x5a && (b.read8(0xff0f) & 4), "TMA reload and timer IF occur after four CPU clocks");
        if (elapsed == 16 || elapsed == 20) replay(e, model, true);
        if (active) check(b.read8(0xff55) == 1 && b.debug_read_vram(1, 0x1000) == 0,
                          "HALT retains the missed HBlank block through timer reload");
    }
    if (masked) {
        for (unsigned i = 0; i < 12; ++i)
            check(step(e) == 4 && e.cpu().halted() && !o.fetches && !o.irqs,
                  "timer IF without timer IE cannot terminate HALT");
        b.write8(0xffff, 4);
    }
    (void)step(e);
    check(!e.cpu().halted() && (ime ? o.irqs == 1 : o.irqs == 0), "enabled pending IRQ wakes HALT; IME gates servicing");
    if (ime) check(e.cpu().registers().pc == 0x50 && !o.fetches && !(b.read8(0xff0f) & 4),
                   "timer entry acknowledges once and reaches vector before its first executed opcode");
    else check(o.fetches == 1 && o.first == 0x211 && (b.read8(0xff0f) & 4),
               "IME-off wake executes the suspended instruction and retains timer IF");
    replay(e, model, true);
    if (ime) { (void)step(e); check(o.fetches == 1 && o.first == 0x50, "first IME-on instruction is the timer handler"); }
    replay(e, model, true);
    // Host construction of a representable partial byte, not a claim that a
    // CPU step can be interrupted and its C++ call stack restored mid-access.
    bool partial = false;
    if (active && b.debug_ppu_mode() == 0) {
        b.write8(0xff55, 0x81); b.tick(1);
        replay(e, model, false); partial = true;
    }
    for (unsigned i = 0; i < 900 && (!active || b.read8(0xff55) != 0xff); ++i) {
        (void)step(e);
        const auto state = e.save_state();
        if (active && !partial && state[dma_test::phase_offset(state)] != 0) { replay(e, model, false); partial = true; }
        if (!active && i >= 8) break;
    }
    if (active) check(partial && b.read8(0xff55) == 0xff && b.debug_read_vram(1, 0x101f) == 0x5f,
                      "active DMA replay finishes both blocks without losing the pending operation");
}
}
int main() {
    try {
        for (auto model : {gameboy::HardwareModel::cgb_c, gameboy::HardwareModel::cgb_e})
        for (bool fast : {false, true}) for (bool ime : {false, true})
        for (bool active : {false, true}) for (bool masked : {false, true})
        for (unsigned phase : {0U, 1U, 2U, 3U}) run(model, fast, ime, active, masked, phase);
        std::cout << "128 timer/HALT/HDMA cases; native v49 and applicable v44-v48 replay pass\n";
    } catch (const std::exception& error) { std::cerr << error.what() << '\n'; return 1; }
}
