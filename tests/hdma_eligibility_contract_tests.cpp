// SPDX-License-Identifier: GPL-3.0-or-later
// Observable FF55/VRAM/clock tests. Private eligibility state is examined only
// in the serialization audit, never substituted for transfer observations.
#include "gameboy/emulator.hpp"
#include "save_state_dma_test_helpers.hpp"
#include <iostream>
#include <stdexcept>

namespace {
void check(bool ok, const char* why) { if (!ok) throw std::runtime_error(why); }
std::vector<std::uint8_t> image() {
    std::vector<std::uint8_t> r(32768); r[0x143] = 0xc0;
    r[0x100] = 0x10; r[0x110] = 0xfb; r[0x800] = 0x76;
    r[0x48] = r[0x50] = 0xd9;
    return r;
}
gameboy::Emulator make(bool fast, bool ime, gameboy::HardwareModel model) {
    gameboy::Emulator e{gameboy::Cartridge{image()}, model};
    e.bus().write8(0xff40, 0); e.bus().write8(0xffff, 0); e.bus().write8(0xff0f, 0); e.bus().write8(0xff07, 0);
    if (fast) {
        e.bus().write8(0xff4d, 1); (void)e.step();
        while (e.cpu().debug_speed_switch_cycles_remaining()) (void)e.step();
        (void)e.step();
    }
    if (ime) {
        auto r = e.cpu().registers(); r.pc = 0x110; e.set_cpu_registers(r);
        (void)e.step(); (void)e.step();
    }
    e.bus().write8(0xff40, 0x91);
    for (unsigned guard = 0; e.bus().debug_ppu_scanline() != 1 || e.bus().debug_ppu_dot() < 8; ++guard) {
        check(guard < 1000, "LCD setup is bounded"); e.bus().tick(1);
    }
    return e;
}
unsigned step(gameboy::Emulator& e) {
    const auto clock = e.bus().debug_normalized_clocks(), total = e.cpu().total_cycles();
    const auto div = e.bus().debug_divider_counter(); const bool fast = e.bus().double_speed();
    const auto n = e.step();
    check(e.cpu().total_cycles() - total == n && e.bus().debug_normalized_clocks() - clock == n * (fast ? 1U : 2U) &&
          static_cast<std::uint16_t>(e.bus().debug_divider_counter() - div) == n,
          "one CPU step accounts once for fetch, entry and all DMA suspension clocks");
    return n;
}
void pc(gameboy::Emulator& e, unsigned value) { auto r = e.cpu().registers(); r.pc = value; e.set_cpu_registers(r); }
void arm(gameboy::MemoryBus& b, unsigned blocks = 2, unsigned offset = 0, bool fill = true) {
    for (unsigned i = 0; i < 32; ++i) {
        b.write8(0xc000 + i, fill ? 0x40 + i : 0);
        b.debug_write_vram(1, 0x1000 + i, 0);
    }
    b.write8(0xff4f, 1); b.write8(0xff51, 0xc0); b.write8(0xff52, offset);
    b.write8(0xff53, 0x10); b.write8(0xff54, offset); b.write8(0xff55, 0x80 | (blocks - 1));
}
void halt(gameboy::Emulator& e) {
    e.bus().write8(0xff07, 0); e.bus().write8(0xff0f, 0);
    pc(e, 0x800); (void)step(e); check(e.cpu().halted(), "real HALT enters without a pending interrupt");
}
void until(gameboy::Emulator& e, unsigned dot) {
    for (unsigned guard = 0; e.bus().debug_ppu_dot() < dot; ++guard) {
        check(guard < 300 && e.bus().debug_ppu_scanline() == 1, "scanline setup is bounded"); (void)step(e);
    }
}
void timer(gameboy::Emulator& e, unsigned ie = 4) {
    auto& b = e.bus(); b.write8(0xff04, 0); b.write8(0xff05, 0xff); b.write8(0xff06, 0); b.write8(0xff07, 5);
    b.write8(0xff0f, 0); b.write8(0xffff, ie);
    for (unsigned i = 0; i < 5; ++i) check(step(e) == 4 && e.cpu().halted(), "timer reload leaves the current HALT idle step intact");
    check((b.read8(0xff0f) & 4) != 0, "the four-clock timer pipeline requests IF before wake-up sampling");
}
void replay(gameboy::Emulator& e, gameboy::HardwareModel model) {
    auto restored = make(false, false, model); restored.load_state(e.save_state());
    const auto saved = e.save_state();
    auto original = make(false, false, model); original.load_state(saved);
    for (unsigned i = 0; i < 24; ++i) check(step(original) == step(restored), "restored eligibility preserves elapsed instruction and hold clocks");
    check(original.save_state() == restored.save_state(), "native opportunity, timer, PPU, CPU and DMA replay exactly");
}
void resume(gameboy::Emulator& e, bool ime, bool transfer,
            gameboy::HardwareModel model = gameboy::HardwareModel::cgb_e) {
    const bool fast = e.bus().double_speed();
    if (ime) {
        check(step(e) == 20 && e.cpu().registers().pc == 0x50, "deferred HBlank does not alter the existing IRQ entry sequence");
        replay(e, model); // Qualified grant survives save/load after IRQ entry, before handler fetch.
        const auto n = step(e);
        check(n == 16 + (transfer ? (fast ? 68U : 36U) : 0U) && e.cpu().registers().pc == 0x801,
              "handler fetch consumes at most one deferred block before RETI executes");
    } else {
        const auto n = step(e);
        if (n != 4 + (transfer ? (fast ? 68U : 36U) : 0U) || e.cpu().registers().pc != 0x802) std::cerr << "resume cycles=" << n << " pc=" << e.cpu().registers().pc << " expected_transfer=" << transfer << " ly=" << +e.bus().debug_ppu_scanline() << " dot=" << e.bus().debug_ppu_dot() << "\n";
        check(n == 4 + (transfer ? (fast ? 68U : 36U) : 0U) && e.cpu().registers().pc == 0x801 + 1,
              "IME-off resumed opcode waits for exactly one block or none");
    }
}
void one_block(const gameboy::MemoryBus& b) {
    check(b.read8(0xff55) == 0 && b.debug_read_vram(1, 0x1000) == 0x40 && b.debug_read_vram(1, 0x100f) == 0x4f &&
          b.debug_read_vram(1, 0x1010) == 0, "exactly one block is visible, and the second block is still pending");
}
void repeated(bool fast, bool ime, gameboy::HardwareModel model, unsigned ie) {
    auto e = make(fast, ime, model); arm(e.bus()); halt(e); until(e, 248);
    replay(e, model); timer(e, ie); replay(e, model);
    if (!(ie & 4)) {
        for (unsigned i = 0; i < 4; ++i) check(step(e) == 4 && e.cpu().halted(), "masked timer IF cannot consume a pending HBlank opportunity");
        e.bus().write8(0xffff, 4);
    }
    resume(e, ime, true, model); one_block(e.bus()); replay(e, model);
    halt(e); timer(e); resume(e, ime, false, model); one_block(e.bus());
    check(e.bus().debug_ppu_scanline() == 1, "both wake-ups finish in the same physical HBlank");
    replay(e, model);
}
void expiry(bool fast, bool ime, gameboy::HardwareModel model) {
    // Adjacent m0unhalt_2 hardware inputs qualify a grant sampled before
    // physical HBlank ends, even when its first data byte follows line wrap.
    for (bool before_boundary : {true, false}) {
        auto e = make(fast, ime, model); arm(e.bus()); halt(e);
        until(e, before_boundary ? (fast ? 444 : 432) : (fast ? 448 : 436)); timer(e);
        replay(e, model); resume(e, ime, before_boundary, model);
        check(e.bus().debug_ppu_scanline() == 2, "boundary wake/dispatch advances into the next line");
        if (before_boundary) one_block(e.bus());
        else check(e.bus().read8(0xff55) == 1 && e.bus().debug_read_vram(1, 0x1000) == 0,
                   "a wake after physical HBlank expiry cannot obtain an old grant");
        replay(e, model);
    }
}
void active_crossing(bool fast, gameboy::HardwareModel model) {
    auto e = make(fast, false, model); arm(e.bus()); halt(e); until(e, fast ? 440 : 428); timer(e);
    resume(e, false, true); one_block(e.bus());
    check(e.bus().debug_ppu_scanline() == 2, "a consumed block finishes across the scanline boundary instead of being cancelled");
    replay(e, model);
}
void cancel_and_lcd(bool fast, bool ime, gameboy::HardwareModel model, bool lcd) {
    auto e = make(fast, ime, model); arm(e.bus()); halt(e); until(e, 300);
    // Host construction checks state cleanup, not CPU software writing IO
    // while HALTed. The paired ROMs exercise actual IRQ stack writes to IO.
    e.bus().write8(lcd ? 0xff40 : 0xff55, 0); timer(e); resume(e, ime, false, model);
    check(e.bus().debug_read_vram(1, 0x1000) == 0 && e.bus().read8(0xff55) == (lcd ? 1 : 0x80),
          "LCD disable or cancellation cannot reuse a stale HBlank notification");
    replay(e, model);
}
void invalid_contexts(bool fast, gameboy::HardwareModel model) {
    for (unsigned kind : {0U, 1U, 2U}) {
        auto e = make(fast, false, model); auto& b = e.bus(); arm(b);
        if (kind == 0) b.write8(0xff55, 0); // Canceled transfer.
        if (kind == 1) b.write8(0xff40, 0); // LCD-off waiting transfer.
        if (kind == 2) {
            unsigned guard = 0;
            while (e.save_state()[dma_test::phase_offset(e.save_state())] == 0) {
                check(++guard < 1000, "active-block setup is bounded"); b.tick(1);
            }
        }
        const auto saved = e.save_state();
        auto payload = gameboy::save_state_container::decode(saved, e.rom_fingerprint()).payload;
        check(payload[payload.size() - 2] == 0, "fixture starts without a grant");
        payload[payload.size() - 2] = 1;
        const auto invalid = gameboy::save_state_container::encode(e.rom_fingerprint(), payload);
        bool rejected = false;
        try { e.load_state(invalid); } catch (const gameboy::SaveStateError&) { rejected = true; }
        check(rejected && e.save_state() == saved,
              "canceled, LCD-off or active-byte-engine grant rejects atomically");
    }
}
void histories_and_legacy(bool fast, gameboy::HardwareModel model) {
    auto consumed = make(fast, false, model), missed = make(fast, false, model);
    arm(consumed.bus(), 2, 0, false); arm(missed.bus(), 1, 16, false);
    pc(consumed, 0x200); halt(missed);
    until(consumed, 348); until(missed, 348); halt(consumed); (void)step(missed);
    const auto a = consumed.save_state(), b = missed.save_state();
    auto pa = gameboy::save_state_container::decode(a, consumed.rom_fingerprint()).payload;
    auto pb = gameboy::save_state_container::decode(b, missed.rom_fingerprint()).payload;
    pa.pop_back(); pb.pop_back(); // Strip v49 CPU recognition before inspecting the v48 DMA history.
    check(pa.back() == 0 && pb.back() == 1, "the two histories have consumed and unconsumed opportunities");
    pa.pop_back(); pb.pop_back();
    if(pa!=pb){ unsigned count=0; for(unsigned i=0;i<pa.size();++i)if(pa[i]!=pb[i] && count++<20) std::cerr << "payload diff " << i << ": " << +pa[i] << "/" << +pb[i] << "\n"; std::cerr << "A total=" << consumed.cpu().total_cycles() << " dot=" << consumed.bus().debug_ppu_dot() << " B total=" << missed.cpu().total_cycles() << " dot=" << missed.bus().debug_ppu_dot() << "\n"; }
    check(pa == pb, "all pre-v48 serialized fields are identical despite different required transfer decisions");
    timer(consumed); timer(missed); resume(consumed, false, false); resume(missed, false, true);
    check(consumed.bus().read8(0xff55) == 0 && missed.bus().read8(0xff55) == 0xff,
          "native save state must retain history that PPU mode and remaining count cannot reconstruct");
    auto restored = make(fast, false, model);
    auto legacy_control = gameboy::save_state_container::decode(a, restored.rom_fingerprint()).payload;
    legacy_control.back() = 0; // V47 cannot represent v49's fresh-HALT recognition phase.
    const auto old = dma_test::legacy(gameboy::save_state_container::encode(restored.rom_fingerprint(), legacy_control), restored.rom_fingerprint(), 47);
    restored.load_state(old); timer(restored); resume(restored, false, false);
    check(restored.bus().read8(0xff55) == 0, "v47 load conservatively invents no current-HBlank opportunity");
    auto waiting = make(fast, false, model); waiting.load_state(b); replay(waiting, model);
    auto malformed = gameboy::save_state_container::decode(a, waiting.rom_fingerprint()).payload;
    malformed[malformed.size() - 2] = 2; const auto bad = gameboy::save_state_container::encode(waiting.rom_fingerprint(), malformed);
    const auto before = waiting.save_state(); bool rejected = false;
    try { waiting.load_state(bad); } catch (const gameboy::SaveStateError&) { rejected = true; }
    check(rejected && waiting.save_state() == before, "malformed eligibility fails atomically");
}
}
int main() {
    try {
        for (auto model : {gameboy::HardwareModel::cgb_c, gameboy::HardwareModel::cgb_e}) for (bool fast : {false, true}) {
            std::cerr << "model=" << static_cast<unsigned>(model) << " fast=" << fast << "\n";
            for (bool ime : {false, true}) {
                std::cerr << "ime=" << ime << "\n";
                for (unsigned ie : {0U, 2U, 4U, 6U}) { std::cerr << "repeat ie=" << ie << "\n"; repeated(fast, ime, model, ie); }
                std::cerr << "expiry\n"; expiry(fast, ime, model);
                std::cerr << "cancel\n"; cancel_and_lcd(fast, ime, model, false); std::cerr << "lcd\n"; cancel_and_lcd(fast, ime, model, true);
            }
            std::cerr << "active crossing\n"; active_crossing(fast, model); std::cerr << "histories\n"; histories_and_legacy(fast, model); invalid_contexts(fast, model);
        }
        std::cout << "72 eligibility/replay controls and 12 invalid-context controls pass; distinct histories prove the v48 field is necessary\n";
    } catch (const std::exception& error) { std::cerr << error.what() << '\n'; return 1; }
    return 0;
}
