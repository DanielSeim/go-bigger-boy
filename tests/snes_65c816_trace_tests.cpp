#include "snes_65c816_trace_cpu.hpp"
#include "snes_icd_gb_source.hpp"
#include "gameboy/snes_spc700.hpp"

#include <algorithm>
#include <cstdint>
#include <filesystem>
#include <iostream>
#include <string_view>
#include <vector>

namespace {

static_assert(sizeof(sgb_test::Snes65c816TraceCpu) < 192 * 1024,
              "trace CPU must leave room for multiple instances on Windows stacks");
static_assert(sgb_test::sgb_icd_target_gb_cycles(
                  21'477'273ULL, 5, gameboy::HardwareModel::sgb2) == 4'194'304ULL);
static_assert(sgb_test::sgb_icd_target_gb_cycles(
                  21'477'273ULL, 5, gameboy::HardwareModel::sgb) == 4'295'454ULL);
static_assert(sgb_test::sgb_icd_target_gb_cycles(
                  21'477'273ULL, 4, gameboy::HardwareModel::sgb2) == 5'242'880ULL);

int failures{};

void check(const bool condition, const char* message) {
    if (!condition) {
        std::cerr << "FAIL: " << message << '\n';
        ++failures;
    }
}

gameboy::SgbProgramRom program(const std::vector<std::uint8_t>& code) {
    std::vector<std::uint8_t> bytes(0x40000);
    bytes[0x7FD5] = 0x20;
    bytes[0x7FFC] = 0x04;
    bytes[0x7FFD] = 0x81;
    for (std::size_t i = 0; i < code.size(); ++i) bytes[0x0104 + i] = code[i];
    return gameboy::SgbProgramRom(std::move(bytes));
}

void test_add_absolute_indexed_x() {
    for (bool wide : {false, true}) for (bool wide_index : {false, true})
        for (bool crossing : {false, true}) {
            std::vector<std::uint8_t> code{
                0x18, 0xfb, 0xc2, 0x20, // Native, 16-bit accumulator.
                0xa9, 1, 0, 0x8d, 0, 2, // Store RHS=1 in WRAM $0200.
                0xa9, 0x7f, 0xab};       // Set hidden B for narrow ADC.
            if (!wide) { code.push_back(0xe2); code.push_back(0x20); }
            if (wide_index) { code.push_back(0xc2); code.push_back(0x10); }
            code.insert(code.end(), {0xa2, 1});
            if (wide_index) code.push_back(0);
            code.insert(code.end(), {0x18, 0xa9, 0x7f});
            if (wide) code.push_back(0x7f);
            const auto adc_pc = 0x8104 + code.size();
            code.insert(code.end(), {0x7d, static_cast<std::uint8_t>(crossing ? 0xff : 0xfe), 1});
            // Non-crossing case addresses $01ff rather than $0200; store RHS
            // there too, using an initial wide WRAM store without disturbing A.
            code[8] = crossing ? 0 : 0xff;
            code[9] = crossing ? 2 : 1;
            const auto rom = program(code);
            gameboy::SnesApuBus bus;
            sgb_test::Snes65c816TraceCpu cpu(rom, bus);
            while (cpu.registers().pc < adc_pc) {
                if (cpu.step().error != sgb_test::Snes65c816TraceCpu::Error::none) {
                    check(false, "indexed ADC setup supported"); break;
                }
            }
            const auto start = cpu.timing().clocks();
            check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
                  "ADC absolute,X supports accumulator/index widths and page crossing");
            check(cpu.registers().a == (wide ? 0x7f80 : 0xab80),
                  "indexed ADC uses indexed WRAM data and preserves narrow hidden B");
            check((cpu.registers().p & 0xc3) == (wide ? 0 : 0xc0),
                  "indexed ADC publishes arithmetic flags");
            check(cpu.timing().clocks() - start == (wide ? 40U : 32U) +
                      ((crossing || wide_index) ? 6U : 0U),
                  "indexed ADC charges width/page-cross internal cycles");
        }
    const auto decimal_rom = program({0xe2, 8, 0x7d, 0, 2});
    gameboy::SnesApuBus bus;
    sgb_test::Snes65c816TraceCpu decimal_cpu(decimal_rom, bus);
    check(decimal_cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
          "decimal ADC setup supported");
    check(decimal_cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::unsupported_opcode &&
          decimal_cpu.registers().pc == 0x8106, "unimplemented indexed decimal ADC traps without guessing");
}

void test_store_indirect_indexed_y() {
    for (bool wide : {false, true}) for (bool crossing : {false, true})
        for (bool unaligned_dp : {false, true}) for (bool wide_index : {false, true}) {
            std::vector<std::uint8_t> code{
                0x18, 0xfb, 0xc2, 0x20,
                0xa9, static_cast<std::uint8_t>(unaligned_dp), 0, 0x48, 0x2b, // PHA; PLD: D=0/1.
                0xa9, static_cast<std::uint8_t>(crossing ? 0xff : 0xfe), 1,
                0x8d, static_cast<std::uint8_t>(0x10 + unaligned_dp), 0}; // Pointer.
            if (wide_index) code.insert(code.end(), {0xc2, 0x10});
            code.insert(code.end(), {0xa0, 1});
            if (wide_index) code.push_back(1); // Y=$0101, not just its low byte.
            code.insert(code.end(), {0xa9, 0x80, 0xbe});
            if (!wide) code.insert(code.end(), {0xe2, 0x20});
            const auto store_pc = 0x8104 + code.size();
            code.insert(code.end(), {0x91, 0x10});
            if (!wide) code.insert(code.end(), {0xc2, 0x20}); // Inspect both stored bytes.
            code.insert(code.end(), {0xad,
                static_cast<std::uint8_t>(crossing ? 0 : 0xff),
                static_cast<std::uint8_t>((crossing ? 2 : 1) + (wide_index ? 1 : 0))});
            const auto rom = program(code);
            gameboy::SnesApuBus bus;
            sgb_test::Snes65c816TraceCpu cpu(rom, bus);
            while (cpu.registers().pc < store_pc) {
                if (cpu.step().error != sgb_test::Snes65c816TraceCpu::Error::none) {
                    check(false, "indirect store setup supported"); break;
                }
            }
            const auto flags = cpu.registers().p;
            const auto start = cpu.timing().clocks();
            check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
                  cpu.registers().p == flags && cpu.registers().a == 0xbe80,
                  "STA (dp),Y supports both widths without changing flags/accumulator");
            check(cpu.timing().clocks() - start == (wide ? 54U : 46U) + (unaligned_dp ? 6U : 0U),
                  "indirect store always charges indexing and direct-page alignment cycles");
            if (!wide) check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
                             "indirect store byte inspection widens accumulator");
            check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
                  cpu.registers().a == (wide ? 0xbe80 : 0x0080),
                  "indirect store uses full index and writes exactly the selected width");
        }
}

void test_native_width_and_apu_mapping() {
    const auto rom = program({
        0x78,             // SEI
        0x18, 0xFB,       // CLC; XCE: enter native mode
        0xC2, 0x10,       // REP #$10: 16-bit X/Y
        0xA2, 0x34, 0x12, // LDX #$1234
        0x9A,             // TXS
        0xE2, 0x10,       // SEP #$10: 8-bit X/Y
        0xA9, 0x5A,       // LDA #$5A
        0x8D, 0x40, 0x21, // STA $2140
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 9; ++i) {
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "native startup instructions are supported");
    }
    check(!cpu.registers().e && cpu.registers().s == 0x1234 &&
              cpu.registers().x == 0x34,
          "native stack survives index-width narrowing");
    check(cpu.apu_write_count() == 1 &&
              cpu.apu_write(0).step == 9 &&
              cpu.apu_write(0).port == 0 &&
              cpu.apu_write(0).value == 0x5A &&
              apu.spc_read(0xF4) == 0x5A,
          "SNES CPU write reaches the independent APU input port");
}

void test_cycle_apu_rendezvous() {
    const auto rom = program({
        0xA9, 0x5A, 0x8D, 0x40, 0x21,
        0xAD, 0x41, 0x21, 0x80, 0xF8,
    });
    gameboy::SnesApuBus bus;
    gameboy::SnesApuBus::IplRom ipl{};
    const std::uint8_t code[]{0xE4, 0xF4, 0xC4, 0xF5, 0x2F, 0xFA};
    for (unsigned i = 0; i < sizeof(code); ++i) ipl[i] = code[i];
    bus.install_ipl(ipl);
    gameboy::SnesSpc700 spc(bus);
    spc.set_cycle_bus_enabled(true);
    sgb_test::Snes65c816TraceCpu cpu(rom, bus, &spc);
    cpu.set_cycle_apu_sync_enabled(true);
    bool suspended{};
    bool response{};
    for (unsigned i = 0; i < 100; ++i) {
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "cycle-rendezvous synthetic host/SPC exchange executes");
        const auto target = cpu.timing().clocks() * 1'024'000ULL / 21'477'273ULL;
        check(cpu.spc_cycles() == target && spc.cycles() == target,
              "SPC catches up exactly without instruction-tail overshoot");
        suspended |= spc.instruction_pending();
        response |= bus.host_read_port(1) == 0x5A;
    }
    check(suspended && response,
          "host accesses interleave with pending SPC instructions and receive the response");
}

void test_fractional_apu_rendezvous() {
    const auto rom = program({0xAD, 0x40, 0x21, 0x80, 0xFB});
    gameboy::SnesApuBus bus;
    gameboy::SnesApuBus::IplRom ipl{};
    bus.install_ipl(ipl); // NOP stream, no firmware needed.
    gameboy::SnesSpc700 spc(bus);
    spc.set_cycle_bus_enabled(true);
    sgb_test::Snes65c816TraceCpu cpu(rom, bus, &spc);
    cpu.set_fractional_apu_sync_enabled(true);
    std::uint64_t sampled{};
    cpu.set_apu_port_observer([](void* context, std::uint64_t clock, char kind,
                                std::uint16_t, std::uint8_t) noexcept {
        if (kind == 'h') *static_cast<std::uint64_t*>(context) = clock;
    }, &sampled);
    bool odd_target{};
    for (unsigned i = 0; i < 100; ++i) {
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "fractional APU synthetic host reads execute");
        const auto target = cpu.timing().clocks() * 2'048'000ULL / 21'477'273ULL;
        check(spc.half_cycles() == target,
              "fractional scheduler catches up exactly without rounding to a full clock");
        odd_target |= target % 2 != 0;
        if (i % 2 == 0) check(sampled + 4 == cpu.timing().clocks(),
              "SNES APU read samples before its four-master-clock tail");
    }
    check(odd_target, "fractional rendezvous includes odd half-clock targets");
}

void test_fail_closed() {
    auto rom = program({0xAD, 0x3E, 0x21}); // LDA $213E: unmodeled sprite status
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    const auto read = cpu.step();
    check(read.error == sgb_test::Snes65c816TraceCpu::Error::unsupported_read &&
              read.address == 0x00213E && cpu.apu_write_count() == 0,
          "unknown control-flow-relevant I/O reads trap");

    rom = program({0x02}); // COP is not silently treated as NOP
    sgb_test::Snes65c816TraceCpu unknown(rom, apu);
    const auto opcode = unknown.step();
    check(opcode.error == sgb_test::Snes65c816TraceCpu::Error::unsupported_opcode &&
              opcode.opcode == 0x02 && opcode.pc == 0x8104,
          "unsupported opcode reports its original PC");

    rom = program({0x80, 0xFE}); // BRA self while SPC fetches unsupported STOP
    gameboy::SnesApuBus::IplRom ipl{};
    ipl[0] = 0xFF;
    apu.install_ipl(ipl);
    gameboy::SnesSpc700 spc(apu);
    sgb_test::Snes65c816TraceCpu coupled(rom, apu, &spc);
    sgb_test::Snes65c816TraceCpu::StepResult synchronized{};
    for (unsigned i = 0; i < 16; ++i) {
        synchronized = coupled.step();
        if (synchronized.error != sgb_test::Snes65c816TraceCpu::Error::none)
            break;
    }
    check(synchronized.error ==
              sgb_test::Snes65c816TraceCpu::Error::unsupported_spc_opcode &&
              synchronized.address == 0xFFC0,
          "SPC error during 65C816 opcode fetch is not mislabeled as a host opcode");
}

void test_icd_wram_port_dma() {
    struct Stream final : sgb_test::SnesIcdTraceSource {
        unsigned reads{};
        std::array<std::uint64_t, 3> clocks{};
        bool read(std::uint16_t address, std::uint64_t clock,
                  std::uint8_t& value) noexcept override {
            if (address != 0x7800 || reads == clocks.size()) return false;
            clocks[reads] = clock;
            value = static_cast<std::uint8_t>(0xA0U + reads++);
            return true;
        }
        bool write(std::uint16_t, std::uint64_t,
                   std::uint8_t) noexcept override { return false; }
    } source;
    std::vector<std::uint8_t> code;
    const auto store = [&code](const std::uint16_t address,
                               const std::uint8_t value) {
        code.insert(code.end(), {0xA9, value, 0x8D,
            static_cast<std::uint8_t>(address),
            static_cast<std::uint8_t>(address >> 8)});
    };
    store(0x2181, 0xFE);
    store(0x2182, 0xFF);
    store(0x2183, 0x01);
    store(0x4300, 0x08); // A-bus to B-bus, fixed source, mode 0.
    store(0x4301, 0x80); // WRAM data port.
    store(0x4302, 0x00);
    store(0x4303, 0x78);
    store(0x4304, 0x00);
    store(0x4305, 0x03);
    store(0x4306, 0x00);
    const auto icd_setup = code;
    store(0x4310, 0x08);
    store(0x4311, 0x18);
    store(0x4312, 0x00);
    store(0x4313, 0x40);
    store(0x4314, 0x7E);
    store(0x4315, 0x02);
    store(0x4316, 0x00);
    auto mixed_code = std::move(code);
    code = icd_setup;
    store(0x420B, 0x01);
    store(0x2180, 0xA3); // Direct port write after DMA wraps WMADD.
    gameboy::SnesApuBus apu;
    const auto rom = program(code);
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    cpu.set_icd_source(&source);
    struct DmaStart {
        std::uint64_t clock{};
        unsigned channel{}, calls{};
        std::array<std::uint8_t, 7> registers{};
    } observed;
    cpu.set_dma_start_observer([](void* context, std::uint64_t clock, unsigned channel,
                                  const std::uint8_t* registers) noexcept {
        auto& dma = *static_cast<DmaStart*>(context);
        ++dma.calls;
        dma.clock = clock;
        dma.channel = channel;
        std::copy_n(registers, dma.registers.size(), dma.registers.begin());
    }, &observed);
    for (unsigned i = 0; i < 24; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "ICD WRAM DMA setup and transfer execute");
    check(source.reads == 3 && cpu.debug_wram_byte(0x1FFFE) == 0xA0 &&
              cpu.debug_wram_byte(0x1FFFF) == 0xA1 &&
              cpu.debug_wram_byte(0) == 0xA2 &&
              cpu.debug_wram_byte(1) == 0xA3 &&
              cpu.wram_port_address() == 2,
          "fixed ICD stream DMA and direct WMDATA wrap at 128 KiB");
    check(cpu.dma_register(0, 5) == 0 && cpu.dma_register(0, 6) == 0,
          "completed DMA clears transfer count");
    check(observed.calls == 1 && observed.channel == 0 && observed.clock < cpu.timing().clocks()
              && observed.registers == std::array<std::uint8_t, 7>{8, 0x80, 0, 0x78, 0, 3, 0},
          "DMA observer sees the original count, mode and addresses before the transfer");

    mixed_code.insert(mixed_code.end(), {0xA9, 3, 0x8D, 0x0B, 0x42, 0xEA});
    const auto mixed_rom = program(mixed_code);
    Stream timed_source;
    sgb_test::Snes65c816TraceCpu timed(mixed_rom, apu);
    timed.set_icd_source(&timed_source);
    timed.set_ppu_dma_timing_enabled(true);
    timed.set_icd_dma_timing_enabled(true);
    for (unsigned i = 0; i < 36; ++i)
        check(timed.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "mixed timed DMA setup executes");
    const auto request = timed.timing().clocks();
    check(timed_source.reads == 0 && timed.dma_register(0, 5) == 3,
          "timed ICD DMA waits for the next bus access");
    check(timed.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              timed.dma_register(0, 5) == 0 && timed.dma_register(1, 5) == 0 &&
              timed_source.reads == 3 && timed.debug_wram_byte(0x1FFFE) == 0xA0 &&
              timed.debug_wram_byte(0x1FFFF) == 0xA1 &&
              timed.debug_wram_byte(0) == 0xA2 && timed.wram_port_address() == 1,
          "one timed DMA request runs both channels and preserves the ICD byte stream");
    const auto alignment = 8U - request % 8U;
    const auto first_slot = request + alignment + 24U;
    const auto resume_alignment = 8U - alignment % 8U;
    check(timed_source.clocks == std::array{first_slot, first_slot + 8, first_slot + 16} &&
              timed.timing().clocks() - timed_source.clocks.back() == 24U + resume_alignment + 14U,
          "ICD reads and following PPU DMA use eight-clock slots before the CPU resumes");

    code.clear();
    store(0x4300, 0x00); // Incrementing source is not modeled here.
    store(0x4301, 0x80);
    store(0x4302, 0x00);
    store(0x4303, 0x78);
    store(0x4305, 0x01);
    store(0x420B, 0x01);
    const auto unsupported_rom = program(code);
    sgb_test::Snes65c816TraceCpu unsupported(unsupported_rom, apu);
    unsupported.set_icd_source(&source);
    for (unsigned i = 0; i < 11; ++i)
        check(unsupported.step().error ==
                  sgb_test::Snes65c816TraceCpu::Error::none,
              "unsupported DMA setup executes");
    const auto result = unsupported.step();
    check(result.error ==
              sgb_test::Snes65c816TraceCpu::Error::unsupported_write &&
              result.address == 0x420B && source.reads == 3,
          "unsupported WRAM DMA fails before consuming ICD bytes");

    code.clear();
    store(0x4300, 0x08);
    store(0x4301, 0x18);
    store(0x4302, 0x00);
    store(0x4303, 0x78);
    store(0x4305, 0x01);
    store(0x420B, 0x01);
    const auto side_effect_rom = program(code);
    sgb_test::Snes65c816TraceCpu side_effect(side_effect_rom, apu);
    side_effect.set_icd_source(&source);
    side_effect.set_ppu_dma_timing_enabled(true);
    for (unsigned i = 0; i < 11; ++i)
        check(side_effect.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "PPU DMA side-effect source setup executes");
    check(side_effect.step().error == sgb_test::Snes65c816TraceCpu::Error::unsupported_write &&
              source.reads == 3,
          "timing-only PPU DMA rejects ICD sources without consuming bytes");
}

void test_host_rmw_bus_timing() {
    for (const bool corrected : {false, true}) {
        const auto rom = program({0xE6, 0x10, 0xEE, 0x40, 0x21});
        gameboy::SnesApuBus apu;
        apu.spc_write(0xF4, 0x55);
        sgb_test::Snes65c816TraceCpu cpu(rom, apu);
        cpu.set_host_bus_timing_enabled(corrected);
        const auto start = cpu.timing().clocks();
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "original INC direct-page executes");
        check(cpu.timing().clocks() - start == (corrected ? 38U : 40U),
              "65816 RMW uses a six-clock idle, not an eight-clock old-value write");
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "original INC APU port executes");
        check(cpu.apu_write_count() == (corrected ? 1U : 2U) &&
                  cpu.apu_write(cpu.apu_write_count() - 1).value == 0x56,
              "65816 RMW does not send a false old-value command to the APU");
    }
    for (const auto opcode : {0xE6, 0xC6, 0x06, 0x46, 0x26}) {
        const auto rom = program({0xA9, 0x55, 0x85, 0x10,
                                  static_cast<std::uint8_t>(opcode), 0x10});
        gameboy::SnesApuBus apu;
        sgb_test::Snes65c816TraceCpu cpu(rom, apu);
        cpu.set_host_bus_timing_enabled(true);
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
                  cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "original direct-page RMW fixture initializes memory");
        const auto start = cpu.timing().clocks();
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
                  cpu.timing().clocks() - start == 38,
              "all corrected direct-page RMW opcodes use the same six-clock idle");
    }
    const auto rom = program({0x2E, 0x40, 0x21});
    gameboy::SnesApuBus apu;
    apu.spc_write(0xF4, 0x55);
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    cpu.set_host_bus_timing_enabled(true);
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              cpu.apu_write_count() == 1 && cpu.apu_write(0).value == 0xAA,
          "absolute rotate also avoids an old-value APU command");
}

void test_apu_clock_profile() {
    const auto rom = program({0x18, 0x80, 0xFD});
    gameboy::SnesApuBus apu;
    gameboy::SnesApuBus::IplRom ipl{};
    apu.install_ipl(ipl);
    gameboy::SnesSpc700 spc(apu);
    spc.set_cycle_bus_enabled(true);
    sgb_test::Snes65c816TraceCpu cpu(rom, apu, &spc);
    check(cpu.apu_clock_hz() == 1024000 && !cpu.set_apu_clock_hz(0) &&
              !cpu.set_apu_clock_hz(1025281) && !cpu.set_apu_clock_hz(1100032),
          "diagnostic oscillator profile rejects invalid frequencies");
    check(cpu.set_apu_clock_hz(1025280), "reference oscillator profile accepted before execution");
    cpu.set_fractional_apu_sync_enabled(true);
    for (unsigned i = 0; i < 1000; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "original clock-profile loop executes");
    check(spc.half_cycles() == cpu.timing().clocks() * 2050560ULL / 21477273ULL &&
              !cpu.set_apu_clock_hz(1024000) && cpu.apu_clock_hz() == 1025280,
          "reference oscillator uses exact rational rendezvous and cannot change mid-run");
}

void test_ppu_dma_stall() {
    // Original program: transfer a WRAM byte to VRAM, then execute BRA.
    // Compare two sizes so setup/alignment cancels without a firmware fixture.
    const auto run = [](unsigned count, std::uint8_t mode = 8) {
        std::vector<std::uint8_t> code;
        const auto store = [&code](std::uint16_t address, std::uint8_t value) {
            code.insert(code.end(), {0xA9, value, 0x8D,
                static_cast<std::uint8_t>(address),
                static_cast<std::uint8_t>(address >> 8)});
        };
        store(0x4300, mode);
        store(0x4301, 0x18);
        store(0x4302, 0x00);
        store(0x4303, 0x00);
        store(0x4304, 0x7E);
        store(0x4305, static_cast<std::uint8_t>(count));
        store(0x4306, static_cast<std::uint8_t>(count >> 8));
        store(0x420B, 1);
        code.insert(code.end(), {0x80, 0x00}); // BRA to the next instruction.
        const auto rom = program(code);
        gameboy::SnesApuBus apu;
        gameboy::SnesApuBus::IplRom ipl{}; // Original all-NOP SPC program.
        apu.install_ipl(ipl);
        gameboy::SnesSpc700 spc(apu);
        spc.set_cycle_bus_enabled(true);
        sgb_test::Snes65c816TraceCpu cpu(rom, apu, &spc);
        cpu.set_fractional_apu_sync_enabled(true);
        cpu.set_ppu_dma_timing_enabled(true);
        for (unsigned i = 0; i < 17; ++i)
            check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
                  "original PPU DMA timing program executes");
        check(cpu.dma_register(0, 5) == 0 && cpu.dma_register(0, 6) == 0,
              "PPU DMA completes and clears count");
        check(spc.half_cycles() == cpu.timing().clocks() * 2048000ULL / 21477273ULL,
              "SPC continues clocking through PPU DMA and refresh");
        const auto address = cpu.dma_register(0, 2) | (unsigned(cpu.dma_register(0, 3)) << 8);
        const auto expected = (mode & 8) ? 0U : ((mode & 16) ? (65536U - count) & 0xFFFFU : count & 0xFFFFU);
        check(address == expected, "PPU DMA fixed/increment/decrement source bookkeeping");
        return cpu.timing().clocks();
    };
    check(run(9) - run(1) == 64,
          "eight additional PPU DMA bytes stall the CPU for 64 master clocks");
    check(run(0) > 524288,
          "zero PPU DMA count transfers 65536 bytes including refresh stalls");
    check(run(9, 0) == run(9, 16), "source direction does not change DMA bus-slot timing");
    check(run(9, 0x80) == run(9, 0), "timing-only reverse PPU DMA retains the same bus slots");
}

void test_host_math_results() {
    const auto rom = program({
        0xA9, 0x12, 0x8D, 0x02, 0x42, // Multiplicand 18.
        0xA9, 0x34, 0x8D, 0x03, 0x42, // Multiplier 52.
        0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x18,
        0xAD, 0x16, 0x42,             // Product low = $A8.
        0xAD, 0x17, 0x42,             // Product high = $03.
        0xA9, 0x34, 0x8D, 0x04, 0x42,
        0xA9, 0x12, 0x8D, 0x05, 0x42,
        0xA9, 0x10, 0x8D, 0x06, 0x42,
        0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x18,
        0xAD, 0x14, 0x42,             // Quotient low = $23.
        0xAD, 0x15, 0x42,             // Quotient high = $01.
        0xAD, 0x16, 0x42,             // Remainder = $04.
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 12; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "host multiplication setup and delay execute");
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              (cpu.registers().a & 0xFFU) == 0xA8,
          "host multiplication low byte is visible");
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              (cpu.registers().a & 0xFFU) == 0x03,
          "host multiplication high byte is visible");
    for (unsigned i = 0; i < 14; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "host division setup and delay execute");
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              (cpu.registers().a & 0xFFU) == 0x23,
          "host division quotient low byte is visible");
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              (cpu.registers().a & 0xFFU) == 0x01,
          "host division quotient high byte is visible");
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              (cpu.registers().a & 0xFFU) == 0x04,
          "host division remainder is visible");

    const auto early_rom = program({
        0xA9, 0x03, 0x8D, 0x02, 0x42,
        0xA9, 0x07, 0x8D, 0x03, 0x42,
        0xAD, 0x16, 0x42,
    });
    sgb_test::Snes65c816TraceCpu early(early_rom, apu);
    for (unsigned i = 0; i < 4; ++i)
        check(early.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "early host math setup executes");
    check(early.step().error ==
              sgb_test::Snes65c816TraceCpu::Error::unsupported_read,
          "intermediate hardware math result fails closed");

    const auto unknown_quotient_rom = program({
        0xA9, 0x03, 0x8D, 0x02, 0x42,
        0xA9, 0x07, 0x8D, 0x03, 0x42,
        0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x18,
        0xAD, 0x14, 0x42,
    });
    sgb_test::Snes65c816TraceCpu unknown_quotient(unknown_quotient_rom, apu);
    for (unsigned i = 0; i < 12; ++i)
        check(unknown_quotient.step().error ==
                  sgb_test::Snes65c816TraceCpu::Error::none,
              "unknown quotient setup executes");
    check(unknown_quotient.step().error ==
              sgb_test::Snes65c816TraceCpu::Error::unsupported_read,
          "multiplication does not fabricate an uninitialized quotient");
}

void test_lsr_direct_page() {
    const auto rom = program({
        0xA9, 0x03, 0x85, 0x20, // LDA #3; STA $20
        0x46, 0x20,             // LSR $20 -> 1, carry set
        0xA5, 0x20,             // LDA $20
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 4; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "LSR direct-page fixture executes");
    check(cpu.debug_wram_byte(0x20) == 1 &&
              (cpu.registers().a & 0xFFU) == 1 &&
              (cpu.registers().p & 1U) != 0,
          "LSR direct-page writes shifted value and old bit zero to carry");
}

void test_asl_direct_page() {
    const auto rom = program({
        0xA9, 0x81, 0x85, 0x20, // LDA #$81; STA $20
        0x06, 0x20,             // ASL $20 -> 2, carry set
        0xA5, 0x20,
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 4; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "ASL direct-page fixture executes");
    check(cpu.debug_wram_byte(0x20) == 2 &&
              (cpu.registers().a & 0xFFU) == 2 &&
              (cpu.registers().p & 1U) != 0,
          "ASL direct-page writes shifted value and old top bit to carry");
}

void test_icd_source_contract() {
    struct Source final : sgb_test::SnesIcdTraceSource {
        std::uint16_t read_address{};
        std::uint16_t write_address{};
        std::uint64_t read_clock{};
        std::uint64_t write_clock{};
        std::uint8_t written{};
        bool permit_read{true};
        bool permit_write{true};

        bool read(const std::uint16_t address, const std::uint64_t clock,
                  std::uint8_t& value) noexcept override {
            read_address = address;
            read_clock = clock;
            value = 0x5A;
            return permit_read;
        }
        bool write(const std::uint16_t address, const std::uint64_t clock,
                   const std::uint8_t value) noexcept override {
            write_address = address;
            write_clock = clock;
            written = value;
            return permit_write;
        }
    } source;
    const auto rom = program({0xAD, 0x00, 0x60, 0x8D, 0x03, 0x60});
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    cpu.set_icd_source(&source);
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              (cpu.registers().a & 0xFFU) == 0x5A &&
              source.read_address == 0x6000 && source.read_clock != 0,
          "ICD status read uses only the attached source and SNES clock");
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              source.write_address == 0x6003 && source.written == 0x5A &&
              source.write_clock >= source.read_clock,
          "ICD control write reaches the attached source");

    source.permit_read = false;
    sgb_test::Snes65c816TraceCpu missing(rom, apu);
    missing.set_icd_source(&source);
    const auto read = missing.step();
    check(read.error == sgb_test::Snes65c816TraceCpu::Error::unsupported_read &&
              read.address == 0x6000,
          "attached ICD source cannot invent missing status data");

    source.permit_write = false;
    const auto write_rom = program({0xA9, 0x80, 0x8D, 0x03, 0x60});
    sgb_test::Snes65c816TraceCpu rejected(write_rom, apu);
    rejected.set_icd_source(&source);
    check(rejected.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
          "write-rejection setup executes");
    const auto write = rejected.step();
    check(write.error == sgb_test::Snes65c816TraceCpu::Error::unsupported_write &&
              write.address == 0x6003,
          "attached ICD source can reject unsupported controls");
}

void test_branch_carry_set() {
    const auto rom = program({
        0xA9, 0x00,       // LDA #0
        0x38,             // SEC
        0xB0, 0x02,       // BCS +2
        0xA9, 0xFF,       // skipped LDA
        0xA9, 0x42,       // LDA #$42
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              cpu.registers().pc == 0x810B &&
              cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              (cpu.registers().a & 0xFFU) == 0x42,
          "BCS takes the positive branch when carry is set");
}

void test_compare_y_immediate() {
    const auto rom = program({0xA0, 0x10, 0xC0, 0x10});
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              cpu.registers().y == 0x10 &&
              (cpu.registers().p & 0x83U) == 0x03,
          "CPY #imm compares Y without modifying it");
}

void test_compare_index_absolute(bool x_index) {
    const std::uint8_t load = x_index ? 0xA2 : 0xA0;
    const std::uint8_t compare = x_index ? 0xEC : 0xCC;
    const auto rom = program({
        0x18, 0xFB,                   // Enter native mode.
        0xC2, 0x30,                   // 16-bit accumulator and index.
        0xA9, 0x42, 0x01,
        0x8D, 0x00, 0x02,             // WRAM $0200 = $0142.
        load, 0x42, 0x00,
        compare, 0x00, 0x02,          // Less than in 16 bits.
        0xE2, 0x10,
        compare, 0x00, 0x02,          // Equal in 8 bits.
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned instruction = 0; instruction < 9; ++instruction) {
        const auto before = cpu.timing().clocks();
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "CPX/CPY absolute program executes");
        const auto index = x_index ? cpu.registers().x : cpu.registers().y;
        if (instruction == 6)
            check(index == 0x42 && (cpu.registers().p & 0x83U) == 0x80 &&
                      cpu.timing().clocks() - before == 40,
                  "wide index compare reads both memory bytes and preserves the index");
        if (instruction == 8)
            check(index == 0x42 && (cpu.registers().p & 0x83U) == 0x03 &&
                      cpu.timing().clocks() - before == 32,
                  "narrow index compare reads one byte and preserves the index");
    }
}

void test_compare_absolute_indexed_x() {
    const auto rom = program({
        0xA2, 0x01,       // LDX #1
        0xA9, 0x42,       // LDA #$42
        0x8D, 0x10, 0x00, // STA $0010
        0xA9, 0x40,       // LDA #$40
        0xDD, 0x0F, 0x00, // CMP $000F,X
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 4; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "CMP abs,X setup executes");
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              (cpu.registers().a & 0xFFU) == 0x40 &&
              (cpu.registers().p & 0x83U) == 0x80,
          "CMP abs,X compares indexed data and preserves A");
}

void test_compare_absolute_indexed_y() {
    const auto rom = program({
        0xA0, 0x01,       // LDY #1
        0xA9, 0x42,       // LDA #$42
        0x8D, 0x10, 0x00, // STA $0010
        0xA9, 0x40,       // LDA #$40
        0xD9, 0x0F, 0x00, // CMP $000F,Y
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 5; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "CMP abs,Y program executes");
    check((cpu.registers().a & 0xFFU) == 0x40 &&
              (cpu.registers().p & 0x83U) == 0x80,
          "CMP abs,Y compares indexed data and preserves A");
}

void test_compare_long_indexed_x() {
    const auto rom = program({
        0x18, 0xFB, 0xC2, 0x30,   // Native, 16-bit A and X.
        0xA9, 0x55, 0x99,
        0x8F, 0xFF, 0xFF, 0x7E,   // Low operand byte at the bank boundary.
        0xA9, 0x91, 0x42,
        0x8F, 0x00, 0x00, 0x7F,   // High operand byte and 8-bit test data.
        0xA2, 0xFF, 0x01,
        0xA9, 0x55, 0x91,
        0xDF, 0x00, 0xFE, 0x7E,   // CMP $7EFE00,X reads $7EFFFF and $7F0000.
        0xE2, 0x20, 0xE8, 0xA9, 0x90,
        0xDF, 0x00, 0xFE, 0x7E,   // CMP $7EFE00,X reads $7F0000 only.
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 9; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "CMP long,X setup executes");
    auto start = cpu.timing().clocks();
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              cpu.registers().a == 0x9155 && (cpu.registers().p & 0x83U) == 0x03 &&
              cpu.timing().clocks() - start == 48,
          "16-bit CMP long,X reads across banks and preserves A in six bus cycles");
    for (unsigned i = 0; i < 3; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "CMP long,X switches to an 8-bit accumulator");
    start = cpu.timing().clocks();
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              cpu.registers().a == 0x9190 && (cpu.registers().p & 0x83U) == 0x80 &&
              cpu.timing().clocks() - start == 40,
          "8-bit CMP long,X carries the index across banks and preserves B in five bus cycles");
}

void test_and_absolute_indexed(bool use_y) {
    // Bank $7E deliberately contains a different word at the wrapped
    // address from bank $7F. Exercise both effective-address carries.
    for (bool wide : {false, true}) for (bool wide_index : {false, true})
        for (const std::uint16_t base : {0x10FE, 0x10FF, 0xFFFE, 0xFFFF}) {
            std::vector<std::uint8_t> code{
                0x18, 0xFB, 0xC2, 0x20, // Native, 16-bit A.
                0xA9, 0x00, 0x00,
                0x8F, 0x00, 0x00, 0x7E, // Decoy for incorrectly wrapped addresses.
                0xA9, 0x80, 0x80,
                0x8F, 0xFF, 0x10, 0x7E,
                0x8F, 0x00, 0x11, 0x7E,
                0x8F, 0x00, 0x00, 0x7F,
                0xA9, 0x00, 0x80,
                0x8F, 0xFE, 0xFF, 0x7E, // Low byte at 7E:FFFF, high at 7F:0000.
                0xE2, 0x20, 0xA9, 0x7E, 0x48, 0xAB}; // Set data bank $7E.
            if (wide_index) code.insert(code.end(), {0xC2, 0x10});
            code.insert(code.end(), {static_cast<std::uint8_t>(use_y ? 0xA0 : 0xA2), 0x01});
            if (wide_index) code.push_back(0);
            code.insert(code.end(), {0xC2, 0x20, 0xA9, 0xFF, 0xFF, 0x38});
            if (!wide) code.insert(code.end(), {0xE2, 0x20});
            const auto and_pc = 0x8104 + code.size();
            code.insert(code.end(), {static_cast<std::uint8_t>(use_y ? 0x39 : 0x3D),
                                     static_cast<std::uint8_t>(base),
                                     static_cast<std::uint8_t>(base >> 8)});
            const auto rom = program(code);
            gameboy::SnesApuBus apu;
            sgb_test::Snes65c816TraceCpu cpu(rom, apu);
            while (cpu.registers().pc < and_pc) {
                if (cpu.step().error != sgb_test::Snes65c816TraceCpu::Error::none) {
                    check(false, "absolute indexed AND test setup executes");
                    break;
                }
            }
            const auto start = cpu.timing().clocks();
            const auto horizontal = cpu.timing().horizontal_clock();
            if (cpu.step().error != sgb_test::Snes65c816TraceCpu::Error::none) {
                check(false, "absolute indexed AND is implemented");
                continue;
            }
            check(cpu.registers().a == (wide ? 0x8080 : 0xFF80) &&
                      (cpu.registers().p & 0x83U) == 0x81U && cpu.registers().db == 0x7e,
                  "absolute indexed AND reads the indexed word and preserves carry and data bank");
            const auto bus_clocks = (wide ? 40U : 32U) +
                ((base & 0xffU) == 0xffU || wide_index ? 6U : 0U);
            const auto refresh = horizontal <= 538 && horizontal + bus_clocks > 538 ? 40U : 0U;
            check(cpu.timing().clocks() - start == bus_clocks + refresh,
                  "absolute indexed AND charges operand width and index or page-cross timing");
        }
}

void test_test_and_set_direct() {
    const auto rom = program({
        0xA9, 0x80, // LDA #$80
        0x04, 0x10, // TSB $10, Z=1
        0x04, 0x10, // TSB $10, Z=0
        0xA5, 0x10, // LDA $10
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              (cpu.registers().p & 0x02U) != 0 &&
              cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              (cpu.registers().p & 0x02U) == 0 &&
              cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              (cpu.registers().a & 0xFFU) == 0x80,
          "TSB dp tests old bits then sets masked bits");
}

void test_indexed_indirect_jump() {
    const auto rom = program({
        0xA2, 0x01,       // LDX #1
        0x7C, 0x0F, 0x81, // JMP ($810F,X), pointer at $8110
        0, 0, 0, 0, 0, 0, 0, // pad to $8110
        0x20, 0x81,       // target $8120
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              cpu.registers().pc == 0x8120,
          "JMP (abs,X) reads pointer in current program bank");
}

void test_ppu_counter_latch() {
    const auto rom = program({
        0xAD, 0x37, 0x21, // LDA $2137, open bus = last operand $21
        0xAD, 0x3C, 0x21, // LDA $213C, H low
        0xAD, 0x3C, 0x21, // LDA $213C, H high
        0xAD, 0x3F, 0x21, // LDA $213F, reset H/V read toggles
        0xAD, 0x3C, 0x21, // LDA $213C, H low again
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              (cpu.registers().a & 0xFFU) == 0x21,
          "$2137 latches counters and reads undriven CPU data bus");
    for (unsigned i = 0; i < 4; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "latched H counter and status reads are supported");
}

void test_ppu_horizontal_long_dots() {
    const auto rom = program({
        0xAD, 0x37, 0x21, // Latch the PPU counters.
        0xAD, 0x3C, 0x21, // Read the two halves of the latched H value.
        0xAD, 0x3C, 0x21,
    });
    for (const bool short_line : {false, true}) {
        struct Sample { unsigned clock; unsigned dot; };
        const auto samples = std::array{
            Sample{1291, 322}, Sample{1292, 323}, Sample{1296, short_line ? 324U : 323U},
            Sample{1298, 324}, Sample{1310, 327},
            Sample{1312, short_line ? 328U : 327U}, Sample{1315, short_line ? 328U : 327U},
            Sample{1316, short_line ? 329U : 328U},
        };
        for (const auto [clock, dot] : samples) {
            gameboy::SnesApuBus apu;
            sgb_test::Snes65c816TraceCpu cpu(rom, apu);
            auto& timing = const_cast<gameboy::SnesHostTiming&>(cpu.timing());
            const auto line_start = short_line ? (262ULL + 240) * 1364 : 0ULL;
            // Three slow ROM reads and one I/O read precede the latch.
            timing.advance(line_start + clock - 30);
            bool valid = cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none;
            valid &= cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none;
            const auto low = cpu.registers().a & 0xFF;
            valid &= cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none;
            const auto high = cpu.registers().a & 1;
            const auto actual = static_cast<unsigned>(low | high << 8);
            if (!valid || actual != dot) {
                std::cerr << "OPHCT on " << (short_line ? "short" : "normal")
                          << " scanline at clock " << clock << " returned " << actual
                          << ", expected " << dot << '\n';
                ++failures;
            }
        }
    }
}

void test_subtract_absolute() {
    const auto rom = program({
        0xA9, 0x01,       // LDA #1
        0x8D, 0x10, 0x00, // STA $10
        0xA9, 0x80,       // LDA #$80
        0x38,             // SEC
        0xED, 0x10, 0x00, // SBC $10 -> $7f
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 5; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "SBC abs program executes");
    check((cpu.registers().a & 0xFFU) == 0x7F &&
              (cpu.registers().p & 0xC1U) == 0x41,
          "SBC abs reads operand and sets V/C without borrow");
}

void test_indexed_indirect_subroutine() {
    const auto rom = program({
        0xA2, 0x01,
        0xFC, 0x0F, 0x81, // JSR ($810F,X)
        0, 0, 0, 0, 0, 0, 0,
        0x20, 0x81,
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              cpu.registers().pc == 0x8120 && cpu.registers().s == 0x01FD,
          "JSR (abs,X) reads program-bank pointer and pushes return address");
}

void test_bit_immediate() {
    const auto rom = program({
        0xA9, 0x80,
        0x89, 0x01, // BIT #1 -> Z
        0x89, 0x80, // BIT #$80 -> !Z
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              (cpu.registers().p & 0x82U) == 0x82 &&
              cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              (cpu.registers().p & 0x82U) == 0x80,
          "BIT #imm changes Z but preserves N");
}

void test_bit_absolute() {
    const auto rom = program({
        0x18, 0xFB,                   // Enter native mode.
        0xC2, 0x20,                   // 16-bit accumulator.
        0xA9, 0x82, 0x40,
        0x8D, 0x00, 0x02,             // WRAM $0200 = $4082.
        0x38,
        0xA9, 0x00, 0x40,
        0x2C, 0x00, 0x02,             // V=1, N=0, Z=0, C remains set.
        0xE2, 0x20,
        0xA9, 0x01,
        0x2C, 0x00, 0x02,             // V=0, N=1, Z=1, C remains set.
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned instruction = 0; instruction < 11; ++instruction) {
        const auto before = cpu.timing().clocks();
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "BIT absolute program executes");
        if (instruction == 7)
            check(cpu.registers().a == 0x4000 && (cpu.registers().p & 0xC3U) == 0x41 &&
                      cpu.timing().clocks() - before == 40,
                  "wide BIT uses bits 15 and 14 and reads both WRAM bytes");
        if (instruction == 10)
            check(cpu.registers().a == 0x4001 && (cpu.registers().p & 0xC3U) == 0x83 &&
                      cpu.timing().clocks() - before == 32,
                  "narrow BIT uses bits 7 and 6 and preserves the hidden accumulator byte");
    }
}

void test_indexed_catalog_flags() {
    const auto rom = program({
        0x18, 0xFB,
        0xC2, 0x30,                   // 16-bit A and X.
        0xA9, 0x80, 0x40,
        0x8D, 0x02, 0x03,             // WRAM $0302 = $4080.
        0xA2, 0x04, 0x00,
        0x38,
        0xA9, 0x01, 0x00,
        0x3C, 0xFE, 0x02,             // BIT $02FE,X: V and Z set.
        0x1D, 0xFE, 0x02,             // ORA $02FE,X: $4081, Z cleared.
        0xE2, 0x30,                   // 8-bit A and X.
        0xA9, 0x80,
        0x3C, 0xFE, 0x02,             // N set, V and Z cleared.
        0xA9, 0x02,
        0x1D, 0xFE, 0x02,             // $4082, N set, Z clear.
        0x1D, 0x00, 0x03,             // No page crossing.
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned instruction = 0; instruction < 15; ++instruction) {
        const auto before = cpu.timing().clocks();
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "indexed catalog instructions execute");
        const auto clocks = cpu.timing().clocks() - before;
        const auto a = cpu.registers().a;
        const auto flags = cpu.registers().p & 0xC3U;
        if (instruction == 8)
            check(a == 1 && flags == 0x43 && clocks == 46, "wide indexed BIT flags and clocks");
        if (instruction == 9)
            check(a == 0x4081 && flags == 0x41 && clocks == 46, "wide indexed ORA flags and clocks");
        if (instruction == 12)
            check(a == 0x4080 && flags == 0x81 && clocks == 38, "cross-page narrow indexed BIT");
        if (instruction == 14)
            check(a == 0x4082 && flags == 0x81 && clocks == 38, "cross-page narrow indexed ORA");
    }
    const auto before = cpu.timing().clocks();
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
          cpu.timing().clocks() - before == 32, "narrow indexed ORA within one page");
}

void test_add_absolute() {
    const auto rom = program({
        0xA9, 0x01,       // LDA #1
        0x8D, 0x10, 0x00, // STA $10
        0xA9, 0x7F,       // LDA #$7f
        0x18,             // CLC
        0x6D, 0x10, 0x00, // ADC $10 -> $80
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 5; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "ADC abs program executes");
    check((cpu.registers().a & 0xFFU) == 0x80 &&
              (cpu.registers().p & 0xC1U) == 0xC0,
          "ADC abs reads operand and sets N/V");
}

void test_decrement_absolute() {
    const auto rom = program({
        0xA9, 0x00,
        0x8D, 0x10, 0x00,
        0xCE, 0x10, 0x00,
        0xAD, 0x10, 0x00,
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 4; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "DEC abs program executes");
    check((cpu.registers().a & 0xFFU) == 0xFF &&
              (cpu.registers().p & 0x80U) != 0,
          "DEC abs wraps memory and updates N");
}

void test_load_x_direct() {
    const auto rom = program({
        0xA9, 0x80,
        0x85, 0x10,
        0xA6, 0x10,
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 3; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "LDX dp program executes");
    check(cpu.registers().x == 0x80 &&
              (cpu.registers().p & 0x82U) == 0x80,
          "LDX dp loads X and updates N/Z");
}

void test_load_y_absolute_indexed_x() {
    const auto rom = program({
        0xA2, 0x01,
        0xA9, 0x80,
        0x8D, 0x10, 0x00,
        0xBC, 0x0F, 0x00,
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 4; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "LDY abs,X program executes");
    check(cpu.registers().y == 0x80 &&
              (cpu.registers().p & 0x82U) == 0x80,
          "LDY abs,X reads indexed address and updates N/Z");
}

void test_or_indirect_indexed_y() {
    const auto rom = program({
        0xA0, 0x01,       // Y=1
        0xA9, 0x10,
        0x85, 0x20,       // pointer low=$10
        0xA9, 0x00,
        0x85, 0x21,       // pointer high=0
        0xA9, 0x80,
        0x85, 0x11,       // data at pointer+Y
        0xA9, 0x01,
        0x11, 0x20,       // ORA ($20),Y
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 9; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "ORA (dp),Y program executes");
    check((cpu.registers().a & 0xFFU) == 0x81 &&
              (cpu.registers().p & 0x82U) == 0x80,
          "ORA (dp),Y reads indirect indexed operand and updates N/Z");
}

void test_subtract_direct() {
    const auto rom = program({
        0xA9, 0x01,
        0x85, 0x10,
        0xA9, 0x80,
        0x38,
        0xE5, 0x10,
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 5; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "SBC dp program executes");
    check((cpu.registers().a & 0xFFU) == 0x7F &&
              (cpu.registers().p & 0xC1U) == 0x41,
          "SBC dp reads direct operand and sets V/C");
}

void test_and_direct() {
    const auto rom = program({
        0xA9, 0x0F,
        0x85, 0x10,
        0xA9, 0xF0,
        0x25, 0x10,
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 4; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "AND dp program executes");
    check((cpu.registers().a & 0xFFU) == 0 &&
              (cpu.registers().p & 0x02U) != 0,
          "AND dp reads direct operand and sets Z");
}

void test_xor_direct() {
    const auto rom = program({
        0xA9, 0xF0,
        0x85, 0x10,
        0xA9, 0xF0,
        0x45, 0x10,
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 4; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "EOR dp program executes");
    check((cpu.registers().a & 0xFFU) == 0 &&
              (cpu.registers().p & 0x02U) != 0,
          "EOR dp reads direct operand and sets Z");
}

void test_rotate_right_accumulator() {
    const auto rom = program({
        0xA9, 0x01,
        0x38, // SEC
        0x6A, // ROR A -> $80, C=1
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 3; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "ROR A program executes");
    check((cpu.registers().a & 0xFFU) == 0x80 &&
              (cpu.registers().p & 0x83U) == 0x81,
          "ROR A rotates carry through accumulator and updates N/Z/C");
}

void test_increment_absolute_indexed_x() {
    const auto rom = program({
        0xA2, 0x01,
        0xA9, 0x7F,
        0x8D, 0x10, 0x00,
        0xFE, 0x0F, 0x00,
        0xAD, 0x10, 0x00,
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 5; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "INC abs,X program executes");
    check((cpu.registers().a & 0xFFU) == 0x80 &&
              (cpu.registers().p & 0x82U) == 0x80,
          "INC abs,X modifies indexed memory and updates N/Z");
}

void test_increment_direct_indexed_x() {
    const auto emulation = program({
        0x38,              // SEC
        0xA2, 0x11,        // LDX #$11
        0xA9, 0xFF,        // LDA #$FF
        0x85, 0x01,        // STA $01
        0xF6, 0xF0,        // INC $F0,X wraps to $0001.
        0xA5, 0x01,        // LDA $01
    });
    gameboy::SnesApuBus bus;
    sgb_test::Snes65c816TraceCpu wrapped(emulation, bus);
    wrapped.set_host_bus_timing_enabled(true);
    for (unsigned i = 0; i < 4; ++i)
        check(wrapped.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "INC dp,X emulation setup executes");
    const auto start = wrapped.timing().clocks();
    check(wrapped.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              wrapped.timing().clocks() - start == 44 &&
              (wrapped.registers().p & 0x83U) == 0x03,
          "INC dp,X wraps on an aligned emulation page, sets Z and preserves C");
    check(wrapped.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              (wrapped.registers().a & 0xFFU) == 0,
          "INC dp,X stores the wrapped byte result");

    const auto native = program({
        0x18, 0xFB, 0xC2, 0x30,   // Native mode, 16-bit A and X.
        0xA9, 0x2F, 0x20, 0x5B,   // D=$202F, unaligned.
        0xA2, 0x01, 0x01,         // X=$0101.
        0xF6, 0x10,               // INC $10,X addresses APU ports $2140/$2141.
    });
    gameboy::SnesApuBus apu;
    apu.spc_write(0xF4, 0xFF);
    apu.spc_write(0xF5, 0x7F);
    sgb_test::Snes65c816TraceCpu wide(native, apu);
    wide.set_host_bus_timing_enabled(true);
    for (unsigned i = 0; i < 6; ++i)
        check(wide.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "INC dp,X native setup executes");
    const auto before = wide.timing().clocks();
    check(wide.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              wide.timing().clocks() - before == 58 &&
              (wide.registers().p & 0x83U) == 0x81,
          "wide INC dp,X accounts for the unaligned page and updates N/Z");
    check(wide.apu_write_count() == 2 &&
              wide.apu_write(0).port == 1 && wide.apu_write(0).value == 0x80 &&
              wide.apu_write(1).port == 0 && wide.apu_write(1).value == 0x00,
          "wide INC dp,X writes the high byte before the low byte");
}

void test_or_long_indirect_indexed_y() {
    const auto rom = program({
        0xA0, 0x01,
        0xA9, 0x10, 0x85, 0x20,
        0xA9, 0x00, 0x85, 0x21, 0x85, 0x22,
        0xA9, 0x80, 0x85, 0x11,
        0xA9, 0x01,
        0x17, 0x20,
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 10; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "ORA [dp],Y program executes");
    check((cpu.registers().a & 0xFFU) == 0x81 &&
              (cpu.registers().p & 0x82U) == 0x80,
          "ORA [dp],Y reads long indirect operand and updates N/Z");
}

void test_or_long() {
    const auto rom = program({
        0x18, 0xFB, 0xC2, 0x20, // Native, 16-bit A.
        0xA9, 0x00, 0x00,
        0x8F, 0x00, 0x00, 0x7E, // Decoy for a read wrapping within bank $7E.
        0xA9, 0x81, 0x00,
        0x8F, 0x00, 0x00, 0x7F,
        0xA9, 0x00, 0x80,
        0x8F, 0xFE, 0xFF, 0x7E,
        0xA9, 0x01, 0x10, 0x38,
        0x0F, 0xFF, 0xFF, 0x7E, // ORA $7EFFFF crosses to $7F0000.
        0xE2, 0x20, 0xA9, 0x00,
        0x0F, 0x00, 0x00, 0x7E,
        0x0F, 0xFF, 0xFF, 0x7E,
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 11; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "ORA long test setup executes");
    auto start = cpu.timing().clocks();
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              cpu.registers().a == 0x9181 && (cpu.registers().p & 0x83U) == 0x81 &&
              cpu.timing().clocks() - start == 48,
          "16-bit ORA long crosses the bank, preserves carry and uses six bus cycles");
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
          "ORA long switches to an 8-bit accumulator");
    start = cpu.timing().clocks();
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              cpu.registers().a == 0x9100 && (cpu.registers().p & 0x83U) == 0x03 &&
              cpu.timing().clocks() - start == 40,
          "8-bit ORA long preserves B and updates zero using five bus cycles");
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              cpu.registers().a == 0x9180 && (cpu.registers().p & 0x83U) == 0x81,
          "8-bit ORA long reads one byte and updates negative");
}

void test_transfer_y_to_x() {
    const auto rom = program({
        0xA0, 0x80,
        0xBB,
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              cpu.registers().x == 0x80 &&
              (cpu.registers().p & 0x82U) == 0x80,
          "TYX copies Y to X and updates N/Z");
}

void test_transfer_x_to_y() {
    const auto rom = program({
        0xA2, 0x80,
        0x9B,
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              cpu.registers().y == 0x80 &&
              (cpu.registers().p & 0x82U) == 0x80,
          "TXY copies X to Y and updates N/Z");
}

void test_store_absolute_indexed_y() {
    const auto rom = program({
        0xA0, 0x01,       // LDY #1
        0xA9, 0x42,       // LDA #$42
        0x99, 0x0F, 0x00, // STA $000F,Y
        0xAD, 0x10, 0x00, // LDA $0010
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 4; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "STA abs,Y test executes");
    check((cpu.registers().a & 0xFFU) == 0x42,
          "STA abs,Y writes the indexed address");
}

void test_or_direct() {
    const auto rom = program({
        0xA9, 0x80,       // LDA #$80
        0x8D, 0x10, 0x00, // STA $0010
        0xA9, 0x01,       // LDA #1
        0x05, 0x10,       // ORA $10
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 4; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "ORA dp test executes");
    check((cpu.registers().a & 0xFFU) == 0x81 &&
              (cpu.registers().p & 0x82U) == 0x80,
          "ORA dp reads direct page and sets N/Z");
}

void test_hv_irq_latch() {
    std::vector<std::uint8_t> code{
        0xA9, 0x3C, 0x8D, 0x07, 0x42, // HTIME=$003c
        0xA9, 0x00, 0x8D, 0x08, 0x42,
        0x8D, 0x09, 0x42, 0x8D, 0x0A, 0x42, // VTIME=0
        0xA9, 0x30, 0x8D, 0x00, 0x42, // HV IRQ enabled
    };
    for (unsigned i = 0; i < 48; ++i) code.push_back(0x18); // CLC
    code.insert(code.end(), {0xAD, 0x11, 0x42, 0xAD, 0x11, 0x42});
    const auto rom = program(code);
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 8 + 48; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "HV timer setup executes");
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              (cpu.registers().a & 0xFFU) == 0x80 &&
              cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              (cpu.registers().a & 0xFFU) == 0,
          "$4211 latches the V/H timer event and clears on read");
}

void test_pal_last_line_irq() {
    const auto rom = program({
        0xA9, 0x37, 0x8D, 0x09, 0x42, // VTIME=311
        0xA9, 0x01, 0x8D, 0x0A, 0x42,
        0xA9, 0x20, 0x8D, 0x00, 0x42, // Vertical IRQ enabled
        0xAD, 0x11, 0x42,             // Read TIMEUP twice
        0xAD, 0x11, 0x42,
    });
    for (auto region : {gameboy::SnesVideoRegion::pal, gameboy::SnesVideoRegion::ntsc}) {
        gameboy::SnesApuBus apu;
        sgb_test::Snes65c816TraceCpu cpu(rom, apu, nullptr, region);
        for (unsigned i = 0; i < 6; ++i)
            check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none, "VTIME setup");
        auto& timing = const_cast<gameboy::SnesHostTiming&>(cpu.timing());
        timing.advance(312 * 1364ULL - timing.clocks());
        const auto expected = region == gameboy::SnesVideoRegion::pal ? 0x80 : 0;
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              (cpu.registers().a & 0xFFU) == expected &&
              cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              (cpu.registers().a & 0xFFU) == 0,
              "only PAL can latch a line 311 IRQ across field wrap");
    }
}

void test_cli_clears_interrupt_disable() {
    const auto rom = program({0x78, 0x58}); // SEI; CLI
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              (cpu.registers().p & 4U) != 0 &&
              cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              (cpu.registers().p & 4U) == 0,
          "CLI clears the interrupt-disable flag");
}

void test_irq_entry_and_rti() {
    std::vector<std::uint8_t> image(0x40000);
    image[0x7FD5] = 0x20;
    image[0x7FFC] = 0x04; image[0x7FFD] = 0x81;
    image[0x7FFE] = 0x20; image[0x7FFF] = 0x81; // emulation IRQ vector
    const std::vector<std::uint8_t> main{
        0xA9, 0x50, 0x8D, 0x07, 0x42, // HTIME=80
        0xA9, 0x00, 0x8D, 0x08, 0x42,
        0x8D, 0x09, 0x42, 0x8D, 0x0A, 0x42, // VTIME=0
        0xA9, 0x30, 0x8D, 0x00, 0x42, // enable HV IRQ
        0x58, 0x80, 0xFE,             // CLI; BRA self
    };
    for (std::size_t i = 0; i < main.size(); ++i) image[0x104 + i] = main[i];
    const std::vector<std::uint8_t> handler{
        0xAD, 0x11, 0x42, // LDA $4211 clears timer IRQ
        0xA9, 0x42,       // LDA #$42
        0x40,             // RTI
    };
    for (std::size_t i = 0; i < handler.size(); ++i) image[0x120 + i] = handler[i];
    const gameboy::SgbProgramRom rom(std::move(image));
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    bool returned = false;
    for (unsigned i = 0; i < 200; ++i) {
        if (cpu.step().error != sgb_test::Snes65c816TraceCpu::Error::none) break;
        if (cpu.irq_entries() == 1 && cpu.registers().pc == 0x811A &&
            (cpu.registers().a & 0xFFU) == 0x42) {
            returned = true;
            break;
        }
    }
    check(returned && cpu.irq_entries() == 1,
          "HV IRQ vectors to handler and RTI restores the interrupted PC");
}

void test_push_x() {
    const auto rom = program({
        0xA2, 0x42, // LDX #$42
        0xDA,       // PHX
        0xA9, 0x00, // LDA #0
        0x68,       // PLA
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 4; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "PHX test executes");
    check((cpu.registers().a & 0xFFU) == 0x42 &&
              cpu.registers().s == 0x01FF,
          "PHX pushes X in index width and restores stack with PLA");
}

void test_push_y() {
    const auto rom = program({
        0xA0, 0x43, // LDY #$43
        0x5A,       // PHY
        0xA9, 0x00, // LDA #0
        0x68,       // PLA
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 4; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "PHY test executes");
    check((cpu.registers().a & 0xFFU) == 0x43 &&
              cpu.registers().s == 0x01FF,
          "PHY pushes Y in index width and restores stack with PLA");
}

void test_pull_y() {
    const auto rom = program({
        0xA0, 0x80, // LDY #$80
        0x5A,       // PHY
        0xA0, 0x00, // LDY #0
        0x7A,       // PLY
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 4; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "PLY test executes");
    check(cpu.registers().y == 0x80 && cpu.registers().s == 0x01FF &&
              (cpu.registers().p & 0x82U) == 0x80,
          "PLY restores Y and updates N/Z");
}

void test_pull_x() {
    const auto rom = program({
        0xA2, 0x80, // LDX #$80
        0xDA,       // PHX
        0xA2, 0x00, // LDX #0
        0xFA,       // PLX
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 4; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "PLX test executes");
    check(cpu.registers().x == 0x80 && cpu.registers().s == 0x01FF &&
              (cpu.registers().p & 0x82U) == 0x80,
          "PLX restores X and updates N/Z");
}

void test_subtract_immediate() {
    const auto rom = program({
        0xA9, 0x10, // LDA #$10
        0x38,       // SEC
        0xE9, 0x01, // SBC #1 -> $0f, carry
        0xE9, 0x10, // SBC #$10 -> $ff, no carry
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              (cpu.registers().a & 0xFFU) == 0x0F &&
              (cpu.registers().p & 1U) != 0 &&
              cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none &&
              (cpu.registers().a & 0xFFU) == 0xFF &&
              (cpu.registers().p & 0x81U) == 0x80,
          "SBC immediate handles carry/no-borrow in 8-bit binary mode");
}

void test_ntsc_status_boundaries() {
    sgb_test::SnesTraceTiming timing;
    check(timing.hvbjoy() == 0x40 && timing.stat78() == 0x02,
          "reset starts in H-blank, field zero, NTSC PPU2 version 2");
    timing.advance(4);
    check(timing.hvbjoy() == 0, "H-blank clears at H=1 dot");
    timing.advance(1092);
    check(timing.hvbjoy() == 0x40, "H-blank starts at H=274 dots");
    timing.advance(225ULL * 1364 - timing.clocks());
    check(timing.line() == 225 && timing.horizontal_clock() == 0 &&
              (timing.hvbjoy() & 0x80U) != 0 && timing.rdnmi() == 0x82 &&
              timing.rdnmi() == 0x02,
          "V-blank and read-to-clear NMI status begin on line 225");
    timing.write_autojoy(1);
    timing.advance(297);
    check((timing.hvbjoy() & 1U) == 0, "first auto-read has not started at H=297");
    timing.advance(1);
    check((timing.hvbjoy() & 1U) != 0, "first auto-read starts at H=298");
    timing.advance(4224);
    check((timing.hvbjoy() & 1U) == 0, "auto-read busy clears after 4224 clocks");
    timing.advance(262ULL * 1364 - timing.clocks());
    check(timing.line() == 0 && timing.field() && timing.stat78() == 0x82 &&
              (timing.hvbjoy() & 0x80U) == 0,
          "field toggles and V-blank clears on frame wrap");
    const auto second_vblank = timing.clocks() + 225ULL * 1364;
    const auto earliest = second_vblank + 130;
    const auto first_phase = (225ULL * 1364 + 298) % 256;
    const auto next_start = earliest + (first_phase + 256 - earliest % 256) % 256;
    timing.advance(next_start - timing.clocks() - 1);
    check((timing.hvbjoy() & 1U) == 0, "second auto-read has not started early");
    timing.advance(1);
    check((timing.hvbjoy() & 1U) != 0, "second auto-read keeps the 256-clock phase");
    timing.advance(4224);
    check((timing.hvbjoy() & 1U) == 0, "second auto-read ends after 4224 clocks");
    timing.advance(240ULL * 1364 + 262ULL * 1364 - timing.clocks());
    check(timing.line() == 240 && timing.field(), "odd field reaches line 240");
    timing.advance(1360);
    check(timing.line() == 241 && timing.horizontal_clock() == 0,
          "odd field line 240 has the short 1360-clock length");
}

void test_scripted_autojoy() {
    const auto rom = program({
        0xA9, 0x01, 0x8D, 0x00, 0x42,       // Enable automatic controller reads.
        0xAD, 0x18, 0x42, 0x85, 0x10,
        0xAD, 0x19, 0x42, 0x85, 0x11,
        0xAD, 0x1B, 0x42, 0x85, 0x12,
        0x80, 0xEF                          // Repeat the three byte reads.
    });
    gameboy::SnesApuBus bus;
    sgb_test::Snes65c816TraceCpu cpu(rom, bus);
    cpu.set_autojoy_source([](void*, std::uint64_t frame, unsigned player) noexcept -> std::uint16_t {
        return player == 0 ? (frame == 0 ? 0x0220 : 0x0810) : 0x8000;
    }, nullptr);
    const auto sample = [&](const char* description) {
        for (unsigned step = 0; step < 24; ++step)
            check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none, description);
    };
    sample("scripted pad initial read");
    check(cpu.debug_wram_byte(0x10) == 0 && cpu.debug_wram_byte(0x11) == 0,
          "scripted pad stays released before the first latch");
    // Busy reads remain outside the bounded host's supported observation
    // window. Read with the test CPU clock moved past each complete poll.
    const auto advance = [&](unsigned line) {
        auto& timing = const_cast<gameboy::SnesHostTiming&>(cpu.timing());
        timing.advance(line * 1364ULL - timing.clocks());
    };
    advance(229);
    sample("scripted pad complete read");
    check(cpu.debug_wram_byte(0x10) == 0x20 && cpu.debug_wram_byte(0x11) == 2 &&
          cpu.debug_wram_byte(0x12) == 0x80, "scripted pad preserves both bytes and port order");
    advance(263);
    sample("scripted pad retained read");
    check(cpu.debug_wram_byte(0x10) == 0x20 && cpu.debug_wram_byte(0x11) == 2,
          "previous controller word remains visible before the next read completes");
    advance(492);
    sample("next scripted pad complete read");
    check(cpu.debug_wram_byte(0x10) == 0x10 && cpu.debug_wram_byte(0x11) == 8,
          "the next completed auto-read exposes a different frame's controller state");
}

void test_scripted_manual_joy() {
    std::vector<std::uint8_t> code{0xA9, 1, 0x8D, 0x16, 0x40};
    code.insert(code.end(), {0xAD, 0x16, 0x40, 0x29, 1, 0x85, 0x10,
                             0xAD, 0x16, 0x40, 0x29, 1, 0x85, 0x11,
                             0x9C, 0x16, 0x40});
    for (unsigned port = 0; port < 2; ++port) {
        for (unsigned n = 0; n < 18; ++n) {
            code.insert(code.end(), {0xAD, static_cast<std::uint8_t>(0x16 + port), 0x40,
                0x29, 1, 0x85, static_cast<std::uint8_t>(0x20 + port * 18 + n)});
        }
    }
    const auto image = program(code);
    gameboy::SnesApuBus bus;
    sgb_test::Snes65c816TraceCpu cpu(image, bus);
    struct Latch {
        unsigned calls{};
        std::uint64_t clock{};
    } latch;
    cpu.set_manual_joy_source([](void* context, std::uint64_t timestamp, unsigned port) noexcept {
        auto& latch = *static_cast<Latch*>(context);
        ++latch.calls;
        latch.clock = timestamp;
        return static_cast<std::uint16_t>(port ? 0x42A0 : 0xA520);
    }, &latch);
    for (unsigned step = 0; step < 117; ++step)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none, "manual pad bus program executes");
    check(cpu.debug_wram_byte(0x10) == 1 && cpu.debug_wram_byte(0x11) == 1,
          "strobe held high reads the first bit repeatedly");
    check(latch.calls == 4 && latch.clock > 0 && latch.clock < cpu.timing().clocks(),
          "two latch callbacks share a bus timestamp and the shift reads use latched data");
    for (unsigned port = 0; port < 2; ++port) {
        const auto word = port ? 0x42A0 : 0xA520;
        for (unsigned n = 0; n < 18; ++n) {
            const auto expected = n < 16 ? (word >> (15 - n)) & 1 : 1;
            check(cpu.debug_wram_byte(0x20 + port * 18 + n) == expected,
                  "manual pad ports shift MSB first and return ones after all 16 bits");
        }
    }
}

void test_status_latch_overscan_and_refresh() {
    sgb_test::SnesTraceTiming timing;
    timing.write_overscan(4);
    timing.advance(225ULL * 1364);
    check((timing.hvbjoy() & 0x80U) == 0, "overscan defers V-blank past line 225");
    timing.advance(15ULL * 1364);
    check((timing.hvbjoy() & 0x80U) != 0, "overscan V-blank begins at line 240");
    timing.write_latch(0);
    check((timing.stat78() & 0x40U) != 0, "counter latch sets STAT78 latch flag");
    timing.write_latch(0x80);
    check((timing.stat78() & 0x40U) != 0 &&
              (timing.stat78() & 0x40U) == 0,
          "STAT78 read clears the latch flag when latch is enabled");

    sgb_test::SnesTraceTiming refresh;
    refresh.advance(532);
    refresh.cpu_cycle(12);
    check(refresh.clocks() == 584 && refresh.horizontal_clock() == 584,
          "CPU access crossing H=538 incurs a 40-clock WRAM refresh pause");
}

void test_16_bit_direct_page_store() {
    const auto rom = program({
        0x18, 0xFB,       // CLC; XCE: enter native mode
        0xC2, 0x20,       // REP #$20: 16-bit accumulator
        0xA9, 0x34, 0x12, // LDA #$1234
        0x85, 0x10,       // STA $10, both bytes
        0xA9, 0x00, 0x00, // LDA #$0000
        0xAD, 0x10, 0x00, // LDA $0010
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 7; ++i) {
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "16-bit direct-page program executes");
    }
    check(cpu.registers().a == 0x1234,
          "16-bit direct-page store preserves both accumulator bytes");
}

void test_post_upload_arithmetic_and_indexed_clear() {
    const auto rom = program({
        0xA2, 0x01,       // LDX #1
        0x8A,             // TXA
        0x85, 0x10,       // STA $10
        0xC6, 0x10,       // DEC $10
        0x9E, 0x0F, 0x00, // STZ $000F,X -> $0010
        0xA5, 0x10,       // LDA $10
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 6; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "post-upload TXA, DEC dp, and STZ abs,X execute");
    check(cpu.registers().a == 0 &&
              (cpu.registers().p & 0x02U) != 0,
          "indexed clear and decrement preserve zero result");
}

void test_increment_accumulator_width() {
    const auto rom = program({
        0xA9, 0xFF, // LDA #$ff in emulation mode
        0x1A,       // INC A -> $00, Z=1
        0x18, 0xFB, // CLC; XCE
        0xC2, 0x20, // REP #$20
        0xA9, 0xFF, 0x00, // LDA #$00ff
        0x1A,       // INC A -> $0100, Z=0
    });
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    for (unsigned i = 0; i < 2; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "8-bit INC A executes");
    check((cpu.registers().a & 0xFFU) == 0 &&
              (cpu.registers().p & 0x02U) != 0,
          "8-bit INC A wraps and sets Z");
    for (unsigned i = 0; i < 5; ++i)
        check(cpu.step().error == sgb_test::Snes65c816TraceCpu::Error::none,
              "16-bit INC A setup and execute");
    check(cpu.registers().a == 0x0100 &&
              (cpu.registers().p & 0x02U) == 0,
          "16-bit INC A carries to high byte and clears Z");
}

void test_local_program(const std::filesystem::path& path, const bool sgb2) {
    const auto rom = gameboy::SgbProgramRom::from_file(path);
    gameboy::SnesApuBus apu;
    sgb_test::Snes65c816TraceCpu cpu(rom, apu);
    sgb_test::Snes65c816TraceCpu::StepResult result{};
    for (unsigned i = 0; i < 1000000 && cpu.apu_write_count() < 4; ++i) {
        result = cpu.step();
        if (result.error != sgb_test::Snes65c816TraceCpu::Error::none) break;
    }
    using Error = sgb_test::Snes65c816TraceCpu::Error;
    const auto first_step = sgb2 ? 28289U : 16628U;
    check(result.error == Error::none && cpu.steps() == first_step + 3 &&
              cpu.apu_write_count() == 4,
          "local program reaches its first four APU port clears");
    for (std::size_t port = 0; port < 4 && port < cpu.apu_write_count(); ++port) {
        const auto write = cpu.apu_write(port);
        check(write.step == first_step + port && write.port == port &&
                  write.value == 0 && apu.spc_read(0xF4 + port) == 0,
              "local port-clear sequence is mapped exactly");
    }
}

} // namespace

int main(int argc, char** argv) {
    test_host_rmw_bus_timing();
    test_apu_clock_profile();
    test_cycle_apu_rendezvous();
    test_fractional_apu_rendezvous();
    if (argc == 3) {
        const auto mode = std::string_view(argv[1]);
        if (mode == "--local-sgb1" || mode == "--local-sgb2") {
            test_local_program(argv[2], mode == "--local-sgb2");
            return failures == 0 ? 0 : 1;
        }
    }
    if (argc != 1) return 2;
    test_native_width_and_apu_mapping();
    test_fail_closed();
    test_icd_wram_port_dma();
    test_ppu_dma_stall();
    test_host_math_results();
    test_lsr_direct_page();
    test_asl_direct_page();
    test_icd_source_contract();
    test_branch_carry_set();
    test_compare_y_immediate();
    test_compare_index_absolute(false);
    test_compare_index_absolute(true);
    test_compare_absolute_indexed_x();
    test_compare_absolute_indexed_y();
    test_compare_long_indexed_x();
    test_and_absolute_indexed(true);
    test_and_absolute_indexed(false);
    test_test_and_set_direct();
    test_indexed_indirect_jump();
    test_ppu_counter_latch();
    test_ppu_horizontal_long_dots();
    test_subtract_absolute();
    test_indexed_indirect_subroutine();
    test_bit_immediate();
    test_bit_absolute();
    test_indexed_catalog_flags();
    test_add_absolute();
    test_add_absolute_indexed_x();
    test_store_indirect_indexed_y();
    test_decrement_absolute();
    test_load_x_direct();
    test_load_y_absolute_indexed_x();
    test_or_indirect_indexed_y();
    test_subtract_direct();
    test_and_direct();
    test_xor_direct();
    test_rotate_right_accumulator();
    test_increment_absolute_indexed_x();
    test_increment_direct_indexed_x();
    test_or_long_indirect_indexed_y();
    test_or_long();
    test_transfer_y_to_x();
    test_transfer_x_to_y();
    test_store_absolute_indexed_y();
    test_or_direct();
    test_hv_irq_latch();
    test_pal_last_line_irq();
    test_cli_clears_interrupt_disable();
    test_irq_entry_and_rti();
    test_push_x();
    test_push_y();
    test_pull_y();
    test_pull_x();
    test_subtract_immediate();
    test_ntsc_status_boundaries();
    test_scripted_autojoy();
    test_scripted_manual_joy();
    test_status_latch_overscan_and_refresh();
    test_16_bit_direct_page_store();
    test_post_upload_arithmetic_and_indexed_clear();
    test_increment_accumulator_width();
    return failures == 0 ? 0 : 1;
}
