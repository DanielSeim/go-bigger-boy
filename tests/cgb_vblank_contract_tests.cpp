// SPDX-License-Identifier: GPL-3.0-or-later
#include "gameboy/emulator.hpp"
#include "save_state_container.hpp"
#include "save_state_dma_test_helpers.hpp"
#include <algorithm>
#include <iostream>
#include <vector>
namespace {
int failures;
void check(bool ok, const char* text) { if (!ok) { std::cerr << text << '\n'; ++failures; } }
std::vector<std::uint8_t> rom() {
    std::vector<std::uint8_t> r(32768); r[0x143] = 0xc0;
    r[0x100] = 0x10; r[0x110] = 0xfb; return r;
}
gameboy::Emulator make(bool fast) {
    gameboy::Emulator e{gameboy::Cartridge{rom()}, gameboy::HardwareModel::cgb_e};
    e.bus().write8(0xff40, 0);
    if (fast) {
        e.bus().write8(0xff4d, 1); (void)e.step();
        while (e.cpu().debug_speed_switch_cycles_remaining()) (void)e.step();
        (void)e.step();
    }
    return e;
}
void start(gameboy::MemoryBus& b, unsigned lyc, unsigned sources = 0x40) {
    b.write8(0xff40, 0); b.write8(0xff45, static_cast<std::uint8_t>(lyc));
    b.write8(0xff41, static_cast<std::uint8_t>(sources)); b.write8(0xff0f, 0);
    b.write8(0xff40, 0x91);
}
void test_edges_and_batching() {
    for (bool fast : {false, true}) for (bool batched : {false, true}) {
        const unsigned scale = fast ? 2 : 1;
        for (unsigned line = 145; line <= 153; ++line) {
            auto e = make(fast); auto& b = e.bus(); b.debug_set_peripheral_batch_enabled(batched);
            start(b, line); b.tick((line * 456 - 4) * scale); e.consume_frame();
            b.write8(0xff0f, 0);
            check(b.debug_ppu_scanline() == line && b.debug_ppu_dot() == 0 &&
                  (b.read8(0xff41) & 7) == 1, "native VBlank entry preserves comparison until its sample");
            b.tick(scale);
            check((b.read8(0xff41) & 7) == 5 && (b.read8(0xff0f) & 2),
                  "every native VBlank line updates coincidence and requests STAT");
            b.write8(0xff0f, 0); b.tick(7 * scale);
            check(!(b.read8(0xff0f) & 2), "a held coincidence source does not retrigger");
            b.tick(scale);
            check(((b.read8(0xff41) & 4) != 0) == (line != 153),
                  "last-line comparison releases 153 independently of physical scanline");
            check(!e.frame_ready() && b.debug_ppu_scanline() == line,
                  "comparison events neither complete a frame nor advance physical LY");
        }
        auto e = make(fast); auto& b = e.bus(); b.debug_set_peripheral_batch_enabled(batched);
        start(b, 0); b.tick((153 * 456 - 4 + 8) * scale); e.consume_frame();
        b.write8(0xff0f, 0); b.tick(scale);
        check((b.read8(0xff41) & 7) == 5 && (b.read8(0xff0f) & 2) &&
              b.read8(0xff44) == 0 && b.debug_ppu_scanline() == 153, "zero comparison rises while physical line 153 stays in VBlank");
        b.write8(0xff0f, 0); b.tick((456 - 9) * scale);
        check(b.debug_ppu_scanline() == 0 && !(b.read8(0xff0f) & 2) && !e.frame_ready(),
              "physical frame wrap retains the held zero comparison without another IRQ or frame");
        start(b, 0, 0x50); b.tick((153 * 456 - 4 + 8) * scale);
        b.write8(0xff0f, 0); b.tick(scale);
        check(!(b.read8(0xff0f) & 2), "mode-one source blocks another edge on the shared STAT line");
        b.write8(0xff40, 0); b.write8(0xff0f, 0); b.tick(200000 * scale);
        check(b.debug_ppu_scanline() == 0 && b.debug_ppu_dot() == 0 && !(b.read8(0xff0f) & 3),
              "LCD disable stops comparison and VBlank clocks");
        start(b, 152); b.tick((152 * 456 - 4 + 1) * scale);
        check((b.read8(0xff0f) & 2), "LCD restart reaches the native comparison again");
    }
}
void test_save_and_dma_irq() {
    for (bool fast : {false, true}) {
        const unsigned scale = fast ? 2 : 1;
        for (unsigned dot : {0U, 1U, 3U, 8U, 9U, 10U}) {
            auto e = make(fast); start(e.bus(), 0); e.bus().tick((153 * 456 - 4 + dot) * scale);
            const auto saved = e.save_state(); auto replay = make(fast); replay.load_state(saved);
            check(replay.save_state() == saved, "VBlank subphase survives save/load exactly");
            for (unsigned n = 0; n < 12; ++n) {
                e.bus().tick(scale); replay.bus().tick(scale);
                check(e.save_state() == replay.save_state(), "restored comparison and IF follow identical clocks");
            }
        }
        auto e = make(fast); auto& b = e.bus();
        auto r = e.cpu().registers(); r.pc = 0x110; e.set_cpu_registers(r);
        (void)e.step(); (void)e.step(); // EI; NOP.
        start(b, 0); b.tick((153 * 456 - 4) * scale);
        b.write8(0xff0f, 0); b.write8(0xffff, 2);
        b.write8(0xff51, 0xc0); b.write8(0xff52, 0); b.write8(0xff53, 0); b.write8(0xff54, 0);
        b.write8(0xff55, 0);
        const auto pc = e.cpu().registers().pc;
        for (unsigned wait = 0; wait < (fast ? 68U : 36U) / 4; ++wait) {
            (void)e.step(); check(e.cpu().registers().pc == pc, "native STAT cannot dispatch during GDMA");
        }
        check((b.read8(0xff0f) & 2) && e.step() == 20 && e.cpu().registers().pc == 0x48,
              "last-line comparison IRQ is retained and dispatched after GDMA");
    }
}
void test_last_line_lyc_writes() {
    for (bool fast : {false, true}) for (unsigned initial : {0U, 153U}) {
        auto e = make(fast); auto& b = e.bus();
        start(b, initial); b.tick((153 * 456 - 4 + 40) * (fast ? 2 : 1));
        check(b.read8(0xff44) == 0 && b.debug_ppu_scanline() == 153,
              "software LY is zero without changing the physical scanline");
        b.write8(0xff0f, 0); b.write8(0xff45, 0);
        check((b.read8(0xff41) & 4) && ((b.read8(0xff0f) & 2) != 0) == (initial != 0),
              "late LYC write uses the held zero comparator and its existing STAT line");
        b.write8(0xff0f, 0); b.write8(0xff45, 153);
        check(!(b.read8(0xff41) & 4) && !(b.read8(0xff0f) & 2),
              "writing physical 153 cannot spuriously compare equal to readable zero");
        b.write8(0xff45, 0);
        check((b.read8(0xff0f) & 2), "releasing and rearming zero creates a new STAT edge");
    }
}
void test_svbk() {
    for (const auto model : {gameboy::HardwareModel::cgb0, gameboy::HardwareModel::cgb_c,
                            gameboy::HardwareModel::cgb_e, gameboy::HardwareModel::agb}) {
        gameboy::Emulator e{gameboy::Cartridge{rom()}, model}; auto& b = e.bus();
        for (unsigned bank = 1; bank <= 7; ++bank) {
            b.write8(0xff70, static_cast<std::uint8_t>(bank)); b.write8(0xd000, static_cast<std::uint8_t>(0xa0 + bank));
        }
        for (unsigned value = 0; value < 256; ++value) {
            const auto raw = value & 7; const auto bank = raw ? raw : 1;
            b.write8(0xff70, static_cast<std::uint8_t>(value));
            check(b.read8(0xff70) == (0xf8 | raw) && b.read8(0xd000) == 0xa0 + bank &&
                  b.read8(0xf000) == 0xa0 + bank, "SVBK latch, masking and echo mapping are independent");
        }
        b.write8(0xff70, 0); b.write8(0xf000, 0x5a);
        const auto saved = e.save_state(); b.write8(0xff70, 7); e.load_state(saved);
        check(b.read8(0xff70) == 0xf8 && b.read8(0xd000) == 0x5a && e.save_state() == saved,
              "version 46 restores raw zero and aliased bank-one data");
        auto zero = gameboy::save_state_container::decode(saved, e.rom_fingerprint()).payload;
        b.write8(0xff70, 1);
        auto one = gameboy::save_state_container::decode(e.save_state(), e.rom_fingerprint()).payload;
        std::vector<std::size_t> differences;
        for (std::size_t i = 0; i < zero.size(); ++i) if (zero[i] != one[i]) differences.push_back(i);
        check(differences.size() == 1, "SVBK raw latch has one persistent authoritative field");
        if (differences.size() != 1) continue;
        auto legacy = dma_test::legacy(gameboy::save_state_container::encode(e.rom_fingerprint(), one), e.rom_fingerprint(), 45);
        e.load_state(legacy); check(b.read8(0xff70) == 0xf9 && b.read8(0xd000) == 0x5a,
                                 "version 45 retains its normalized bank-one value");
        for (unsigned bad : {0U, 8U}) {
            auto payload = one; payload[differences.front()] = static_cast<std::uint8_t>(bad);
            auto invalid = gameboy::save_state_container::encode(e.rom_fingerprint(), payload);
            if (bad == 0) invalid = dma_test::legacy(invalid, e.rom_fingerprint(), 45);
            const auto before = e.save_state(); bool rejected = false;
            try { e.load_state(invalid); } catch (const gameboy::SaveStateError&) { rejected = true; }
            check(rejected && e.save_state() == before, "invalid or historically invalid SVBK rolls back atomically");
        }
        b.write8(0xff70, 0);
        b.write8(0xff51, 0xd0); b.write8(0xff52, 0);
        b.write8(0xff53, 0); b.write8(0xff54, 0); b.write8(0xff55, 0);
        b.tick(3);
        const auto partial = e.save_state();
        b.tick(33); const auto completed = e.save_state();
        e.load_state(partial); b.tick(33);
        check(b.read8(0xff70) == 0xf8 && b.debug_read_vram(0, 0) == 0x5a &&
              e.save_state() == completed,
              "partial GDMA restores a raw-zero SVBK source and reads aliased bank-one data");
    }
}
}
int main() { test_edges_and_batching(); test_save_and_dma_irq(); test_last_line_lyc_writes(); test_svbk(); return failures ? 1 : 0; }
