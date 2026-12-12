#include "gameboy/emulator.hpp"
#include "save_state_container.hpp"
#include "save_state_dma_test_helpers.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <vector>

namespace {
int failures;
void check(bool condition, const char* description) {
    if (!condition) { std::cerr << "FAIL: " << description << '\n'; ++failures; }
}
std::vector<std::uint8_t> rom(bool fast = false, bool color = true) {
    std::vector<std::uint8_t> bytes(32768);
    bytes[0x143] = color ? 0xc0 : 0;
    if (fast) bytes[0x100] = 0x10; // STOP; all following bytes are NOPs.
    return bytes;
}
gameboy::Emulator emulator(bool fast, gameboy::HardwareModel model = gameboy::HardwareModel::cgb_e) {
    gameboy::Emulator e{gameboy::Cartridge{rom(fast)}, model};
    e.bus().write8(0xff40, 0);
    if (fast) {
        e.bus().write8(0xff00, 0x30);
        e.bus().write8(0xff4d, 1);
        (void)e.step();
        while (e.cpu().debug_speed_switch_cycles_remaining()) (void)e.step();
        (void)e.step(); // Finish the optional resume cycle and one NOP.
        check(e.bus().double_speed(), "double-speed control entered requested speed");
    }
    return e;
}
void prepare(gameboy::MemoryBus& b, unsigned blocks, unsigned bank = 0) {
    for (unsigned i = 0; i < blocks * 16; ++i)
        b.write8(static_cast<std::uint16_t>(0xc000+i), static_cast<std::uint8_t>(0x40+i));
    b.write8(0xff4f, static_cast<std::uint8_t>(bank));
    b.write8(0xff51, 0xc0); b.write8(0xff52, 0);
    b.write8(0xff53, 0x10); b.write8(0xff54, 0);
    b.write8(0xff55, static_cast<std::uint8_t>(blocks-1));
}
void instruction(void* context, std::uint16_t, std::uint8_t) noexcept {
    ++*static_cast<unsigned*>(context);
}
void test_timing_data_and_no_fetch() {
    for (const auto model : {gameboy::HardwareModel::cgb0, gameboy::HardwareModel::cgb_c,
                            gameboy::HardwareModel::cgb_e, gameboy::HardwareModel::cgb,
                            gameboy::HardwareModel::agb0, gameboy::HardwareModel::agb}) {
        for (bool fast : {false,true}) for (unsigned blocks : {1U,2U,128U}) {
            auto e = emulator(fast, model);
            const auto pc = e.cpu().registers().pc;
            const auto start = e.cpu().total_cycles();
            const auto clock = e.bus().debug_normalized_clocks();
            unsigned observed = 0;
            e.debug_set_cpu_instruction_observer(instruction, &observed);
            prepare(e.bus(), blocks, 1);
            check(e.bus().read8(0xff55) == blocks-1, "GDMA is pending rather than instantly complete");
            const unsigned ticks = blocks*64 + (fast ? 4 : 8);
            const unsigned cpu_cycles = fast ? ticks : ticks/2;
            for (unsigned i=0; i<cpu_cycles/4; ++i) {
                check(e.step() == 4 && e.cpu().registers().pc == pc,
                      "one bounded DMA wait advances time without fetching");
            }
            check(e.cpu().total_cycles()-start == cpu_cycles &&
                  e.bus().debug_normalized_clocks()-clock == ticks,
                  "GDMA includes speed-independent byte time and measured alignment");
            check(observed == 0 && e.bus().read8(0xff55) == 0xff,
                  "DMA wait is not an executed instruction and eventually completes");
            for (unsigned i=0; i<blocks*16; ++i)
                check(e.bus().debug_read_vram(1,static_cast<std::uint16_t>(0x1000+i)) ==
                          static_cast<std::uint8_t>(0x40+i) &&
                      e.bus().debug_read_vram(0,static_cast<std::uint16_t>(0x1000+i)) == 0,
                      "timed transfer copies every byte to the selected bank");
            check(e.step() == 4 && e.cpu().registers().pc == pc+1 && observed == 1,
                  "CPU resumes at its original next instruction");
        }
    }
}
void test_byte_visibility_and_latch() {
    for (bool fast : {false,true}) {
        auto e = emulator(fast);
        prepare(e.bus(), 2);
        const unsigned unit = fast ? 4 : 2;
        e.bus().tick(unit); // Four normalized setup ticks, source byte now latched.
        check(e.bus().debug_read_vram(0,0x1000) == 0, "setup does not copy a whole block");
        e.bus().write8(0xc000, 0xee);
        e.bus().tick(unit);
        check(e.bus().debug_read_vram(0,0x1000) == 0x40 &&
              e.bus().debug_read_vram(0,0x1001) == 0,
              "first byte is committed after its byte interval using the sampled value");
        e.bus().tick(unit*15);
        check(e.bus().read8(0xff55) == 0 && e.bus().debug_read_vram(0,0x1010) == 0,
              "status decrements at a complete block, not at setup");
        e.bus().tick(unit*16 + (fast ? 0 : unit));
        check(e.bus().read8(0xff55) == 0xff && e.bus().debug_read_vram(0,0x101f) == 0x5f,
              "second block and final alignment finish normally");
    }
}
void test_save_restore_and_atomic_rejection() {
    for (bool fast : {false,true}) for (unsigned elapsed : {0U,1U,2U,3U,4U,17U,35U,67U}) {
        auto e = emulator(fast);
        prepare(e.bus(), 2);
        e.bus().tick(elapsed);
        const auto saved = e.save_state();
        auto replay = emulator(fast);
        replay.load_state(saved);
        check(replay.save_state() == saved, "partial DMA state round-trips exactly");
        for (unsigned i=0; i<40; ++i) {
            check(e.step() == replay.step(), "restored transfer preserves CPU cycle steps");
            check(e.save_state() == replay.save_state(), "restored byte/timer/PPU state replays exactly");
        }
        // The tail is phase, remaining byte ticks, byte offset and sampled data.
        for (const auto bad : {std::array<unsigned,2>{0,4}, {1,0}, {1,5}, {2,16}}) {
            auto payload = gameboy::save_state_container::decode(saved, e.rom_fingerprint()).payload;
            payload[dma_test::phase_offset(saved)-gameboy::save_state_container::header_size+bad[0]] = static_cast<std::uint8_t>(bad[1]);
            const auto invalid = gameboy::save_state_container::encode(e.rom_fingerprint(), payload);
            const auto before = replay.save_state();
            bool rejected = false;
            try { replay.load_state(invalid); } catch (const gameboy::SaveStateError&) { rejected = true; }
            check(rejected && replay.save_state() == before, "malformed DMA phase fails atomically");
        }
    }
    auto e = emulator(false);
    auto state = e.save_state();
    auto legacy = dma_test::legacy(state, e.rom_fingerprint(), 44);
    e.load_state(legacy);
    const auto pc = e.cpu().registers().pc;
    check(e.step() == 4 && e.cpu().registers().pc == pc+1,
          "version 44 state loads with no invented pending transfer");
}
void test_peripherals_and_pending_interrupt() {
    for (bool fast : {false,true}) {
        auto image = rom(fast);
        image[0x110] = 0xfb; image[0x111] = 0;
        gameboy::Emulator e{gameboy::Cartridge{image},gameboy::HardwareModel::cgb_e};
        e.bus().write8(0xff40,0);
        if (fast) {
            e.bus().write8(0xff4d,1); (void)e.step();
            while(e.cpu().debug_speed_switch_cycles_remaining()) (void)e.step();
        }
        auto regs=e.cpu().registers(); regs.pc=0x110; e.set_cpu_registers(regs);
        (void)e.step(); (void)e.step(); // EI; NOP.
        e.bus().write8(0xff0f,0); e.bus().write8(0xffff,4);
        e.bus().write8(0xff04,0); e.bus().write8(0xff05,0xfc);
        e.bus().write8(0xff06,0x77); e.bus().write8(0xff07,5);
        e.bus().write8(0xff40,0x91);
        gameboy::Emulator control{gameboy::Cartridge{image},gameboy::HardwareModel::cgb_e};
        control.load_state(e.save_state());
        const auto pc=e.cpu().registers().pc;
        prepare(e.bus(),128);
        const unsigned cycles=fast ? 8196 : 4100;
        for(unsigned n=0;n<cycles/4;n++) {
            check(e.step()==4 && e.cpu().registers().pc==pc, "pending IRQ cannot interrupt a DMA wait");
        }
        control.bus().tick(cycles);
        check((e.bus().read8(0xff0f)&4)!=0 &&
              e.bus().debug_divider_counter()==control.bus().debug_divider_counter() &&
              e.bus().read8(0xff05)==control.bus().read8(0xff05) &&
              e.bus().debug_ppu_scanline()==control.bus().debug_ppu_scanline() &&
              e.bus().debug_ppu_dot()==control.bus().debug_ppu_dot(),
              "timer and PPU continue for exactly the transfer's elapsed time");
        check(e.step()==20 && e.cpu().registers().pc==0x50,
              "pending timer interrupt dispatches once after DMA releases the CPU");
    }
}
void test_mid_instruction_wait_and_replacement_reset() {
    auto image=rom();
    // LD [FF55],SP: low byte starts DMA; high byte must wait before FF56 write.
    image[0x100]=8; image[0x101]=0x55; image[0x102]=0xff;
    gameboy::Emulator e{gameboy::Cartridge{image},gameboy::HardwareModel::cgb_e};
    e.bus().write8(0xff40,0); e.bus().write8(0xff51,0xc0);
    auto regs=e.cpu().registers(); regs.sp=0x1200; e.set_cpu_registers(regs);
    check(e.step()==20+36 && e.cpu().registers().pc==0x103 && e.bus().read8(0xff55)==0xff,
          "DMA started mid-instruction pauses its remaining access without nominal timing errors");
    gameboy::Emulator cold{gameboy::Cartridge{rom()},gameboy::HardwareModel::cgb_e,
                          gameboy::BootRomMode::replacement};
    prepare(cold.bus(),128); (void)cold.step(); cold.reset();
    check(cold.bus().read8(0xff55)==0xff && cold.cpu().registers().pc==0 && cold.step()!=0,
          "replacement boot reset clears the partial DMA engine");
}

void test_stack_push_relocates_gdma_before_first_byte() {
    for (bool fast : {false, true}) {
        auto image = rom(fast);
        image[0x110] = 0xc5; // PUSH BC with SP=FF56 writes 01 to FF55, then C0 to FF54.
        gameboy::Emulator e{gameboy::Cartridge{image}, gameboy::HardwareModel::cgb_e};
        auto& bus = e.bus();
        bus.write8(0xff40, 0);
        if (fast) {
            bus.write8(0xff00, 0x30);
            bus.write8(0xff4d, 1);
            (void)e.step();
            while (e.cpu().debug_speed_switch_cycles_remaining()) (void)e.step();
            (void)e.step();
        }
        auto regs = e.cpu().registers();
        regs.pc = 0x110;
        regs.sp = 0xff56;
        regs.b = 0x01;
        regs.c = 0xc0;
        e.set_cpu_registers(regs);
        bus.write8(0xc000, 0x5a);
        bus.write8(0xc010, 0x6b);
        bus.debug_write_vram(0, 0x1000, 0);
        bus.write8(0xff51, 0xc0);
        bus.write8(0xff52, 0);
        bus.write8(0xff53, 0x10);
        bus.write8(0xff54, 0);

        check(e.step() == 16 && e.cpu().registers().pc == 0x111 &&
              e.cpu().registers().sp == 0xff54 && bus.read8(0xff55) == 1,
              "PUSH retires both stack writes before the GDMA hold");
        gameboy::Emulator replay{gameboy::Cartridge{image}, gameboy::HardwareModel::cgb_e};
        replay.load_state(e.save_state());
        const unsigned hold_cycles = fast ? 132U : 68U;
        for (unsigned elapsed = 0; elapsed < hold_cycles; elapsed += 4) {
            const auto cycles = e.step();
            check(cycles == 4 && replay.step() == cycles && e.save_state() == replay.save_state() &&
                  e.cpu().registers().pc == 0x111,
                  "relocated GDMA holds the CPU and replays exactly after save/load");
        }
        check(bus.read8(0xff55) == 0xff && bus.debug_read_vram(0, 0x1000) == 0 &&
              bus.debug_read_vram(0, 0x10c0) == 0x5a && bus.debug_read_vram(0, 0x10d0) == 0x6b,
              "GDMA stores both source blocks at the destination set by the low stack write");
    }
}
}
int main() {
    test_timing_data_and_no_fetch(); test_byte_visibility_and_latch();
    test_save_restore_and_atomic_rejection(); test_peripherals_and_pending_interrupt();
    test_mid_instruction_wait_and_replacement_reset(); test_stack_push_relocates_gdma_before_first_byte();
    return failures ? 1 : 0;
}
