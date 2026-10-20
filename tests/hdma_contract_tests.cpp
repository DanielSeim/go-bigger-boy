// SPDX-License-Identifier: GPL-3.0-or-later
// HBlank schedules a timed VRAM bus transaction; CPU fetch/IME/IRQ wait while
// the peripherals and byte engine advance. No commercial input is required.
#include "gameboy/emulator.hpp"
#include "save_state_container.hpp"
#include <iostream>
#include <stdexcept>
#include <vector>

namespace {
void require(bool ok, const char* why) { if (!ok) throw std::runtime_error(why); }
std::vector<std::uint8_t> rom() {
    std::vector<std::uint8_t> r(32768); r[0x143] = 0xc0;
    r[0x100] = 0x10; // STOP 0; NOP.
    r[0x110] = 0xfb; // EI; NOP.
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
void prepare(gameboy::MemoryBus& b, unsigned blocks, unsigned bank = 1) {
    for (unsigned i = 0; i < blocks * 16; ++i)
        b.write8(static_cast<std::uint16_t>(0xc000 + i), static_cast<std::uint8_t>(0x40 + i));
    b.write8(0xff4f, static_cast<std::uint8_t>(bank));
    b.write8(0xff51, 0xc0); b.write8(0xff52, 0);
    b.write8(0xff53, 0x10); b.write8(0xff54, 0);
    b.write8(0xff55, static_cast<std::uint8_t>(0x80 | (blocks - 1)));
}
void count(void* p, std::uint16_t, std::uint8_t) noexcept { ++*static_cast<unsigned*>(p); }
unsigned dma_phase(const gameboy::Emulator& e) {
    const auto state = e.save_state();
    return state[state.size() - 4];
}
void one_block_cpu_wait() {
    for (auto model : {gameboy::HardwareModel::cgb_c, gameboy::HardwareModel::cgb_e})
    for (bool fast : {false, true}) {
        auto e = make(fast, model); auto& b = e.bus();
        prepare(b, 2); // LCD off retains the existing one-block scheduling rule.
        require(b.read8(0xff55) == 1 && b.debug_read_vram(1, 0x1000) == 0,
                "arming HBlank DMA does not instantly copy bytes");
        unsigned fetches = 0; e.debug_set_cpu_instruction_observer(count, &fetches);
        const auto start = e.cpu().total_cycles(), clocks = b.debug_normalized_clocks();
        const auto pc = e.cpu().registers().pc;
        b.write8(0xff04, 0); b.write8(0xff05, 0xff); b.write8(0xff07, 5); b.write8(0xff0f, 0);
        for (unsigned i = 0; i < (fast ? 68U : 36U) / 4; ++i)
            require(e.step() == 4 && e.cpu().registers().pc == pc && fetches == 0,
                    "a timed HBlank block suspends the CPU without executing instructions");
        require(e.cpu().total_cycles() - start == (fast ? 68U : 36U) &&
                b.debug_normalized_clocks() - clocks == (fast ? 68U : 72U),
                "one block retains the measured setup, byte and alignment clocks");
        require(b.read8(0xff55) == 0 && (b.read8(0xff0f) & 4),
                "timer requests and remaining-block status survive suspension");
        for (unsigned i = 0; i < 16; ++i)
            require(b.debug_read_vram(1, 0x1000 + i) == 0x40 + i &&
                    b.debug_read_vram(0, 0x1000 + i) == 0 && b.debug_read_vram(1, 0x1010 + i) == 0,
                    "only one block reaches the selected VRAM bank");
        require(e.step() == 4 && e.cpu().registers().pc == pc + 1 && fetches == 1,
                "CPU runs between blocks instead of waiting for the whole HBlank request");
    }
}
void bytes_and_partial_replay() {
    for (auto model : {gameboy::HardwareModel::cgb_c, gameboy::HardwareModel::cgb_e})
    for (bool fast : {false, true}) for (unsigned elapsed : {0U, 1U, 2U, 3U, 4U, 17U, 31U, 33U}) {
        auto e = make(fast, model); auto& b = e.bus(); prepare(b, 2);
        const unsigned unit = fast ? 4 : 2;
        b.tick(unit); b.write8(0xc000, 0xee); // First byte has already been sampled.
        b.tick(unit);
        require(b.debug_read_vram(1, 0x1000) == 0x40 && b.debug_read_vram(1, 0x1001) == 0,
                "HBlank engine samples and commits individual bytes, not a whole block");
        b.tick(elapsed);
        const auto saved = e.save_state(); auto replay = make(fast, model); replay.load_state(saved);
        require(replay.save_state() == saved, "partial HBlank phase round trips exactly");
        for (unsigned i = 0; i < 25; ++i) {
            require(e.step() == replay.step() && e.save_state() == replay.save_state(),
                    "restored byte/peripheral/CPU continuation is identical");
        }
        auto old = saved; old[8] = 46;
        // Legacy states can describe waiting/finished blocks, but could not
        // describe this new in-flight HDMA+byte-engine combination.
        if (saved[saved.size() - 4] != 0 && b.read8(0xff55) == 0) {
            const auto before = replay.save_state(); bool rejected = false;
            try { replay.load_state(old); } catch (const gameboy::SaveStateError&) { rejected = true; }
            require(rejected && replay.save_state() == before,
                    "version 46 does not silently accept newly meaningful HBlank phase fields");
        }
    }
}
void pending_interrupt() {
    for (bool fast : {false, true}) {
        auto e = make(fast, gameboy::HardwareModel::cgb_e); auto& b = e.bus();
        auto r = e.cpu().registers(); r.pc = 0x110; e.set_cpu_registers(r);
        (void)e.step(); (void)e.step(); // EI delay finishes before arming DMA.
        b.write8(0xffff, 4); b.write8(0xff0f, 4); prepare(b, 2);
        const auto pc = e.cpu().registers().pc;
        for (unsigned i = 0; i < (fast ? 68U : 36U) / 4; ++i) {
            require(e.step() == 4 && e.cpu().registers().pc == pc && e.cpu().interrupts_enabled(),
                    "pending IRQ and IME survive the HBlank CPU hold without dispatch");
        }
        require(e.step() == 20 && e.cpu().registers().pc == 0x50 &&
                b.read16(e.cpu().registers().sp) == pc && !(b.read8(0xff0f) & 4),
                "interrupt entry resumes once after the block and stacks the unexecuted PC");
    }
}
void hblank_clock_and_legacy_state() {
    for (auto model : {gameboy::HardwareModel::cgb_c, gameboy::HardwareModel::cgb_e})
    for (bool fast : {false, true}) {
        auto e = make(fast, model); auto& b = e.bus(); const unsigned scale = fast ? 2 : 1;
        b.write8(0xff40, 0x91); b.tick(120 * scale); prepare(b, 2);
        const auto waiting = e.save_state(); auto old = waiting; old[8] = 46;
        auto replay = make(fast, model); replay.load_state(old);
        require(replay.save_state() == waiting, "legacy waiting HBlank transfers remain readable");
        while (b.debug_ppu_mode() != 0) { b.tick(1); replay.bus().tick(1); }
        const auto partial = e.save_state();
        require(partial[partial.size() - 4] != 0 && b.debug_read_vram(1, 0x1000) == 0,
                "real HBlank entry starts the byte engine without publishing a whole block");
        for (unsigned i = 0; i < 900 * scale; ++i) { b.tick(1); replay.bus().tick(1); }
        require(e.save_state() == replay.save_state() && b.read8(0xff55) == 0xff &&
                b.debug_read_vram(1, 0x101f) == 0x5f,
                "separate visible HBlanks complete the request with exact legacy continuation");
    }
}
void cancellation_restart_and_peripheral_clocks() {
    for (auto model : {gameboy::HardwareModel::cgb_c, gameboy::HardwareModel::cgb_e})
    for (bool fast : {false, true}) {
        auto e = make(fast, model); auto& b = e.bus();
        b.write8(0xff26, 0x80); b.write8(0xff24, 0x77); b.write8(0xff25, 0x11);
        b.write8(0xff11, 0x80); b.write8(0xff12, 0xf0);
        b.write8(0xff13, 0x80); b.write8(0xff14, 0x87);
        b.write8(0xff40, 0x91); b.tick(fast ? 240 : 120);
        auto control = make(fast, model); control.load_state(e.save_state());
        // Host output queues are not serialized. Compare only new samples.
        (void)e.take_audio_samples(); (void)control.take_audio_samples();
        prepare(b, 3);
        unsigned steps = 0;
        while (b.read8(0xff55) == 2 || dma_phase(e) != 0) {
            require(++steps < 300, "first HBlank block completes within one scanline");
            const auto clocks = e.step(); control.bus().tick(clocks);
            require(b.debug_apu_clock_state() == control.bus().debug_apu_clock_state() &&
                    b.debug_apu_cycle_phase() == control.bus().debug_apu_cycle_phase() &&
                    b.debug_divider_counter() == control.bus().debug_divider_counter() &&
                    b.debug_ppu_dot() == control.bus().debug_ppu_dot() &&
                    b.debug_ppu_scanline() == control.bus().debug_ppu_scanline(),
                    "DMA CPU suspension preserves APU, divider and PPU progression");
        }
        require(e.take_audio_samples() == control.take_audio_samples(),
                "native CGB sample output advances identically over the elapsed hold");
        require(b.read8(0xff55) == 1, "one of three blocks finished before cancellation");
        b.write8(0xff55, 0);
        require(b.read8(0xff55) == 0x80,
                "between-block cancellation retains the existing cancelled status contract");
        const auto cancelled = e.save_state(); auto replay = make(fast, model);
        replay.load_state(cancelled);
        for (unsigned i = 0; i < 250; ++i) {
            require(e.step() == replay.step(), "cancelled transfer preserves instruction timing");
            if (i < 8 || i % 25 == 24)
                require(e.save_state() == replay.save_state(),
                        "cancelled transfer replays without a phantom block or CPU hold");
        }
        require(b.debug_read_vram(1, 0x1010) == 0 && b.debug_read_vram(1, 0x1020) == 0,
                "later HBlanks do not copy cancelled pending blocks");
        b.write8(0xff52, 0x20); b.write8(0xff54, 0x20); b.write8(0xff55, 0x80);
        steps = 0;
        while (b.read8(0xff55) != 0xff || dma_phase(e) != 0) {
            require(++steps < 300, "restarted block completes in the next eligible HBlank");
            (void)e.step();
        }
        require(b.debug_read_vram(1, 0x1000) == 0x40 &&
                b.debug_read_vram(1, 0x1010) == 0 && b.debug_read_vram(1, 0x1020) == 0x60 &&
                b.debug_read_vram(1, 0x102f) == 0x6f,
                "restart uses the requested addresses and preserves previously committed data");
    }
}
void legacy_versions_and_committed_blocks() {
    for (auto model : {gameboy::HardwareModel::cgb_c, gameboy::HardwareModel::cgb_e})
    for (bool fast : {false, true}) {
        auto e = make(fast, model); auto& b = e.bus();
        prepare(b, 3); b.tick(fast ? 68 : 36); // One complete LCD-off block.
        b.write8(0xc000, 0xee); // A legacy committed byte must never be copied again.
        b.write8(0xff40, 0x91);
        const auto saved = e.save_state();
        for (unsigned version : {44U, 45U, 46U}) {
            auto legacy = saved;
            if (version < 45) {
                auto payload = gameboy::save_state_container::decode(saved, e.rom_fingerprint()).payload;
                payload.resize(payload.size() - 4); // v45 introduced the byte-engine tail.
                legacy = gameboy::save_state_container::encode(e.rom_fingerprint(), payload);
            }
            legacy[8] = static_cast<std::uint8_t>(version);
            auto a = make(fast, model), c = make(fast, model);
            a.load_state(legacy); c.load_state(saved);
            require(a.save_state() == c.save_state(),
                    "v44/v45/v46 waiting HDMA preserves committed data, addresses and remaining count");
            // Equal PPU duration at both CPU speeds, crossing two HBlanks.
            for (unsigned i = 0; i < (fast ? 600U : 300U); ++i) {
                require(a.step() == c.step(), "legacy HDMA preserves resumed instruction timing");
                if (i < 8 || i % 25 == 24)
                    require(a.save_state() == c.save_state(),
                            "legacy HDMA continues deterministically under the corrected timing model");
            }
            require(a.bus().read8(0xff55) == 0xff &&
                    a.bus().debug_read_vram(1, 0x1000) == 0x40 &&
                    a.bus().debug_read_vram(1, 0x102f) == 0x6f,
                    "legacy load neither repeats the committed block nor loses pending blocks");
        }
    }
}
void wait_step_clock_accounting() {
    for (auto model : {gameboy::HardwareModel::cgb_c, gameboy::HardwareModel::cgb_e})
    for (bool fast : {false, true}) for (bool switching : {false, true}) {
        auto e = make(fast, model); auto& b = e.bus(); auto r = e.cpu().registers();
        if (switching) {
            r.pc = 0x100; e.set_cpu_registers(r); b.write8(0xff4d, 1); (void)e.step();
        } else {
            b.write8(0xff80, 0x76); r.pc = 0xff80; e.set_cpu_registers(r); (void)e.step();
        }
        const bool suspended_switch = e.cpu().debug_speed_switch_cycles_remaining() != 0;
        b.write8(0xff40, 0x91); b.tick(b.double_speed() ? 240 : 120); prepare(b, 3);
        auto replay = make(fast, model); replay.load_state(e.save_state());
        unsigned fetches = 0; e.debug_set_cpu_instruction_observer(count, &fetches);
        for (unsigned i = 0; i < 100; ++i) {
            const auto clock = b.debug_normalized_clocks(), total = e.cpu().total_cycles();
            const auto scale = b.double_speed() ? 1U : 2U;
            const auto elapsed = e.step();
            require(b.debug_normalized_clocks() - clock == elapsed * scale &&
                    e.cpu().total_cycles() - total == elapsed,
                    "wait steps report every elapsed DMA clock without changing peripheral timing");
            require(replay.step() == elapsed, "restored wait step preserves elapsed clock accounting");
            if (i < 8 || i % 25 == 24)
                require(e.save_state() == replay.save_state(),
                        "HALT/switch wait state and DMA continuation replay deterministically");
        }
        require((switching && !suspended_switch) || fetches == 0,
                "clock accounting does not fetch during HALT or a staged switch suspension");
        // This asserts accounting for whichever bus clocks the current model
        // advances, not that hardware must permit HDMA while halted/switching.
    }
}
void legacy_general_dma_phases() {
    for (auto model : {gameboy::HardwareModel::cgb_c, gameboy::HardwareModel::cgb_e})
    for (bool fast : {false, true}) for (unsigned elapsed : {0U, 1U, 17U, 67U}) {
        auto e = make(fast, model); auto& b = e.bus();
        for (unsigned i = 0; i < 32; ++i) b.write8(0xc000 + i, 0x40 + i);
        b.write8(0xff51, 0xc0); b.write8(0xff52, 0);
        b.write8(0xff53, 0x10); b.write8(0xff54, 0); b.write8(0xff55, 1);
        b.tick(elapsed); const auto saved = e.save_state();
        for (unsigned version : {45U, 46U}) {
            auto old = saved; old[8] = static_cast<std::uint8_t>(version);
            auto replay = make(fast, model), current = make(fast, model);
            replay.load_state(old); current.load_state(saved);
            require(replay.save_state() == saved,
                    "v45/v46 general DMA byte phases keep their established meaning in v47");
            for (unsigned step = 0; step < 40; ++step) {
                require(replay.step() == current.step(), "legacy general DMA preserves CPU hold clocks");
                if (step % 10 == 9)
                    require(replay.save_state() == current.save_state(),
                            "legacy general DMA source latch, byte commits and tail replay exactly");
            }
        }
    }
}
}
int main() {
    try {
        one_block_cpu_wait(); bytes_and_partial_replay(); pending_interrupt(); hblank_clock_and_legacy_state();
        cancellation_restart_and_peripheral_clocks(); legacy_versions_and_committed_blocks();
        wait_step_clock_accounting();
        legacy_general_dma_phases();
    }
    catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
