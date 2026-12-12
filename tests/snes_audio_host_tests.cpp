#include "gameboy/snes_audio_host.hpp"
#include "gameboy/snes_host_cpu.hpp"

#include <algorithm>
#include <array>
#include <cstdint>
#include <filesystem>
#include <iostream>
#include <stdexcept>
#include <vector>

namespace {

int failures{};

void check(const bool condition, const char* message) {
    if (!condition) {
        std::cerr << "FAIL: " << message << '\n';
        ++failures;
    }
}

std::vector<std::uint8_t> synthetic_program(const std::size_t size,
                                             const std::uint8_t map_mode) {
    std::vector<std::uint8_t> image(size);
    image[0x7FD5] = map_mode;
    image[0x7FFC] = 0x04;
    image[0x7FFD] = 0x81;
    image[0x0104] = 0xA5;
    image[0x8104] = 0x5A;
    return image;
}

void test_program_mapping() {
    auto image = synthetic_program(0x40000, 0x20);
    check(gameboy::SgbProgramRom::validate(image) ==
              gameboy::SgbProgramRom::Error::none,
          "SGB1-size LoROM with high reset vector is supported");
    gameboy::SgbProgramRom rom(image);
    check(rom.size() == 0x40000 && rom.reset_vector() == 0x8104 &&
              rom.read(0, 0x8104) == 0xA5 &&
              rom.read(1, 0x8104) == 0x5A &&
              rom.read(0x80, 0x8104) == 0xA5,
          "LoROM high-half mapping and mirrored upper banks are deterministic");
    check(rom.read(0, 0x0104) == 0xFF && rom.read(0x7E, 0x8104) == 0xFF,
          "lower-half I/O and WRAM banks are not mistaken for cartridge ROM");
    check(rom.read(0xFE, 0x8104) != 0xFF,
          "upper FE/FF cartridge banks are not mistaken for WRAM banks");
    image[0x40000 - 1] = 0x44;
    gameboy::SgbProgramRom wrapped(image);
    check(wrapped.read(7, 0xFFFF) == 0x44 &&
              wrapped.read(15, 0xFFFF) == 0x44,
          "program banks mirror over the physical ROM size");

    image = synthetic_program(0x80000, 0x30);
    check(gameboy::SgbProgramRom::validate(image) ==
              gameboy::SgbProgramRom::Error::none,
          "SGB2-size Fast LoROM is supported");
    image[0x7FD5] = 0x21;
    check(gameboy::SgbProgramRom::validate(image) ==
              gameboy::SgbProgramRom::Error::unsupported_mapping,
          "HiROM is not silently interpreted as LoROM");
    image = synthetic_program(0x40000, 0x20);
    image[0x7FFD] = 0x40;
    check(gameboy::SgbProgramRom::validate(image) ==
              gameboy::SgbProgramRom::Error::invalid_reset_vector,
          "ROM without an executable reset vector is rejected");
    image.resize(0x8000);
    check(gameboy::SgbProgramRom::validate(image) ==
              gameboy::SgbProgramRom::Error::unsupported_size,
          "small or incomplete firmware is rejected");
}

void test_portable_boot_instructions() {
    auto image = synthetic_program(0x40000, 0x20);
    constexpr std::array<std::uint8_t, 79> program{
        0x18, 0xFB,                   // CLC / XCE: enter native mode.
        0xC2, 0x30,                   // REP #$30
        0xA9, 0x01, 0x00, 0x5B,       // LDA #$0001 / TCD
        0xA2, 0xFE, 0x81, 0x86, 0x20, // LDX #$81FE / STX $20
        0xA0, 0x5A, 0xA5, 0x84, 0x22, // LDY #$A55A / STY $22
        0xA2, 0x02, 0x00, 0xB5, 0x20, // LDX #2 / LDA $20,X
        0x95, 0x24, 0x4B, 0xAB,       // STA $24,X / PHK / PLB
        0xA0, 0x17, 0x00, 0x18,       // LDY #$0017 / CLC
        0x79, 0x10, 0x00,             // ADC $0010,Y
        0xA9, 0xEF, 0xBE, 0x5B,       // LDA #$BEEF / TCD
        0xE2, 0x20, 0x0B, 0x2B,       // SEP #$20 / PHD / PLD
        0x18,                         // CLC
        0xC2, 0x20,                   // REP #$20
        0xA9, 0x01, 0x00, 0x5B,       // Restore direct page $0001.
        0xA2, 0x00, 0x81,             // LDX #$8100
        0xA0, 0x5A, 0xA5,             // LDY #$A55A
        0xE4, 0x20, 0xC4, 0x22,       // CPX $20 / CPY $22
        0xA0, 0x23, 0x00,             // LDY #$0023
        0xBE, 0x00, 0x00,             // LDX $0000,Y
        0xEA,                         // NOP
        0x4D, 0x23, 0x00,             // EOR $0023
        0xA9, 0x80, 0x01,             // LDA #$0180
        0x0C, 0x23, 0x00,             // TSB $0023
        0x14, 0x22,                   // TRB $22
        0xC2, 0x02,                   // REP #$02
    };
    std::copy(program.begin(), program.end(), image.begin() + 0x104);
    gameboy::SgbProgramRom rom(std::move(image));
    gameboy::SnesApuBus apu;
    gameboy::SnesHostCpu cpu(rom, apu);
    for (unsigned step = 0; step < 17; ++step) {
        if (cpu.step().error != gameboy::SnesHostCpu::Error::none) {
            check(false, "portable 65C816 startup instructions execute");
            return;
        }
    }
    check(cpu.registers().d == 1 && cpu.registers().a == 0x4AB4 &&
              cpu.registers().db == cpu.registers().pb,
          "TCD, indexed LDA and ADC, and PHK preserve native register widths");
    check(cpu.debug_wram_byte(0x21) == 0xFE && cpu.debug_wram_byte(0x22) == 0x81 &&
              cpu.debug_wram_byte(0x27) == 0x5A && cpu.debug_wram_byte(0x28) == 0xA5,
          "direct-page index stores and indexed STA address native WRAM words");
    const auto stack = cpu.registers().s;
    for (unsigned step = 0; step < 6; ++step) {
        if (cpu.step().error != gameboy::SnesHostCpu::Error::none) {
            check(false, "PHD and PLD execute with an 8-bit accumulator");
            return;
        }
    }
    check(cpu.registers().d == 0xBEEF && cpu.registers().s == stack &&
              cpu.debug_wram_byte(stack) == 0xBE &&
              cpu.debug_wram_byte(stack - 1) == 0xEF,
          "PHD and PLD use a 16-bit operand and preserve stack depth");
    for (unsigned step = 0; step < 5; ++step) (void)cpu.step();
    check(cpu.step().error == gameboy::SnesHostCpu::Error::none &&
              (cpu.registers().p & 0x83U) == 0x80,
          "CPX direct page compares the native index width");
    check(cpu.step().error == gameboy::SnesHostCpu::Error::none &&
              (cpu.registers().p & 0x83U) == 0x03,
          "CPY direct page compares the native index width");
    check(cpu.step().error == gameboy::SnesHostCpu::Error::none &&
              cpu.step().error == gameboy::SnesHostCpu::Error::none &&
              cpu.registers().x == 0xA55A,
          "LDX absolute,Y reads a 16-bit index when X is clear");
    const auto pc = cpu.registers().pc;
    const auto clocks = cpu.timing().clocks();
    check(cpu.step().error == gameboy::SnesHostCpu::Error::none &&
              cpu.registers().pc == pc + 1 && cpu.timing().clocks() == clocks + 14,
          "NOP advances one opcode and one internal cycle");
    check(cpu.step().error == gameboy::SnesHostCpu::Error::none &&
              cpu.registers().a == 0xA55B,
          "EOR absolute uses a full accumulator-width operand");
    check(cpu.step().error == gameboy::SnesHostCpu::Error::none &&
              cpu.step().error == gameboy::SnesHostCpu::Error::none &&
              cpu.debug_wram_byte(0x23) == 0xDA && (cpu.registers().p & 2U) == 0,
          "TSB absolute sets accumulator bits and tests the old word");
    check(cpu.step().error == gameboy::SnesHostCpu::Error::none &&
              cpu.debug_wram_byte(0x23) == 0x5A && cpu.debug_wram_byte(0x24) == 0xA4,
          "TRB direct clears accumulator bits across a 16-bit operand");
}
void test_apu_bus() {
    gameboy::SnesApuBus bus;
    gameboy::SnesApuBus::IplRom ipl{};
    ipl[0] = 0xA9;
    ipl[63] = 0x55;
    check(!bus.has_ipl(), "no proprietary IPL is built into the host");
    bus.install_ipl(ipl);
    check(bus.has_ipl() && bus.spc_read(0xFFC0) == 0xA9 &&
              bus.spc_read(0xFFFF) == 0x55,
          "user-supplied IPL overlays the top 64 bytes");
    bus.spc_write(0xFFC0, 0x12);
    check(bus.spc_read(0xFFC0) == 0xA9,
          "RAM remains hidden by an enabled IPL overlay");
    bus.spc_write(0xF1, 0x00);
    check(bus.spc_read(0xFFC0) == 0x12,
          "disabling IPL exposes previously written underlying RAM");
    bus.spc_write(0xF1, 0x80);
    check(bus.spc_read(0xFFC0) == 0xA9,
          "IPL overlay can be enabled again");

    bus.host_write_port(0, 0x34);
    bus.host_write_port(1, 0x56);
    check(bus.spc_read(0xF4) == 0x34 && bus.spc_read(0xF5) == 0x56,
          "host-to-SPC ports are visible to the sound CPU");
    bus.spc_write(0xF4, 0x78);
    check(bus.host_read_port(0) == 0x78 && bus.spc_read(0xF4) == 0x34,
          "SPC-to-host ports are independent of host-to-SPC ports");
    bus.spc_write(0xF1, 0x10);
    check(bus.spc_read(0xF4) == 0 && bus.spc_read(0xF5) == 0 &&
              bus.host_read_port(0) == 0x78,
          "CONTROL clears only the requested host-to-SPC port pair");
    bus.spc_write(0xF2, 0x8C);
    bus.spc_write(0xF3, 0x9A);
    check(bus.dsp_register(0x0C) == 0,
          "writes through DSP addresses above 0x7F are ignored");
    bus.spc_write(0xF2, 0x0C);
    bus.spc_write(0xF3, 0x9A);
    check(bus.dsp_register(0x0C) == 0x9A && bus.spc_read(0xF3) == 0x9A,
          "DSP address/data register window selects one of 128 registers");
    bus.spc_write(0xF1, 0x80); // re-enable IPL after the earlier port-clear test
    bus.dsp_write_ram(0xF3, 0x55);
    bus.dsp_write_ram(0xFFC0, 0x66);
    check(bus.dsp_read_ram(0xF3) == 0x55 &&
              bus.dsp_read_ram(0xFFC0) == 0x66,
          "DSP echo writes update physical RAM beneath I/O and IPL overlays");
    check(bus.dsp_register(0x0C) == 0x9A && bus.spc_read(0xF3) == 0x9A,
          "physical echo writes do not change the SPC700 DSP data port");
    check(bus.spc_read(0xFFC0) == 0xA9,
          "physical echo writes do not disable or replace the IPL overlay");

    bus.spc_write(0xFA, 2);
    bus.spc_write(0xF1, 0x01);
    bus.tick(127);
    check(bus.spc_read(0xFD) == 0, "timer 0 does not tick early");
    bus.tick(1);
    check(bus.spc_read(0xFD) == 0, "one stage-1 tick is below target two");
    bus.tick(128);
    check(bus.spc_read(0xFD) == 1 && bus.spc_read(0xFD) == 0,
          "timer 0 advances every 128 clocks and its output clears on read");
    bus.spc_write(0xF1, 0);
    bus.tick(64);
    bus.spc_write(0xF1, 1);
    bus.tick(63);
    check(bus.spc_read(0xFD) == 0,
          "enabling a timer does not reset the free-running stage-1 phase");
    bus.tick(1);
    bus.tick(128);
    check(bus.spc_read(0xFD) == 1,
          "timer stage 2 and 3 restart when CONTROL re-enables the timer");
    bus.spc_write(0xFC, 0); // zero target means 256, not zero clocks
    bus.spc_write(0xF1, 0x04);
    bus.tick(16 * 255);
    check(bus.spc_read(0xFF) == 0,
          "timer 2 target zero requires 256 stage-1 ticks");
    bus.tick(16);
    check(bus.spc_read(0xFF) == 1,
          "timer 2 runs at 16-clock intervals and wraps target zero");
    bus.reset();
    check(bus.has_ipl() && bus.spc_read(0xFFC0) == 0xA9 &&
              bus.host_read_port(0) == 0 && bus.dsp_register(0x0C) == 0,
          "reset clears runtime state without discarding supplied IPL image");
}

void test_vblank_nmi() {
    auto image = synthetic_program(0x40000, 0x20);
    constexpr std::array<std::uint8_t, 9> wait{
        0x78, 0xA9, 0x80, 0x8D, 0x00, 0x42, 0x80, 0xFE, 0xEA};
    constexpr std::array<std::uint8_t, 8> handler{
        0xAD, 0x10, 0x42, 0x85, 0x40, 0xE6, 0x41, 0x40};
    std::copy(wait.begin(), wait.end(), image.begin() + 0x104);
    std::copy(handler.begin(), handler.end(), image.begin() + 0x200);
    image[0x7FFA] = 0x00;
    image[0x7FFB] = 0x82;
    gameboy::SgbProgramRom rom(std::move(image));
    gameboy::SnesApuBus apu;
    gameboy::SnesHostCpu cpu(rom, apu);
    const auto run_until = [&](unsigned count) {
        while (cpu.timing().frames() < count) {
            if (cpu.step().error != gameboy::SnesHostCpu::Error::none) return false;
        }
        return true;
    };
    check(run_until(1) && cpu.debug_wram_byte(0x40) == 0x82 &&
              cpu.debug_wram_byte(0x41) == 1 && cpu.registers().s == 0x01FF &&
              cpu.registers().pc == 0x810A,
          "VBlank NMI vectors through $FFFA despite SEI and returns to interrupted PC");
    check(run_until(2) && cpu.debug_wram_byte(0x41) == 2,
          "One NMI is delivered per VBlank while enabled");
}

void test_spc_physical_ram_observer() {
    gameboy::SnesApuBus bus;
    struct Observation {
        unsigned count{};
        std::uint16_t address{};
        std::uint8_t value{};
    } seen;
    bus.set_spc_ram_write_observer(
        [](void* context, std::uint16_t address, std::uint8_t value) noexcept {
            auto& observation = *static_cast<Observation*>(context);
            ++observation.count;
            observation.address = address;
            observation.value = value;
        }, &seen);
    bus.spc_write(0xFFC0, 0x12);
    check(seen.count == 1 && seen.address == 0xFFC0 && seen.value == 0x12,
          "SPC physical RAM observer sees writes beneath IPL overlay");
    bus.spc_write(0xF4, 0x34);
    check(seen.count == 2 && seen.address == 0xF4 && seen.value == 0x34,
          "SPC physical RAM observer sees host-port overlay writes once");
    bus.dsp_write_ram(0xF4, 0x56);
    check(seen.count == 2,
          "DSP echo writeback is separate from SPC physical RAM observation");
    bus.reset();
    bus.spc_write(0x1234, 0x78);
    check(seen.count == 2, "APU reset detaches physical RAM observer");
}

void test_dsp_register_publication() {
    gameboy::SnesApuBus bus;
    bus.spc_write(0xF2, 0x8C);
    bus.spc_write(0xF3, 0x55);
    unsigned writes{};
    bus.set_dsp_write_observer(
        [](void* context, std::uint8_t, std::uint8_t) noexcept {
            ++*static_cast<unsigned*>(context);
        }, &writes);
    bus.set_spc_ram_write_observer(
        [](void* context, std::uint16_t, std::uint8_t) noexcept {
            ++*static_cast<unsigned*>(context);
        }, &writes);
    bus.dsp_publish_register(0x0C, 0xBA);
    check(bus.spc_read(0xF3) == 0xBA && bus.dsp_register(0x0C) == 0xBA &&
              bus.spc_read(0xF2) == 0x8C && bus.dsp_read_ram(0xF2) == 0x8C &&
              bus.dsp_read_ram(0xF3) == 0x55 && writes == 0,
          "DSP publication updates live readback without SPC selector/RAM/observer effects");
    bus.set_dsp_write_observer(nullptr);
    bus.set_spc_ram_write_observer(nullptr);
}

void test_timer_batching() {
    // Compare the fast bulk advance to a literal single-cycle reference
    // across target changes, enable transitions, and fractional phases.
    gameboy::SnesApuBus bulk;
    gameboy::SnesApuBus stepped;
    std::uint32_t random = 0x53474232U;
    const auto next = [&random]() {
        random ^= random << 13;
        random ^= random >> 17;
        random ^= random << 5;
        return random;
    };
    for (unsigned iteration = 0; iteration < 200; ++iteration) {
        const auto control = static_cast<std::uint8_t>(next() & 7U);
        bulk.spc_write(0xF1, control);
        stepped.spc_write(0xF1, control);
        for (unsigned timer = 0; timer < 3; ++timer) {
            const auto target = static_cast<std::uint8_t>(next() & 0xFFU);
            bulk.spc_write(static_cast<std::uint16_t>(0xFA + timer), target);
            stepped.spc_write(static_cast<std::uint16_t>(0xFA + timer), target);
        }
        const auto cycles = (next() % 2600U) + 1U;
        bulk.tick(cycles);
        for (unsigned cycle = 0; cycle < cycles; ++cycle) stepped.tick(1);
        for (unsigned timer = 0; timer < 3; ++timer) {
            const auto address = static_cast<std::uint16_t>(0xFD + timer);
            check(bulk.spc_read(address) == stepped.spc_read(address),
                  "batched timers agree with one-cycle stepping");
        }
    }

    bulk.reset();
    bulk.spc_write(0xFC, 1);
    bulk.spc_write(0xF1, 4);
    bulk.tick(16U * 1'000'000U);
    check(bulk.spc_read(0xFF) == (1'000'000U & 15U),
          "large timer advances keep only the hardware four-bit output");
}

void test_spc_read_observer() {
    gameboy::SnesApuBus bus; bus.reset();
    struct Seen { unsigned count{}; std::uint16_t address{}; } seen;
    const auto callback=+[](void* context,std::uint16_t address) noexcept {
        auto& s=*static_cast<Seen*>(context); ++s.count; s.address=address;
    };
    bus.set_spc_read_observer(callback,&seen);
    bus.spc_write(0x2B00,0x42); bus.dsp_write_ram(0x2B01,0x43);
    check(bus.dsp_read_ram(0x2B00)==0x42 && seen.count==0,"DSP inspection and writes bypass SPC reads");
    check(bus.spc_read(0x2B00)==0x42 && seen.count==1 && seen.address==0x2B00,"SPC read reports address only");
    bus.spc_write(0xFC,1); bus.spc_write(0xF1,4); bus.tick(16);
    check(bus.spc_read(0xFF)==1 && bus.spc_read(0xFF)==0 && seen.count==3,"read observation preserves timer read-clear");
    bus.host_write_port(0,0x55);
    check(bus.spc_read(0xF4)==0x55 && seen.count==4,"SPC port reads observed once");
    gameboy::SnesApuBus::IplRom ipl{}; ipl[0]=0x66; bus.install_ipl(ipl);
    check(bus.spc_read(0xFFC0)==0x66 && seen.count==5,"IPL overlay reads observed once");
    bus.set_spc_read_observer(nullptr); (void)bus.spc_read(0x2B00);
    check(seen.count==5,"SPC read observer detaches");
    bus.set_spc_read_observer(callback,&seen); bus.reset(); (void)bus.spc_read(0x2B00);
    check(seen.count==5,"bus reset clears SPC read binding");
}

void test_timer_write_observer() {
    gameboy::SnesApuBus bus,plain;bus.reset();plain.reset();
    struct Seen { gameboy::SnesApuBus* bus; unsigned count{},address{},value{}; bool after=true; } seen{&bus};
    const auto callback=+[](void* context,std::uint8_t address,std::uint8_t value) noexcept {
        auto& s=*static_cast<Seen*>(context);++s.count;s.address=address;s.value=value;
        s.after=s.after && (s.bus->dsp_read_ram(address)&(address==0xF1?7:255))==value;
    };
    bus.set_timer_write_observer(callback,&seen);
    for(unsigned i=0;i<3;++i) {
        const auto target=static_cast<std::uint8_t>(i==0?0:i==1?1:255);
        bus.spc_write(0xFA+i,target);plain.spc_write(0xFA+i,target);
        check(seen.count==i+1 && seen.address==0xFA+i && seen.value==target,"timer target writes observed exactly");
    }
    bus.spc_write(0xFA,0);plain.spc_write(0xFA,0);
    bus.host_write_port(0,42);plain.host_write_port(0,42);
    bus.spc_write(0xF1,0xB7);plain.spc_write(0xF1,0xB7);
    check(seen.count==5 && seen.address==0xF1 && seen.value==7 && seen.after,"timer enable mask only, after accepted effects");
    check(bus.spc_read(0xF4)==0,"control port-clear effect retained");
    bus.tick(32768);plain.tick(32768);
    for(unsigned a=0xFD;a<=0xFF;++a) check(bus.spc_read(a)==plain.spc_read(a),"timer write observer preserves counters");
    for(unsigned a:{0xF0,0xF2,0xF3,0xF4,0xFD,0x2B00}) bus.spc_write(a,42);
    bus.dsp_write_ram(0xF1,42);check(seen.count==5,"timer observer excludes other IO and DSP RAM writes");
    bus.set_timer_write_observer(nullptr);bus.spc_write(0xF1,0);
    bus.set_timer_write_observer(callback,&seen);bus.reset();bus.spc_write(0xFA,1);
    check(seen.count==5,"timer write observer detaches explicitly and on bus reset");
}

void test_timer_read_observer() {
    gameboy::SnesApuBus bus; bus.reset();
    struct Seen { unsigned count{},timer{}; bool nonzero{}; } seen;
    const auto callback=+[](void* context,std::uint8_t timer,bool nonzero) noexcept {
        auto& s=*static_cast<Seen*>(context);++s.count;s.timer=timer;s.nonzero=nonzero;
    };
    bus.set_timer_read_observer(callback,&seen);
    for (unsigned timer=0;timer<3;++timer) {
        bus.spc_write(0xFA+timer,1);bus.spc_write(0xF1,1U<<timer);
        bus.tick(timer==2?48:384); // Multiple ticks still report only nonzero.
        const auto value=bus.spc_read(0xFD+timer);
        check(value==3 && seen.count==2*timer+1 && seen.timer==timer && seen.nonzero,
              "timer observer preserves exact CPU output but reports only nonzero");
        check(bus.spc_read(0xFD+timer)==0 && seen.count==2*timer+2 && !seen.nonzero,
              "timer observation clears output exactly once");
    }
    bus.dsp_write_ram(0xFD,0x42);
    (void)bus.dsp_read_ram(0xFD);(void)bus.spc_read(0x2B00);(void)bus.spc_read(0xF4);
    check(seen.count==6,"timer observer excludes RAM inspection and other IO");
    bus.set_timer_read_observer(nullptr);(void)bus.spc_read(0xFD);
    check(seen.count==6,"timer observer detaches");
    bus.set_timer_read_observer(callback,&seen);bus.reset();(void)bus.spc_read(0xFD);
    check(seen.count==6,"bus reset detaches timer observer");
}

void test_spc_output_observer() {
    gameboy::SnesApuBus bus;
    bus.reset();
    struct Seen { gameboy::SnesApuBus* bus; unsigned count{}, mask{}; bool published=true; } seen{&bus};
    bus.set_spc_port_write_observer(+[](void* context,std::uint8_t port,std::uint8_t value) noexcept {
        auto& s=*static_cast<Seen*>(context); ++s.count;
        s.published=s.published && s.bus->host_read_port(port)==value &&
            s.bus->dsp_read_ram(0xF4+port)==value;
        if (port<4 && value==0x30+port) s.mask|=1U<<port;
    },&seen);
    for (unsigned port=0;port<4;++port) {
        bus.host_write_port(port,0x80+port);
        bus.spc_write(0xF4+port,0x30+port);
        check(bus.host_read_port(port)==0x30+port,"SPC output is published before observation");
    }
    bus.spc_write(0x100,0x30); bus.dsp_write_ram(0xF4,0x30);
    bus.spc_write(0xF2,0); bus.spc_write(0xF3,0x30);
    check(seen.count==4 && seen.mask==15 && seen.published,
          "only accepted SPC port writes notify after output/RAM publication");
    bus.set_spc_port_write_observer(nullptr); bus.spc_write(0xF4,0x30);
    check(seen.count==4,"SPC output observer detaches");
    bus.set_spc_port_write_observer(+[](void* context,std::uint8_t,std::uint8_t) noexcept {
        ++static_cast<Seen*>(context)->count;
    },&seen);
    bus.reset(); bus.spc_write(0xF4,0x30);
    check(seen.count==4,"bus reset clears output observer like other physical bus bindings");
}

void test_local_programs(const int argc, char** argv) {
    for (int index = 1; index < argc; ++index) {
        try {
            const auto rom = gameboy::SgbProgramRom::from_file(argv[index]);
            check(rom.reset_vector() >= 0x8000,
                  "local SGB program exposes an executable reset vector");
        } catch (const std::exception& error) {
            std::cerr << "FAIL: " << argv[index] << ": " << error.what() << '\n';
            ++failures;
        }
    }
}

} // namespace

int main(const int argc, char** argv) {
    test_program_mapping();
    test_portable_boot_instructions();
    test_vblank_nmi();
    test_apu_bus();
    test_spc_physical_ram_observer();
    test_dsp_register_publication();
    test_timer_batching();
    test_spc_output_observer();
    test_spc_read_observer();
    test_timer_read_observer();
    test_timer_write_observer();
    test_local_programs(argc, argv);
    return failures == 0 ? 0 : 1;
}
