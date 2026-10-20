// SPDX-License-Identifier: GPL-3.0-or-later
// Unit-level timing/replay companion to the hash-pinned physical V2 ROMs.
// This is a separately labeled post-boot diagnostic; the Python hardware
// contract also runs the exact cartridge binaries from PC0.
#include "gameboy/emulator.hpp"
#include "save_state_container.hpp"
#include "save_state_dma_test_helpers.hpp"
#include <iostream>
#include <stdexcept>
#include <vector>

namespace {
void require(bool ok, const char* text) { if (!ok) throw std::runtime_error(text); }
std::vector<std::uint8_t> image() {
    std::vector<std::uint8_t> r(32768);
    r[0x143] = 0xc0;
    r[0x100] = 0x10; // Owned STOP setup for the double-speed controls.
    r[0x200] = 0x76; r[0x201] = 0xf0; r[0x202] = 0x55; r[0x203] = 0x22;
    r[0x210] = 0xfb; // EI; NOP, isolated from the timer epoch.
    return r;
}
gameboy::Emulator make(gameboy::HardwareModel model) {
    return gameboy::Emulator{gameboy::Cartridge{image()}, model};
}
void pc(gameboy::Emulator& e, unsigned address) {
    auto r = e.cpu().registers(); r.pc = address; r.sp = 0xfffe; r.h = 0xc0; r.l = 0;
    e.set_cpu_registers(r);
}
unsigned step(gameboy::Emulator& e) {
    const auto cpu = e.cpu().total_cycles();
    const auto clocks = e.bus().debug_normalized_clocks();
    const auto div = e.bus().debug_divider_counter();
    const bool fast = e.bus().double_speed();
    const auto n = e.step();
    require(e.cpu().total_cycles() - cpu == n, "step and CPU total include recognition exactly once");
    require(e.bus().debug_normalized_clocks() - clocks == n * (fast ? 1 : 2), "recognition uses the correct clock domain");
    require(static_cast<std::uint16_t>(e.bus().debug_divider_counter() - div) == n, "DIV advances throughout recognition and dispatch");
    return n;
}
void setup(gameboy::Emulator& e, bool fast, bool ime, unsigned phase) {
    e.bus().write8(0xff40, 0); e.bus().write8(0xff07, 0);
    if (fast) {
        e.bus().write8(0xff4d, 1); (void)e.step();
        while (e.cpu().debug_speed_switch_cycles_remaining()) (void)e.step();
        (void)e.step();
    }
    if (ime) { pc(e, 0x210); (void)e.step(); (void)e.step(); }
    pc(e, 0x200);
    e.bus().write8(0xfff0, 0xa6); e.bus().write8(0xffff, 4); e.bus().write8(0xff0f, 0);
    e.bus().write8(0xff04, 0); e.bus().write8(0xff06, 0);
    e.bus().write8(0xff05, 255); e.bus().write8(0xff07, 5);
    e.bus().tick(4 + phase * 4); // P1/2/3 put the HALT read at divider 12/16/20.
}
void replay(gameboy::Emulator& e, gameboy::HardwareModel model) {
    const auto saved = e.save_state(); auto copy = make(model); copy.load_state(saved);
    require(copy.save_state() == saved, "native recognition state round-trips");
    for (unsigned i = 0; i < 8; ++i) {
        require(step(e) == step(copy), "replayed recognition returns identical cycles");
        require(e.save_state() == copy.save_state(), "timer, CPU and peripherals replay byte-identically");
    }
    e.load_state(saved);
}
void phases(gameboy::HardwareModel model, bool fast, bool ime, unsigned phase) {
    auto e = make(model); setup(e, fast, ime, phase);
    replay(e, model); // Before HALT, including the pending timer-overflow boundary.
    (void)step(e); replay(e, model);
    if (ime) {
        for (unsigned guard = 0; e.cpu().registers().pc != 0x50; ++guard) {
            require(guard < 8, "timer dispatch reaches vector without executing successor");
            (void)step(e); replay(e, model); // Overflow, reload, recognition and completed IRQ entry.
        }
        require(e.bus().read16(e.cpu().registers().sp) == (phase == 1 ? 0x201 : 0x200),
                "physical phase boundary pushes successor only for the fully retired HALT");
    } else {
        for (unsigned guard = 0; e.cpu().registers().a != (phase == 1 ? 255 : 166); ++guard) {
            require(guard < 8, "operand witness completes"); (void)step(e); replay(e, model);
        }
        require(e.cpu().registers().pc == (phase == 1 ? 0x203 : 0x202),
                "HALT recognition controls the repeated immediate address");
    }
    replay(e, model);
}
void legacy_and_rejection(gameboy::HardwareModel model, bool fast) {
    auto e = make(model); setup(e, fast, false, 2); require(step(e) == 4, "HALT opcode retains four clocks");
    const auto saved = e.save_state();
    const auto decoded = gameboy::save_state_container::decode(saved, e.rom_fingerprint());
    require(decoded.version == 49 && decoded.payload.back() == 1, "fresh HALT phase is serialized explicitly");
    auto conservative = decoded.payload; conservative.back() = 0;
    const auto control = gameboy::save_state_container::encode(e.rom_fingerprint(), conservative);
    for (unsigned version : {48U, 47U, 46U, 45U, 44U}) {
        auto old = dma_test::legacy(control, e.rom_fingerprint(), version);
        auto a = make(model), b = make(model); a.load_state(control); b.load_state(old);
        require(a.save_state() == b.save_state(), "legacy default is explicit already-entered HALT");
        for (unsigned i = 0; i < 8; ++i) require(step(a) == step(b), "legacy continuation is deterministic");
        require(a.save_state() == b.save_state(), "legacy peripheral/CPU replay is identical to its conservative control");
    }
    auto native = make(model), old = make(model); native.load_state(saved);
    old.load_state(dma_test::legacy(control, e.rom_fingerprint(), 48));
    (void)native.step(); (void)old.step(); (void)old.step();
    require(native.cpu().registers().a == 0xa6 && old.cpu().registers().a == 0xff,
            "v48 lacks the information needed to reproduce the fresh-HALT boundary");
    for (unsigned mutation : {0U, 1U, 2U, 3U, 4U}) {
        auto bad = decoded.payload;
        if (mutation == 0) bad.back() = 2;
        else if (mutation == 1) bad[13] = 0; // Running CPU.
        else if (mutation == 2) bad[14] = 1; // STOP and pending HALT cannot coexist.
        else if (mutation == 3) bad[15] = 1; // An established HALT bug has no entry phase.
        else bad[bad.size() - 15] = 1; // Speed-switch resumption cannot coexist with HALT.
        bool rejected = false;
        try { e.load_state(gameboy::save_state_container::encode(e.rom_fingerprint(), bad)); }
        catch (const gameboy::SaveStateError&) { rejected = true; }
        require(rejected && e.save_state() == saved, "invalid recognition state rejects transactionally");
    }
}
void non_native_rejection() {
    for (auto model : {gameboy::HardwareModel::dmg, gameboy::HardwareModel::cgb_c,
                       gameboy::HardwareModel::cgb_e}) {
        auto rom = image(); rom[0x143] = 0; // DMG cartridge, including CGB compatibility mode.
        gameboy::Emulator e{gameboy::Cartridge{rom}, model};
        e.bus().write8(0xffff, 0); e.bus().write8(0xff0f, 0); pc(e, 0x200);
        require(e.step() == 4 && e.cpu().halted(), "non-native HALT retains its existing entry path");
        const auto saved = e.save_state();
        auto payload = gameboy::save_state_container::decode(saved, e.rom_fingerprint()).payload;
        require(payload.back() == 0, "non-native HALT never invents a CGB recognition phase");
        payload.back() = 1;
        bool rejected = false;
        try { e.load_state(gameboy::save_state_container::encode(e.rom_fingerprint(), payload)); }
        catch (const gameboy::SaveStateError&) { rejected = true; }
        require(rejected && e.save_state() == saved, "non-native recognition rejects transactionally");
    }
}
}
int main() {
    try {
        non_native_rejection();
        for (auto model : {gameboy::HardwareModel::cgb_c, gameboy::HardwareModel::cgb_e})
            for (bool fast : {false, true}) {
                for (bool ime : {false, true}) for (unsigned phase : {1U, 2U, 3U}) phases(model, fast, ime, phase);
                legacy_and_rejection(model, fast);
            }
        std::cout << "24 physical-boundary phase controls, native replay, explicit v44-v48 defaults and rejection checks pass\n";
    } catch (const std::exception& error) { std::cerr << error.what() << '\n'; return 1; }
}
