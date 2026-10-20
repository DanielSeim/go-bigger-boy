// SPDX-License-Identifier: GPL-3.0-or-later
#include "gameboy/emulator.hpp"
#include "save_state_ppu.hpp"
#include <iostream>
#include <stdexcept>
#include <vector>
namespace {
void require(bool ok, const char* why) { if (!ok) throw std::runtime_error(why); }
std::vector<std::uint8_t> rom() {
    std::vector<std::uint8_t> r(32768); r[0x143] = 0xc0;
    r[0x100] = 0x10; // STOP 0; NOP.
    r[0x110] = 0xfb; // EI; NOP.
    r[0x120] = 0x76; // HALT.
    return r;
}
gameboy::Emulator make(gameboy::HardwareModel model, bool fast) {
    gameboy::Emulator e{gameboy::Cartridge{rom()}, model};
    e.bus().write8(0xff40, 0); e.bus().write8(0xffff, 0);
    if (fast) {
        e.bus().write8(0xff4d, 1); (void)e.step();
        while (e.cpu().debug_speed_switch_cycles_remaining()) (void)e.step();
        (void)e.step();
    }
    auto r = e.cpu().registers(); r.pc = 0x110; e.set_cpu_registers(r);
    (void)e.step(); (void)e.step(); // IME enabled before the measured interval.
    return e;
}
void start(gameboy::MemoryBus& b, unsigned sources = 0) {
    b.write8(0xff40, 0); b.write8(0xff41, static_cast<std::uint8_t>(sources));
    b.write8(0xff45, 144); b.write8(0xff0f, 0); b.write8(0xff40, 0x91);
}
void edges() {
    for (auto model : {gameboy::HardwareModel::cgb_c, gameboy::HardwareModel::cgb_e})
    for (bool fast : {false, true}) for (bool batch : {false, true}) {
        auto e = make(model, fast); auto& b = e.bus(); const unsigned scale = fast ? 2 : 1;
        b.debug_set_peripheral_batch_enabled(batch); start(b, 0x50);
        b.tick((144 * 456 - 5) * scale);
        require(b.read8(0xff44) == 143 && !(b.read8(0xff0f) & 3), "last HBlank has no VBlank request");
        b.tick(scale);
        require(b.read8(0xff44) == 144 && b.debug_ppu_scanline() == 144 && b.debug_ppu_dot() == 0,
                "physical LY enters 144 before mode/IRQ");
        require((b.read8(0xff41) & 7) == 0 && !(b.read8(0xff0f) & 3), "mode/coincidence and IF retain their pre-edge state");
        require(e.frame_ready(), "display-frame boundary remains unchanged");
        const auto saved = e.save_state(); auto replay = make(model, fast); replay.load_state(saved);
        require(replay.save_state() == saved, "pending first-dot edge round trips without layout changes");
        b.tick(scale); replay.bus().tick(scale);
        require(e.save_state() == replay.save_state(), "restored next-dot mode and requests agree exactly");
        require((b.read8(0xff41) & 7) == 5 && (b.read8(0xff0f) & 3) == 3, "mode 1, LYC and VBlank/STAT request rise on first dot");
        b.write8(0xff0f, 0); b.tick(20 * scale);
        require(!(b.read8(0xff0f) & 3), "held VBlank/STAT cannot retrigger after IF clear");
        b.write8(0xff40, 0); b.write8(0xff0f, 0); b.tick(1000 * scale);
        require(!(b.read8(0xff0f) & 3), "LCD-off has no delayed VBlank edge");
        start(b, 0x18); // HBlank holds the shared STAT wire through VBlank entry.
        b.tick((144 * 456 - 4) * scale); b.write8(0xff0f, 0); b.tick(scale);
        require((b.read8(0xff0f) & 3) == 1, "HBlank to VBlank STAT source handoff stays blocked");
    }
}
void legacy_already_requested_edge() {
    gameboy::Ppu p;
    p.set_cgb_mode(true); (void)p.write_register(0xff45, 255);
    (void)p.write_register(0xff40, 0x91);
    (void)p.tick(144 * 456 - 3); // New source has fired on dot one.
    gameboy::save_state_format::Writer writer;
    gameboy::SaveStatePpuCodec::write(writer, p);
    auto old = writer.take();
    // The stable base codec ends with dot:u32, mode:u8, STAT-line:bool,
    // frame-ready:bool. Older native states had already fired at dot zero.
    for (unsigned i = 0; i < 4; ++i) old[old.size() - 7 + i] = 0;
    gameboy::save_state_format::Reader reader(old);
    gameboy::SaveStatePpuCodec::read(reader, p);
    require(p.debug_scanline() == 144 && p.debug_dot() == 0 && p.debug_mode() == 1,
            "legacy base PPU state retains its already-fired VBlank phase");
    require(!(p.tick(1) & 1), "loading an already-fired legacy edge cannot request VBlank a second time");
}
void hdma_at_entry() {
    for (bool fast : {false, true}) {
        auto e = make(gameboy::HardwareModel::cgb_e, fast); auto& b = e.bus();
        const unsigned scale = fast ? 2 : 1;
        start(b); b.tick((144 * 456 - 4) * scale);
        b.write8(0xc000, 0x5a); b.debug_write_vram(0, 0, 0xa5);
        b.write8(0xff51, 0xc0); b.write8(0xff52, 0); b.write8(0xff53, 0); b.write8(0xff54, 0);
        b.write8(0xff55, 0x80);
        require(b.read8(0xff55) == 0 && b.read8(0x8000) == 0xa5,
                "line-144 mode-zero readback must not grant an immediate HBlank DMA");
        const auto saved = e.save_state(); auto replay = make(gameboy::HardwareModel::cgb_e, fast); replay.load_state(saved);
        b.tick(4560 * scale); replay.bus().tick(4560 * scale);
        require(b.read8(0xff55) == 0, "HDMA waits throughout the physical VBlank interval");
        b.tick(300 * scale); replay.bus().tick(300 * scale);
        require(b.read8(0xff55) == 0xff && b.read8(0x8000) == 0x5a,
                "HDMA resumes at the next visible HBlank");
        require(e.save_state() == replay.save_state(), "HDMA entry waiting phase restores exactly");
    }
}
void recognition() {
    for (bool fast : {false, true}) for (bool halted : {false, true}) for (bool dma : {false, true}) {
        auto e = make(gameboy::HardwareModel::cgb_e, fast); auto& b = e.bus();
        const unsigned scale = fast ? 2 : 1;
        if (halted) {
            auto r = e.cpu().registers(); r.pc = 0x120; e.set_cpu_registers(r); (void)e.step();
            require(e.cpu().halted(), "HALT is entered without a pending request");
            require(e.step() == 4 && e.cpu().halted(), "HALT recognition retires before peripheral-only VBlank positioning");
        }
        start(b); b.tick((144 * 456 - 4) * scale); e.consume_frame(); b.write8(0xffff, 1);
        const auto pc = e.cpu().registers().pc;
        if (dma) {
            b.write8(0xff51, 0xc0); b.write8(0xff52, 0); b.write8(0xff53, 0); b.write8(0xff54, 0); b.write8(0xff55, 0);
            // Exact one-block budgets are independently checked by GDMA contracts.
            for (unsigned i = 0; i < (fast ? 68U : 36U) / 4; ++i) {
                (void)e.step(); require(e.cpu().registers().pc == pc, "VBlank cannot dispatch during GDMA");
            }
        } else b.tick(scale);
        require((b.read8(0xff0f) & 1) && e.cpu().interrupts_enabled(), "IF generation precedes CPU recognition");
        require(e.step() == 20 && e.cpu().registers().pc == 0x40, "pending VBlank uses ordinary five-M-cycle entry");
        require(b.read16(e.cpu().registers().sp) == pc && !(b.read8(0xff0f) & 1), "return PC identifies the unexecuted instruction, IF acknowledges once");
    }
}
void switch_pending() {
    for (bool fast : {false, true}) {
        auto e = make(gameboy::HardwareModel::cgb_e, fast); auto& b = e.bus();
        auto r = e.cpu().registers(); r.pc = 0x100; e.set_cpu_registers(r);
        start(b); b.tick(456 * (fast ? 2U : 1U)); b.write8(0xffff, 1); b.write8(0xff4d, 1); (void)e.step();
        require(!e.cpu().stopped(), "prepared STOP selects the speed transition");
        while (e.cpu().debug_speed_switch_cycles_remaining() > 4) {
            (void)e.step(); require(e.cpu().registers().pc == 0x102, "VBlank does not execute foreground or ISR during suspension");
        }
        require((b.read8(0xff0f) & 1), "PPU continues and requests VBlank while CPU is suspended");
        const auto saved = e.save_state(); auto replay = make(gameboy::HardwareModel::cgb_e, !fast); replay.load_state(saved);
        (void)e.step(); (void)replay.step();
        require(e.step() == 24 && replay.step() == 24, "pending IRQ includes the established resume cycle");
        require(e.save_state() == replay.save_state() && e.cpu().registers().pc == 0x40 && b.read16(e.cpu().registers().sp) == 0x102,
                "restoration and uninterrupted speed-switch IRQ handoff agree exactly");
    }
}
}
int main() {
    try { edges(); legacy_already_requested_edge(); hdma_at_entry(); recognition(); switch_pending(); }
    catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
