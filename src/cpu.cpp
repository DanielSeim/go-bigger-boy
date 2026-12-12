#include "gameboy/cpu.hpp"

#include "gameboy/memory_bus.hpp"

#include <iomanip>
#include <sstream>

namespace gameboy {

UnsupportedOpcode::UnsupportedOpcode(const std::uint8_t opcode,
                                     const std::uint16_t address)
    : std::runtime_error([=] {
          std::ostringstream message;
          message << "Unsupported opcode 0x" << std::hex << std::setw(2)
                  << std::setfill('0') << static_cast<unsigned>(opcode)
                  << " at 0x" << std::setw(4) << address;
          return message.str();
      }()) {}

Cpu::Cpu() { reset(); }

void Cpu::reset(const bool cgb_mode) noexcept {
    reset(cgb_mode ? HardwareModel::cgb : HardwareModel::dmg);
}

void Cpu::reset(const HardwareModel model) noexcept {
    switch (model) {
    case HardwareModel::dmg0:
        registers_ = {0x01, 0x00, 0xFF, 0x13, 0x00, 0xC1,
                      0x84, 0x03, 0xFFFE, 0x0100};
        break;
    case HardwareModel::mgb:
        registers_ = {0xFF, 0xB0, 0x00, 0x13, 0x00, 0xD8,
                      0x01, 0x4D, 0xFFFE, 0x0100};
        break;
    case HardwareModel::sgb:
        registers_ = {0x01, 0x00, 0x00, 0x14, 0x00, 0x00,
                      0xC0, 0x60, 0xFFFE, 0x0100};
        break;
    case HardwareModel::sgb2:
        registers_ = {0xFF, 0x00, 0x00, 0x14, 0x00, 0x00,
                      0xC0, 0x60, 0xFFFE, 0x0100};
        break;
    case HardwareModel::cgb0:
    case HardwareModel::cgb_c:
    case HardwareModel::cgb:
    case HardwareModel::cgb_e:
        registers_ = {0x11, 0x80, 0x00, 0x00, 0x00, 0x08,
                      0x00, 0x7C, 0xFFFE, 0x0100};
        break;
    case HardwareModel::agb0:
    case HardwareModel::agb:
        registers_ = {0x11, 0, 1, 0, 0, 8, 0, 0x7c, 0xfffe, 0x100};
        break;
    case HardwareModel::automatic:
    case HardwareModel::dmg:
        registers_ = {0x01, 0xB0, 0x00, 0x13, 0x00, 0xD8,
                      0x01, 0x4D, 0xFFFE, 0x0100};
        break;
    }
    ime_ = false;
    halted_ = false;
    halt_entry_pending_ = false;
    stopped_ = false;
    speed_switch_cycles_ = 0;
    speed_switch_resume_ = false;
    halt_bug_ = false;
    ime_enable_delay_ = 0;
    step_cycles_ = 0;
    dma_wait_cycles_ = 0;
    stat_acknowledgment_ = false;
    total_cycles_ = 0;
}

void Cpu::reset_boot() noexcept {
    registers_ = {};
    ime_ = false;
    halted_ = false;
    halt_entry_pending_ = false;
    stopped_ = false;
    speed_switch_cycles_ = 0;
    speed_switch_resume_ = false;
    halt_bug_ = false;
    ime_enable_delay_ = 0;
    step_cycles_ = 0;
    dma_wait_cycles_ = 0;
    stat_acknowledgment_ = false;
    total_cycles_ = 0;
}

void Cpu::load_registers(CpuRegisters registers) noexcept {
    registers.f &= 0xF0;
    registers_ = registers;
}

unsigned Cpu::step(MemoryBus& bus) {
    step_cycles_ = 0;
    dma_wait_cycles_ = 0;
    if (bus.gdma_phase_ != 0) {
        // No fetch, instruction observer, interrupt entry or IME delay during
        // a transfer. Keep host/save-state boundaries at one machine cycle.
        bus.tick(4);
        step_cycles_ = 4;
        total_cycles_ += 4;
        return 4;
    }
    // A speed transition advances peripherals while fetching no instructions.
    // Keep each step bounded so VBlanks, host capture and save/load remain
    // observable throughout the measured CGB-E settling interval.
    if (speed_switch_cycles_ != 0) {
        // The normal-to-double boundary has three final-speed machine cycles
        // with DIV held, isolated by active and armed pulse controls. The long
        // interval itself advances the timer at the new CPU speed.
        if (bus.double_speed() && speed_switch_cycles_ <= 12) idle_without_timer(bus, 4);
        else idle(bus, 4);
        speed_switch_cycles_ -= 4;
        total_cycles_ += 4 + dma_wait_cycles_;
        return 4 + dma_wait_cycles_;
    }
    const unsigned resume_cycles = speed_switch_resume_ ? 4 : 0;
    speed_switch_resume_ = false;
    if (resume_cycles) idle_without_timer(bus, resume_cycles);
    const bool halt_entry = halted_ && halt_entry_pending_ && bus.cgb_mode_;
    const auto pending = pending_interrupts(bus);
    const auto was_halted = halted_;
    if (!halt_entry && (halted_ || stopped_)) {
        if (pending == 0) {
            if (halted_) idle(bus, 4);
            total_cycles_ += 4 + dma_wait_cycles_;
            return 4 + dma_wait_cycles_;
        }
        if (halted_ && (pending & 0x02) != 0 &&
            (bus.last_ppu_requests_ & 0x20) != 0) {
            // A subset of DMG startup HBlank phases wakes HALT on the next
            // four-cycle sample rather than dispatching on the first sample.
            // The PPU marks this transient boundary; keep HALT active while
            // consuming that sample so normal STAT reads and non-HALT code
            // retain the ordinary request timing.
            bus.last_ppu_requests_ &= static_cast<std::uint8_t>(~0x20U);
            idle(bus, 4);
            total_cycles_ += 4 + dma_wait_cycles_;
            return 4 + dma_wait_cycles_;
        }
        if (halted_) bus.wake_hblank_dma();
        halted_ = false;
        stopped_ = false;
    }

    if (!halt_entry && ime_ && pending != 0) {
        const auto cycles = service_interrupt(bus, was_halted) + resume_cycles;
        if (step_cycles_ < cycles) idle(bus, cycles - step_cycles_);
        total_cycles_ += cycles + dma_wait_cycles_;
        return cycles + dma_wait_cycles_;
    }

    const auto cycles = execute_instruction(bus) + resume_cycles;
    if (step_cycles_ > cycles) {
        throw std::logic_error("CPU bus accesses exceeded instruction timing");
    }
    if (step_cycles_ < cycles) idle(bus, cycles - step_cycles_);
    if (ime_enable_delay_ != 0 && --ime_enable_delay_ == 0) {
        ime_ = true;
    }
    total_cycles_ += cycles + dma_wait_cycles_;
    return cycles + dma_wait_cycles_;
}

unsigned Cpu::execute_instruction(MemoryBus& bus) {
    const auto opcode_address = registers_.pc;
    const bool halt_entry = halted_ && halt_entry_pending_ && bus.cgb_mode_;
    halt_entry_pending_ = false;
    // A native CGB HALT has not retired at its opcode read. Resolve it at the
    // next fetch boundary, keeping HDMA gated while that cycle runs. If no
    // request arrives, the speculative read is discarded and PC stays put.
    // The physical V2 P1/P2/P3 operand and pushed-PC observations distinguish
    // this boundary from an ordinary wake after HALT has already retired.
    const auto opcode = halt_entry ? read8(bus, registers_.pc) : fetch8(bus);
    if (halt_entry) {
        if (pending_interrupts(bus) == 0) return 4;
        bus.wake_hblank_dma();
        halted_ = false;
        if (ime_) {
            // The look-ahead fetch was not an executed instruction. Preserve
            // its clocks, but push the HALT address, not its successor.
            --registers_.pc;
            return 4 + service_interrupt(bus, true);
        }
        // IME=0: the fetched opcode executes without advancing PC. Its
        // immediate fetch therefore repeats that byte (the HALT bug).
    }
    // A HALT-deferred HBlank request may seize the bus after the resumed
    // fetch, before that opcode executes. Interrupt entry handles its own
    // wake boundary before pushing the return address.
    bus.resume_hblank_dma();
    wait_for_gdma(bus);
    // This core samples memory at the end of the fetch cycle. Native CGB
    // requests arriving during that cycle discard the prefetched opcode;
    // its cycle forms the first four clocks of interrupt entry, not an
    // executed instruction. Keep the monochrome/compatibility path intact.
    if (ime_ && bus.cgb_mode_ && pending_interrupts(bus) != 0) {
        registers_.pc = opcode_address;
        return service_interrupt(bus, false, true);
    }
    if (instruction_observer_) instruction_observer_(instruction_observer_context_, opcode_address, opcode);

    if (opcode >= 0x40 && opcode <= 0x7F && opcode != 0x76) {
        const auto destination = static_cast<unsigned>((opcode >> 3) & 0x07);
        const auto source = static_cast<unsigned>(opcode & 0x07);
        write_register(destination, read_register(source, bus), bus);
        return destination == 6 || source == 6 ? 8 : 4;
    }

    if (opcode >= 0x80 && opcode <= 0xBF) {
        const auto operation = static_cast<unsigned>((opcode >> 3) & 0x07);
        const auto source = static_cast<unsigned>(opcode & 0x07);
        const auto value = read_register(source, bus);
        switch (operation) {
        case 0: add(value, false); break;
        case 1: add(value, true); break;
        case 2: subtract(value, false); break;
        case 3: subtract(value, true); break;
        case 4:
            registers_.a &= value;
            registers_.f = static_cast<std::uint8_t>(
                (registers_.a == 0 ? zero_flag : 0) | half_carry_flag);
            break;
        case 5:
            registers_.a ^= value;
            registers_.f = registers_.a == 0 ? zero_flag : 0;
            break;
        case 6:
            registers_.a |= value;
            registers_.f = registers_.a == 0 ? zero_flag : 0;
            break;
        case 7: compare(value); break;
        }
        return source == 6 ? 8 : 4;
    }

    if ((opcode & 0xC7) == 0x04) {
        const auto target = static_cast<unsigned>((opcode >> 3) & 0x07);
        write_register(target, increment(read_register(target, bus)), bus);
        return target == 6 ? 12 : 4;
    }
    if ((opcode & 0xC7) == 0x05) {
        const auto target = static_cast<unsigned>((opcode >> 3) & 0x07);
        write_register(target, decrement(read_register(target, bus)), bus);
        return target == 6 ? 12 : 4;
    }
    if ((opcode & 0xC7) == 0x06) {
        const auto target = static_cast<unsigned>((opcode >> 3) & 0x07);
        write_register(target, fetch8(bus), bus);
        return target == 6 ? 12 : 8;
    }

    if ((opcode & 0xCF) == 0x01) {
        set_register_pair((opcode >> 4) & 0x03, fetch16(bus));
        return 12;
    }
    if ((opcode & 0xCF) == 0x03) {
        const auto pair = static_cast<unsigned>((opcode >> 4) & 0x03);
        set_register_pair(pair,
                          static_cast<std::uint16_t>(register_pair(pair) + 1));
        return 8;
    }
    if ((opcode & 0xCF) == 0x0B) {
        const auto pair = static_cast<unsigned>((opcode >> 4) & 0x03);
        set_register_pair(pair,
                          static_cast<std::uint16_t>(register_pair(pair) - 1));
        return 8;
    }
    if ((opcode & 0xCF) == 0x09) {
        const auto value = register_pair((opcode >> 4) & 0x03);
        const auto old_hl = hl();
        const auto result = static_cast<std::uint32_t>(old_hl) + value;
        const auto preserved_zero = static_cast<std::uint8_t>(registers_.f & zero_flag);
        registers_.f = static_cast<std::uint8_t>(
            preserved_zero |
            (((old_hl & 0x0FFF) + (value & 0x0FFF) > 0x0FFF)
                 ? half_carry_flag
                 : 0) |
            (result > 0xFFFF ? carry_flag : 0));
        set_hl(static_cast<std::uint16_t>(result));
        return 8;
    }
    if ((opcode & 0xCF) == 0xC1) { // POP qq
        const auto pair = static_cast<unsigned>((opcode >> 4) & 0x03);
        set_stack_register_pair(pair, pop(bus));
        return 12;
    }
    if ((opcode & 0xCF) == 0xC5) { // PUSH qq
        const auto pair = static_cast<unsigned>((opcode >> 4) & 0x03);
        push(bus, stack_register_pair(pair));
        return 16;
    }
    if ((opcode & 0xE7) == 0x20) { // JR cc,e8
        const auto offset_byte = fetch8(bus);
        if (!condition((opcode >> 3) & 0x03)) {
            return 8;
        }
        const auto offset = offset_byte < 0x80
                                ? static_cast<int>(offset_byte)
                                : static_cast<int>(offset_byte) - 0x100;
        registers_.pc = static_cast<std::uint16_t>(registers_.pc + offset);
        return 12;
    }
    if ((opcode & 0xE7) == 0xC2) { // JP cc,a16
        const auto address = fetch16(bus);
        if (!condition((opcode >> 3) & 0x03)) {
            return 12;
        }
        registers_.pc = address;
        return 16;
    }
    if ((opcode & 0xE7) == 0xC4) { // CALL cc,a16
        const auto address = fetch16(bus);
        if (!condition((opcode >> 3) & 0x03)) {
            return 12;
        }
        push(bus, registers_.pc);
        registers_.pc = address;
        return 24;
    }
    if ((opcode & 0xE7) == 0xC0) { // RET cc
        if (!condition((opcode >> 3) & 0x03)) {
            return 8;
        }
        idle(bus, 4);
        registers_.pc = pop(bus);
        return 20;
    }
    if ((opcode & 0xC7) == 0xC7) { // RST vec
        push(bus, registers_.pc);
        registers_.pc = static_cast<std::uint16_t>(opcode & 0x38);
        return 16;
    }

    switch (opcode) {
    case 0x00: return 4; // NOP
    case 0x02:
        write8(bus, bc(), registers_.a);
        return 8;
    case 0x07: { // RLCA
        const auto carry = (registers_.a & 0x80) != 0;
        registers_.a = static_cast<std::uint8_t>(
            (registers_.a << 1) | (carry ? 1 : 0));
        registers_.f = carry ? carry_flag : 0;
        return 4;
    }
    case 0x08: {
        const auto address = fetch16(bus);
        write8(bus, address, static_cast<std::uint8_t>(registers_.sp));
        write8(bus, static_cast<std::uint16_t>(address + 1),
               static_cast<std::uint8_t>(registers_.sp >> 8));
        return 20;
    }
    case 0x0A:
        registers_.a = read8(bus, bc());
        return 8;
    case 0x0F: { // RRCA
        const auto carry = (registers_.a & 0x01) != 0;
        registers_.a = static_cast<std::uint8_t>(
            (registers_.a >> 1) | (carry ? 0x80 : 0));
        registers_.f = carry ? carry_flag : 0;
        return 4;
    }
    case 0x10: // STOP 0
        static_cast<void>(bus.read8(registers_.pc));
        ++registers_.pc;
        bus.write8(0xFF04, 0);
        stopped_ = !bus.try_speed_switch();
        if (!stopped_ && bus.staged_speed_switch()) {
            // Public CGB-E reference windows and slow-TIMA witnesses agree on
            // 131072 new-speed CPU clocks. Short transition-edge alignment is
            // separately tracked by the STOP/PCM probes.
            speed_switch_cycles_ = 131072 + (bus.double_speed() ? 12 : 0);
            speed_switch_resume_ = true;
        }
        return 4;
    case 0x12:
        write8(bus, de(), registers_.a);
        return 8;
    case 0x17: { // RLA
        const auto old_carry = flag(carry_flag);
        const auto new_carry = (registers_.a & 0x80) != 0;
        registers_.a = static_cast<std::uint8_t>(
            (registers_.a << 1) | (old_carry ? 1 : 0));
        registers_.f = new_carry ? carry_flag : 0;
        return 4;
    }
    case 0x18: { // JR e8
        const auto offset_byte = fetch8(bus);
        const auto offset = offset_byte < 0x80
                                ? static_cast<int>(offset_byte)
                                : static_cast<int>(offset_byte) - 0x100;
        registers_.pc = static_cast<std::uint16_t>(registers_.pc + offset);
        return 12;
    }
    case 0x1A:
        registers_.a = read8(bus, de());
        return 8;
    case 0x1F: { // RRA
        const auto old_carry = flag(carry_flag);
        const auto new_carry = (registers_.a & 0x01) != 0;
        registers_.a = static_cast<std::uint8_t>(
            (registers_.a >> 1) | (old_carry ? 0x80 : 0));
        registers_.f = new_carry ? carry_flag : 0;
        return 4;
    }
    case 0x22:
        write8(bus, hl(), registers_.a);
        set_hl(static_cast<std::uint16_t>(hl() + 1));
        return 8;
    case 0x27:
        decimal_adjust();
        return 4;
    case 0x2A:
        registers_.a = read8(bus, hl());
        set_hl(static_cast<std::uint16_t>(hl() + 1));
        return 8;
    case 0x2F:
        registers_.a = static_cast<std::uint8_t>(~registers_.a);
        registers_.f = static_cast<std::uint8_t>(
            registers_.f | subtract_flag | half_carry_flag);
        return 4;
    case 0x32:
        write8(bus, hl(), registers_.a);
        set_hl(static_cast<std::uint16_t>(hl() - 1));
        return 8;
    case 0x37:
        registers_.f = static_cast<std::uint8_t>(
            (registers_.f & zero_flag) | carry_flag);
        return 4;
    case 0x3A:
        registers_.a = read8(bus, hl());
        set_hl(static_cast<std::uint16_t>(hl() - 1));
        return 8;
    case 0x3F:
        registers_.f = static_cast<std::uint8_t>(
            (registers_.f & zero_flag) |
            (flag(carry_flag) ? 0 : carry_flag));
        return 4;
    case 0x76: // HALT
        if (pending_interrupts(bus) != 0 &&
            (ime_ || ime_enable_delay_ != 0)) {
            // When IME is enabled (including the delayed EI window), a
            // buffered interrupt is sampled during HALT's final machine
            // cycle. HALT does not remain active, but the return address is
            // the HALT opcode itself; after RETI the instruction is sampled
            // again, allowing another buffered source to be serviced without
            // advancing past HALT.
            --registers_.pc;
            halted_ = false;
            return 4;
        }
        // EI enables IME after the following instruction. HALT must observe
        // that delayed state: an already-buffered interrupt wakes the halted
        // CPU on the next step, but it does not turn this HALT into the HALT
        // bug. The bug only applies when IME is genuinely disabled.
        if (!ime_ && ime_enable_delay_ == 0 &&
            pending_interrupts(bus) != 0) {
            halt_bug_ = true;
        } else {
            halted_ = true;
            halt_entry_pending_ = bus.cgb_mode_;
            bus.halt_hblank_dma();
        }
        return 4;
    case 0xC3:
        registers_.pc = fetch16(bus);
        return 16;
    case 0xC9:
        registers_.pc = pop(bus);
        return 16;
    case 0xCB:
        return execute_cb(bus);
    case 0xCD: {
        const auto address = fetch16(bus);
        push(bus, registers_.pc);
        registers_.pc = address;
        return 24;
    }
    case 0xC6:
        add(fetch8(bus), false);
        return 8;
    case 0xCE:
        add(fetch8(bus), true);
        return 8;
    case 0xD6:
        subtract(fetch8(bus), false);
        return 8;
    case 0xD9:
        registers_.pc = pop(bus);
        ime_ = true;
        ime_enable_delay_ = 0;
        return 16;
    case 0xDE:
        subtract(fetch8(bus), true);
        return 8;
    case 0xE0:
        write8(bus, static_cast<std::uint16_t>(0xFF00 | fetch8(bus)), registers_.a);
        return 12;
    case 0xE2:
        write8(bus, static_cast<std::uint16_t>(0xFF00 | registers_.c), registers_.a);
        return 8;
    case 0xE6:
        registers_.a &= fetch8(bus);
        registers_.f = static_cast<std::uint8_t>(
            (registers_.a == 0 ? zero_flag : 0) | half_carry_flag);
        return 8;
    case 0xE8: {
        const auto offset_byte = fetch8(bus);
        const auto offset = offset_byte < 0x80
                                ? static_cast<int>(offset_byte)
                                : static_cast<int>(offset_byte) - 0x100;
        const auto old_sp = registers_.sp;
        registers_.f = static_cast<std::uint8_t>(
            (((old_sp & 0x0F) + (offset_byte & 0x0F) > 0x0F)
                 ? half_carry_flag
                 : 0) |
            (((old_sp & 0xFF) + offset_byte > 0xFF) ? carry_flag : 0));
        registers_.sp = static_cast<std::uint16_t>(old_sp + offset);
        return 16;
    }
    case 0xE9:
        registers_.pc = hl();
        return 4;
    case 0xEA: {
        const auto address = fetch16(bus);
        write8(bus, address, registers_.a);
        return 16;
    }
    case 0xEE:
        registers_.a ^= fetch8(bus);
        registers_.f = registers_.a == 0 ? zero_flag : 0;
        return 8;
    case 0xF0:
        registers_.a = read8(bus,
            static_cast<std::uint16_t>(0xFF00 | fetch8(bus)));
        return 12;
    case 0xF2:
        registers_.a = read8(bus,
            static_cast<std::uint16_t>(0xFF00 | registers_.c));
        return 8;
    case 0xF3:
        ime_ = false;
        ime_enable_delay_ = 0;
        return 4;
    case 0xF6:
        registers_.a |= fetch8(bus);
        registers_.f = registers_.a == 0 ? zero_flag : 0;
        return 8;
    case 0xF8: {
        const auto offset_byte = fetch8(bus);
        const auto offset = offset_byte < 0x80
                                ? static_cast<int>(offset_byte)
                                : static_cast<int>(offset_byte) - 0x100;
        const auto old_sp = registers_.sp;
        registers_.f = static_cast<std::uint8_t>(
            (((old_sp & 0x0F) + (offset_byte & 0x0F) > 0x0F)
                 ? half_carry_flag
                 : 0) |
            (((old_sp & 0xFF) + offset_byte > 0xFF) ? carry_flag : 0));
        set_hl(static_cast<std::uint16_t>(old_sp + offset));
        return 12;
    }
    case 0xF9:
        registers_.sp = hl();
        return 8;
    case 0xFA:
        registers_.a = read8(bus, fetch16(bus));
        return 16;
    case 0xFB:
        if (!ime_ && ime_enable_delay_ == 0) ime_enable_delay_ = 2;
        return 4;
    case 0xFE:
        compare(fetch8(bus));
        return 8;
    default:
        throw UnsupportedOpcode(opcode, opcode_address);
    }
}

const CpuRegisters& Cpu::registers() const noexcept { return registers_; }

bool Cpu::halted() const noexcept { return halted_; }

bool Cpu::stopped() const noexcept { return stopped_; }

bool Cpu::interrupts_enabled() const noexcept { return ime_; }

std::uint64_t Cpu::total_cycles() const noexcept { return total_cycles_; }

unsigned Cpu::execute_cb(MemoryBus& bus) {
    const auto opcode = fetch8(bus);
    const auto group = static_cast<unsigned>(opcode >> 6);
    const auto operation = static_cast<unsigned>((opcode >> 3) & 0x07);
    const auto target = static_cast<unsigned>(opcode & 0x07);
    const auto value = read_register(target, bus);

    if (group == 0) {
        std::uint8_t result = 0;
        bool carry = false;
        switch (operation) {
        case 0: // RLC
            carry = (value & 0x80) != 0;
            result = static_cast<std::uint8_t>(
                (value << 1) | (carry ? 1 : 0));
            break;
        case 1: // RRC
            carry = (value & 0x01) != 0;
            result = static_cast<std::uint8_t>(
                (value >> 1) | (carry ? 0x80 : 0));
            break;
        case 2: { // RL
            const auto old_carry = flag(carry_flag);
            carry = (value & 0x80) != 0;
            result = static_cast<std::uint8_t>(
                (value << 1) | (old_carry ? 1 : 0));
            break;
        }
        case 3: { // RR
            const auto old_carry = flag(carry_flag);
            carry = (value & 0x01) != 0;
            result = static_cast<std::uint8_t>(
                (value >> 1) | (old_carry ? 0x80 : 0));
            break;
        }
        case 4: // SLA
            carry = (value & 0x80) != 0;
            result = static_cast<std::uint8_t>(value << 1);
            break;
        case 5: // SRA
            carry = (value & 0x01) != 0;
            result = static_cast<std::uint8_t>(
                (value >> 1) | (value & 0x80));
            break;
        case 6: // SWAP
            result = static_cast<std::uint8_t>((value << 4) | (value >> 4));
            break;
        case 7: // SRL
            carry = (value & 0x01) != 0;
            result = static_cast<std::uint8_t>(value >> 1);
            break;
        }
        write_register(target, result, bus);
        registers_.f = static_cast<std::uint8_t>(
            (result == 0 ? zero_flag : 0) | (carry ? carry_flag : 0));
        return target == 6 ? 16 : 8;
    }

    const auto mask = static_cast<std::uint8_t>(1U << operation);
    if (group == 1) { // BIT b,r
        registers_.f = static_cast<std::uint8_t>(
            (registers_.f & carry_flag) | half_carry_flag |
            ((value & mask) == 0 ? zero_flag : 0));
        return target == 6 ? 12 : 8;
    }

    const auto result = group == 2
                            ? static_cast<std::uint8_t>(value & ~mask)
                            : static_cast<std::uint8_t>(value | mask);
    write_register(target, result, bus);
    return target == 6 ? 16 : 8;
}

std::uint8_t Cpu::pending_interrupts(const MemoryBus& bus) const noexcept {
    return static_cast<std::uint8_t>(bus.read8(0xFFFF) & bus.read8(0xFF0F) & 0x1F);
}

unsigned Cpu::service_interrupt(MemoryBus& bus,
                                const bool from_halt, const bool opcode_fetched) noexcept {
    if (interrupt_observer_) {
        interrupt_observer_(interrupt_observer_context_, registers_.pc,
                            pending_interrupts(bus), opcode_fetched);
    }
    ime_ = false;
    ime_enable_delay_ = 0;
    halted_ = false;
    stopped_ = false;
    halt_entry_pending_ = false;
    speed_switch_cycles_ = 0;
    speed_switch_resume_ = false;
    halt_bug_ = false;
    if (from_halt && bus.hdma_resume_pending_) {
        // The first entry cycle occupies the same slot as the resumed
        // opcode fetch. Consume the qualified HBlank request at that boundary.
        idle(bus, 4);
        bus.resume_hblank_dma();
        if (!opcode_fetched) idle(bus, 4);
    } else {
        idle(bus, opcode_fetched ? 4 : 8);
    }
    --registers_.sp;
    write8(bus, registers_.sp, static_cast<std::uint8_t>(registers_.pc >> 8));
    const bool start_gdma = defer_paired_write_gdma(bus);
    --registers_.sp;
    idle(bus, 4);

    // Interrupt arbitration occurs during the low-byte stack write. In
    // particular, a high-byte write to IE can cancel the dispatch or select a
    // different interrupt, while a low-byte write to IE is already too late.
    const auto dispatched = pending_interrupts(bus);
    bus.cpu_write8(registers_.sp, static_cast<std::uint8_t>(registers_.pc));
    if (start_gdma) bus.gdma_phase_ = 1;

    unsigned interrupt = 0;
    const auto late_stat_ack = (dispatched & 0x03U) == 0x02U &&
                              !bus.cgb_hardware_ && !bus.sgb_adapter_.enabled();
    if (dispatched != 0) {
        while ((dispatched & (1U << interrupt)) == 0) {
            ++interrupt;
        }
        const auto mask = static_cast<std::uint8_t>(1U << interrupt);
        bus.write8(0xFF0F,
                   static_cast<std::uint8_t>(bus.read8(0xFF0F) & ~mask));
    }
    // A normal DMG timer dispatch has one internal vector-entry cycle during
    // which the CPU-visible interrupt timing advances but the timer input
    // does not.  This is the boundary exercised by Wilbert's 45/46-NOP
    // timer_if fixture, including monochrome compatibility mode on CGB hardware.
    // Native CGB mode clocks the timer throughout all twenty entry cycles.
    // HALT dispatch and every other interrupt source keep
    // the ordinary peripheral timing path.
    // Keep the STAT reset effective through vector entry and its first
    // opcode fetch. This is distinct from a software IF write: an edge
    // coincident with acknowledgment is consumed, while a later edge
    // can retrigger. Do not shift LY/coincidence or IF read timing, or
    // change the DMG timer path when multiple sources are pending together.
    stat_acknowledgment_ = late_stat_ack;
    if (bus.cgb_mode_ || from_halt || (dispatched & 0x04U) == 0) {
        idle(bus, 4);
    } else {
        idle_without_timer(bus, 4);
    }
    if (late_stat_ack)
        bus.write8(0xFF0F, static_cast<std::uint8_t>(bus.read8(0xFF0F) & ~0x02U));
    registers_.pc = dispatched == 0
                        ? 0
                        : static_cast<std::uint16_t>(0x0040 + interrupt * 8);
    return 20;
}

bool Cpu::condition(const unsigned index) const noexcept {
    switch (index) {
    case 0: return !flag(zero_flag);
    case 1: return flag(zero_flag);
    case 2: return !flag(carry_flag);
    default: return flag(carry_flag);
    }
}

void Cpu::wait_for_gdma(MemoryBus& bus) noexcept {
    while (bus.gdma_phase_ != 0) {
        bus.tick(4);
        dma_wait_cycles_ += 4;
    }
}

void Cpu::idle(MemoryBus& bus, const unsigned cycles) noexcept {
    wait_for_gdma(bus);
    if (bus.hdma_active_) {
        // An HBlank can seize the bus inside an instruction's idle/access
        // cycle. Preserve the remaining CPU clocks instead of letting them
        // overlap the DMA wait. Peripherals keep advancing during the wait.
        for (unsigned cycle = 0; cycle < cycles; ++cycle) {
            bus.tick_cpu_clocks(1, !halted_);
            wait_for_gdma(bus);
        }
    } else bus.tick_cpu_clocks(cycles, !halted_);
    step_cycles_ += cycles;
}

void Cpu::idle_without_timer(MemoryBus& bus, const unsigned cycles) noexcept {
    wait_for_gdma(bus);
    if (bus.hdma_active_) {
        for (unsigned cycle = 0; cycle < cycles; ++cycle) {
            bus.tick_without_timer(1);
            wait_for_gdma(bus);
        }
    } else bus.tick_without_timer(cycles);
    step_cycles_ += cycles;
}

std::uint8_t Cpu::read8(MemoryBus& bus, const std::uint16_t address) noexcept {
    if (bus.cgb_mode_ && (address == 0xFF69 || address == 0xFF6B)) {
        // Native palette data is sampled before the last machine cycle.
        // Keep its clocks, DMA arbitration and instruction duration intact.
        const auto value = bus.cpu_read8(address);
        idle(bus, 4);
        return value;
    }
    // IF is sampled before the final T-cycle's STAT edge. Preserve the normal
    // final-cycle value for ordinary reads, but retain the pre-edge value when
    // a STAT request was raised by that final cycle.
    if (address == 0xFF0F) {
        bus.last_ppu_requests_ &= static_cast<std::uint8_t>(~0x08U);
        idle(bus, 3);
        const auto value = bus.cpu_read8(address);
        idle(bus, 1);
        if ((bus.last_ppu_requests_ & 0x02U) != 0 &&
            bus.ppu_.first_line_stat_read_race()) {
            // Keep an already-pending STAT flag and final-cycle non-STAT
            // requests; only the newly coincident mode edge reads late.
            return static_cast<std::uint8_t>((bus.cpu_read8(address) & ~0x02U) |
                                             (value & 0x02U));
        }
        return (bus.last_ppu_requests_ & 0x08) != 0
                   ? static_cast<std::uint8_t>(value & ~0x02U)
                   : bus.cpu_read8(address);
    }
    idle(bus, 4);
    return bus.cpu_read8(address);
}

void Cpu::write8(MemoryBus& bus, const std::uint16_t address,
                 const std::uint8_t value) noexcept {
    if (bus.cgb_mode_ && (address == 0xFF69 || address == 0xFF6B)) {
        bus.cpu_write8(address, value);
        idle(bus, 4);
        return;
    }
    idle(bus, 4);
    bus.cpu_write8(address, value);
}

void Cpu::push(MemoryBus& bus, const std::uint16_t value) noexcept {
    idle(bus, 4);
    --registers_.sp;
    write8(bus, registers_.sp, static_cast<std::uint8_t>(value >> 8));
    const bool start_gdma = defer_paired_write_gdma(bus);
    --registers_.sp;
    write8(bus, registers_.sp, static_cast<std::uint8_t>(value));
    if (start_gdma) bus.gdma_phase_ = 1;
}

bool Cpu::defer_paired_write_gdma(MemoryBus& bus) noexcept {
    // The high stack write can request GDMA. Let the low stack write reach
    // the bus before the controller starts reading the source. Both writes
    // complete in one step, so the deferral is local to the stack push.
    if (bus.gdma_phase_ != 1 || bus.hdma_active_) return false;
    bus.gdma_phase_ = 0;
    return true;
}

std::uint16_t Cpu::pop(MemoryBus& bus) noexcept {
    const auto low = read8(bus, registers_.sp++);
    const auto high = read8(bus, registers_.sp++);
    return static_cast<std::uint16_t>(
        low | (static_cast<std::uint16_t>(high) << 8));
}

std::uint8_t Cpu::fetch8(MemoryBus& bus) noexcept {
    const auto value = read8(bus, registers_.pc);
    if (stat_acknowledgment_) {
        bus.write8(0xFF0F, static_cast<std::uint8_t>(bus.read8(0xFF0F) & ~0x02U));
        stat_acknowledgment_ = false;
    }
    if (halt_bug_) {
        halt_bug_ = false;
    } else {
        ++registers_.pc;
    }
    return value;
}

std::uint16_t Cpu::fetch16(MemoryBus& bus) noexcept {
    const auto low = fetch8(bus);
    const auto high = fetch8(bus);
    return static_cast<std::uint16_t>(low | (static_cast<std::uint16_t>(high) << 8));
}

std::uint8_t Cpu::read_register(const unsigned index, MemoryBus& bus) noexcept {
    switch (index) {
    case 0: return registers_.b;
    case 1: return registers_.c;
    case 2: return registers_.d;
    case 3: return registers_.e;
    case 4: return registers_.h;
    case 5: return registers_.l;
    case 6: return read8(bus, hl());
    default: return registers_.a;
    }
}

void Cpu::write_register(const unsigned index, const std::uint8_t value,
                         MemoryBus& bus) noexcept {
    switch (index) {
    case 0: registers_.b = value; break;
    case 1: registers_.c = value; break;
    case 2: registers_.d = value; break;
    case 3: registers_.e = value; break;
    case 4: registers_.h = value; break;
    case 5: registers_.l = value; break;
    case 6: write8(bus, hl(), value); break;
    default: registers_.a = value; break;
    }
}

std::uint16_t Cpu::bc() const noexcept {
    return static_cast<std::uint16_t>((static_cast<std::uint16_t>(registers_.b) << 8) |
                                      registers_.c);
}

std::uint16_t Cpu::de() const noexcept {
    return static_cast<std::uint16_t>((static_cast<std::uint16_t>(registers_.d) << 8) |
                                      registers_.e);
}

std::uint16_t Cpu::hl() const noexcept {
    return static_cast<std::uint16_t>((static_cast<std::uint16_t>(registers_.h) << 8) |
                                      registers_.l);
}

std::uint16_t Cpu::register_pair(const unsigned index) const noexcept {
    switch (index) {
    case 0: return bc();
    case 1: return de();
    case 2: return hl();
    default: return registers_.sp;
    }
}

std::uint16_t Cpu::stack_register_pair(const unsigned index) const noexcept {
    if (index == 3) {
        return static_cast<std::uint16_t>(
            (static_cast<std::uint16_t>(registers_.a) << 8) | registers_.f);
    }
    return register_pair(index);
}

void Cpu::set_bc(const std::uint16_t value) noexcept {
    registers_.b = static_cast<std::uint8_t>(value >> 8);
    registers_.c = static_cast<std::uint8_t>(value);
}

void Cpu::set_de(const std::uint16_t value) noexcept {
    registers_.d = static_cast<std::uint8_t>(value >> 8);
    registers_.e = static_cast<std::uint8_t>(value);
}

void Cpu::set_hl(const std::uint16_t value) noexcept {
    registers_.h = static_cast<std::uint8_t>(value >> 8);
    registers_.l = static_cast<std::uint8_t>(value);
}

void Cpu::set_register_pair(const unsigned index, const std::uint16_t value) noexcept {
    switch (index) {
    case 0: set_bc(value); break;
    case 1: set_de(value); break;
    case 2: set_hl(value); break;
    default: registers_.sp = value; break;
    }
}

void Cpu::set_stack_register_pair(const unsigned index,
                                  const std::uint16_t value) noexcept {
    if (index == 3) {
        registers_.a = static_cast<std::uint8_t>(value >> 8);
        registers_.f = static_cast<std::uint8_t>(value & 0xF0);
        return;
    }
    set_register_pair(index, value);
}

bool Cpu::flag(const std::uint8_t mask) const noexcept {
    return (registers_.f & mask) != 0;
}

void Cpu::add(const std::uint8_t value, const bool with_carry) noexcept {
    const auto carry = static_cast<std::uint8_t>(with_carry && flag(carry_flag));
    const auto old_a = registers_.a;
    const auto result = static_cast<std::uint16_t>(old_a) + value + carry;
    registers_.a = static_cast<std::uint8_t>(result);
    registers_.f = static_cast<std::uint8_t>(
        (registers_.a == 0 ? zero_flag : 0) |
        (((old_a & 0x0F) + (value & 0x0F) + carry > 0x0F)
             ? half_carry_flag
             : 0) |
        (result > 0xFF ? carry_flag : 0));
}

void Cpu::subtract(const std::uint8_t value, const bool with_carry) noexcept {
    const auto carry = static_cast<std::uint8_t>(with_carry && flag(carry_flag));
    const auto old_a = registers_.a;
    const auto subtrahend = static_cast<std::uint16_t>(value) + carry;
    registers_.a = static_cast<std::uint8_t>(old_a - subtrahend);
    registers_.f = static_cast<std::uint8_t>(
        (registers_.a == 0 ? zero_flag : 0) | subtract_flag |
        ((old_a & 0x0F) < ((value & 0x0F) + carry) ? half_carry_flag : 0) |
        (static_cast<std::uint16_t>(old_a) < subtrahend ? carry_flag : 0));
}

void Cpu::compare(const std::uint8_t value) noexcept {
    const auto old_a = registers_.a;
    subtract(value, false);
    registers_.a = old_a;
}

std::uint8_t Cpu::increment(const std::uint8_t value) noexcept {
    const auto result = static_cast<std::uint8_t>(value + 1);
    registers_.f = static_cast<std::uint8_t>(
        (registers_.f & carry_flag) |
        (result == 0 ? zero_flag : 0) |
        ((value & 0x0F) == 0x0F ? half_carry_flag : 0));
    return result;
}

std::uint8_t Cpu::decrement(const std::uint8_t value) noexcept {
    const auto result = static_cast<std::uint8_t>(value - 1);
    registers_.f = static_cast<std::uint8_t>(
        (registers_.f & carry_flag) |
        (result == 0 ? zero_flag : 0) | subtract_flag |
        ((value & 0x0F) == 0 ? half_carry_flag : 0));
    return result;
}

void Cpu::decimal_adjust() noexcept {
    std::uint8_t correction = 0;
    auto carry = flag(carry_flag);
    if (!flag(subtract_flag)) {
        if (carry || registers_.a > 0x99) {
            correction |= 0x60;
            carry = true;
        }
        if (flag(half_carry_flag) || (registers_.a & 0x0F) > 0x09) {
            correction |= 0x06;
        }
        registers_.a = static_cast<std::uint8_t>(registers_.a + correction);
    } else {
        if (carry) correction |= 0x60;
        if (flag(half_carry_flag)) correction |= 0x06;
        registers_.a = static_cast<std::uint8_t>(registers_.a - correction);
    }
    registers_.f = static_cast<std::uint8_t>(
        (registers_.f & subtract_flag) |
        (registers_.a == 0 ? zero_flag : 0) |
        (carry ? carry_flag : 0));
}

} // namespace gameboy
