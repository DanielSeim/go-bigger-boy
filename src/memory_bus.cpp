#include "gameboy/memory_bus.hpp"

#include <utility>

namespace gameboy {
namespace {
constexpr unsigned oam_dma_byte_cycles = 4;
constexpr unsigned oam_dma_size = 0xA0;
constexpr unsigned oam_dma_start_cycles = 8;

std::uint64_t sgb_hash_append(const std::uint64_t hash,
                              const std::uint8_t value) noexcept {
    return (hash ^ value) * UINT64_C(1099511628211);
}

template <typename T>
std::uint64_t sgb_hash_append_integer(std::uint64_t hash,
                                      const T value) noexcept {
    for (std::size_t index = 0; index < sizeof(T); ++index) {
        hash = sgb_hash_append(
            hash, static_cast<std::uint8_t>(value >> (index * 8)));
    }
    return hash;
}
}

MemoryBus::MemoryBus(Cartridge cartridge)
    : cartridge_(std::move(cartridge)),
      cgb_wram_(std::make_unique<std::array<std::uint8_t, 0x6000>>()),
      cgb_mode_(cartridge_.supports_cgb()),
      cgb_hardware_(cgb_mode_) {
    ppu_.set_cgb_mode(cgb_mode_);
    serial_ = SerialPort{cgb_mode_};
    serial_.set_completion_callback(this, &MemoryBus::serial_transfer_complete);
}

std::uint64_t MemoryBus::debug_sgb_state_hash() const noexcept {
    auto hash = UINT64_C(14695981039346656037);
    for (const auto pixel : ppu_.sgb_framebuffer()) {
        hash = sgb_hash_append_integer(hash, pixel);
    }
    for (std::uint16_t index = 0; index < 0x2000; ++index) {
        hash = sgb_hash_append(hash, ppu_.debug_read_sgb_border_tile(index));
    }
    for (std::uint16_t index = 0; index < 0x1000; ++index) {
        hash = sgb_hash_append(hash, ppu_.debug_read_sgb_border_pct(index));
    }
    for (std::uint16_t index = 0; index < 0x800; ++index) {
        hash = sgb_hash_append_integer(hash, ppu_.debug_read_sgb_palette(index));
    }
    for (std::uint8_t index = 0; index < 16; ++index) {
        hash = sgb_hash_append_integer(
            hash, ppu_.debug_read_sgb_active_palette(index));
    }
    for (std::uint8_t y = 0; y < 18; ++y) {
        for (std::uint8_t x = 0; x < 20; ++x) {
            hash = sgb_hash_append(hash, ppu_.debug_read_sgb_attribute(x, y));
        }
    }
    hash = sgb_hash_append(hash, ppu_.sgb_mask_mode());
    const auto& diagnostics = sgb_adapter_.diagnostics();
    hash = sgb_hash_append(hash, diagnostics.enabled ? 1 : 0);
    hash = sgb_hash_append_integer(hash, diagnostics.packets_completed);
    hash = sgb_hash_append_integer(hash, diagnostics.commands_applied);
    hash = sgb_hash_append_integer(hash, diagnostics.malformed_packets);
    hash = sgb_hash_append(hash, diagnostics.last_command);
    hash = sgb_hash_append(hash, diagnostics.last_packet_bytes);
    hash = sgb_hash_append(hash, diagnostics.player_count);
    hash = sgb_hash_append(hash, diagnostics.current_player);
    const auto& history = sgb_adapter_.command_history();
    for (std::size_t index = 0; index < sgb_adapter_.command_history_size(); ++index) {
        const auto history_index =
            (sgb_adapter_.command_history_oldest() + index) %
            SgbAdapter::command_history_capacity;
        const auto& record = history[history_index];
        hash = sgb_hash_append_integer(hash, record.sequence);
        hash = sgb_hash_append(hash, record.command);
        hash = sgb_hash_append(hash, record.packet_bytes);
        for (std::size_t byte = 0; byte < record.packet_bytes; ++byte) {
            hash = sgb_hash_append(hash, record.packet[byte]);
        }
    }
    return hash;
}

void MemoryBus::initialize_work_ram_power_on() noexcept {
    // Hardware WRAM is undefined at power-on. A fixed PRNG gives nonuniform
    // contents while keeping resets, recordings and test captures reproducible.
    // This is not a measured SRAM-cell pattern; HRAM/VRAM and battery RAM have
    // their own initialization contracts and are deliberately excluded.
    std::uint32_t seed = 0x6D2B79F5U;
    const auto next = [&seed]() noexcept {
        seed ^= seed << 13;
        seed ^= seed >> 17;
        seed ^= seed << 5;
        return static_cast<std::uint8_t>(seed >> 24);
    };
    for (auto& byte : wram_) byte = next();
    for (auto& byte : *cgb_wram_) byte = next();
}

void MemoryBus::initialize_post_boot(const HardwareModel model) noexcept {
    staged_speed_switch_ = model == HardwareModel::cgb || model == HardwareModel::cgb_e;
    sgb_host_audio_.clear();
    // The selected hardware profile controls the CPU-visible mode.  A
    // cartridge can advertise CGB compatibility while still being run in an
    // explicit SGB profile; in that case the game must see DMG/SGB hardware
    // so it takes its SGB command path instead of the CGB path.
    const auto cgb_profile = is_cgb_hardware(model);
    cgb_mode_ = cgb_profile && cartridge_.supports_cgb();
    ppu_.set_cgb_mode(cgb_mode_);
    serial_ = SerialPort{cgb_mode_};
    serial_.set_completion_callback(this, &MemoryBus::serial_transfer_complete);
    cgb_hardware_ = is_cgb_hardware(model);
    // The APU's 1 MHz alignment divider starts in its low phase at the boot
    // handoff.  It is intentionally independent of the free-running DIV
    // counter: normal-speed APU clocks are already one tick per bus cycle.
    apu_cycle_phase_ = false;
    ppu_.set_cgb_hardware(cgb_hardware_);
    ppu_.set_cgb_late_revision(model == HardwareModel::cgb ||
                               model == HardwareModel::cgb_e || is_agb_hardware(model));
    ppu_.cgb_c_revision_ = model == HardwareModel::cgb_c;
    ppu_.cgb_e_revision_ = model == HardwareModel::cgb || model == HardwareModel::cgb_e;
    timer_.initialize_post_boot(model, cgb_mode_);
    // The serial divider is reset-derived and is not synchronized when a
    // transfer starts. Preserve the phase at the boot-ROM handoff.
    serial_.initialize_post_boot(model);
    apu_.initialize_post_boot(model, timer_.apu_signal());
    static_cast<void>(joypad_.write(
        model == HardwareModel::sgb || model == HardwareModel::sgb2 ||
                cgb_hardware_
            ? 0x30
            : 0x00));
    // Do not interpret the post-boot JOYP initialization write as the start
    // of an SGB command packet. Enable the parser only after that write.
    sgb_adapter_.set_enabled(model == HardwareModel::sgb ||
                             model == HardwareModel::sgb2);
    io_[0x0F] = 0xE1;
    static_cast<void>(ppu_.write_register(0xFF42, 0x00));
    static_cast<void>(ppu_.write_register(0xFF43, 0x00));
    static_cast<void>(ppu_.write_register(0xFF45, 0x00));
    static_cast<void>(ppu_.write_register(0xFF47, 0xFC));
    static_cast<void>(ppu_.write_register(0xFF48, 0xFF));
    static_cast<void>(ppu_.write_register(0xFF49, 0xFF));
    static_cast<void>(ppu_.write_register(0xFF4A, 0x00));
    static_cast<void>(ppu_.write_register(0xFF4B, 0x00));
    if (ppu_.write_register(0xFF40, 0x91)) {
        request_interrupt(1);
    }
    std::array<std::uint8_t, 48> logo{};
    for (unsigned i = 0; i < logo.size(); ++i)
        logo[i] = cartridge_.read(static_cast<std::uint16_t>(0x104 + i));
    ppu_.initialize_post_boot_phase(model, logo);
}

void MemoryBus::initialize_dmg_power_on() {
    // Allocate the replacement PPU first, before modifying the live machine.
    Ppu fresh_ppu;
    fresh_ppu.set_dmg_palette(ppu_.dmg_palette());
    ppu_ = std::move(fresh_ppu);
    const auto audio_enabled = apu_.audio_enabled();
    apu_ = Apu{};
    apu_.set_audio_enabled(audio_enabled);
    timer_ = Timer{};
    joypad_ = Joypad{};
    // DMG powers on with both input groups selected (JOYP=CF with no keys).
    // The original boot does not write JOYP, unlike our explicit fast boot.
    static_cast<void>(joypad_.write(0));
    sgb_adapter_ = SgbAdapter{};
    sgb_host_audio_.clear();
    serial_.initialize_dmg_power_on();
    serial_.set_completion_callback(this, &MemoryBus::serial_transfer_complete);
    serial_.reset_diagnostics();
    serial_output_.clear();
    boot_rom_enabled_ = false;
    initialize_work_ram_power_on();
    io_.fill(0);
    hram_.fill(0);
    interrupt_enable_ = 0;
    serial_cycles_remaining_ = 0;
    serial_clock_ = 0;
    oam_dma_source_ = 0;
    oam_dma_index_ = 0;
    oam_dma_cycle_ = 0;
    oam_dma_active_ = false;
    oam_dma_pending_source_ = 0;
    oam_dma_start_delay_ = 0;
    wram_bank_ = 1;
    cgb_mode_ = false;
    cgb_hardware_ = false;
    apu_cycle_phase_ = false;
    hdma_source_ = 0;
    hdma_destination_ = 0x8000;
    hdma_blocks_remaining_ = 0;
    hdma_active_ = false;
    hdma_resume_pending_ = false;
    gdma_phase_ = gdma_ticks_ = gdma_byte_ = gdma_latch_ = 0;
    double_speed_ = false;
    speed_switch_requested_ = false;
    last_ppu_requests_ = 0;
    debug_bus_cycles_ = 0;
    normalized_clocks_ = 0;
    staged_speed_switch_ = false;
    timer_paused_ = false;
    debug_io_trace_.clear();
    if (printer_connected_) printer_.reset();
}

void MemoryBus::initialize_cgb_power_on(const HardwareModel model) {
    initialize_dmg_power_on();
    apu_.initialize_power_on(model);
    staged_speed_switch_ = model == HardwareModel::cgb || model == HardwareModel::cgb_e;
    cgb_hardware_ = true;
    cgb_mode_ = cartridge_.supports_cgb();
    ppu_.set_cgb_mode(cgb_mode_);
    ppu_.set_cgb_hardware(true);
    ppu_.set_cgb_late_revision(model == HardwareModel::cgb || model == HardwareModel::cgb_e || is_agb_hardware(model));
    ppu_.cgb_c_revision_ = model == HardwareModel::cgb_c;
    ppu_.cgb_e_revision_ = model == HardwareModel::cgb || model == HardwareModel::cgb_e;
    serial_.initialize_cgb_power_on(cgb_mode_);
    static_cast<void>(joypad_.write(0x30));
}

void MemoryBus::initialize_sgb_power_on(const HardwareModel model) {
    initialize_dmg_power_on();
    // Preserve the established cold-sgb-v1 playback profile. The synthetic
    // DMG/CGB SRAM pattern is not a hardware measurement and changing this
    // input changes SGB title uploads/audio. Keep the host's deterministic
    // zero-filled cold RAM, including ICD resets; battery RAM is separate.
    wram_.fill(0);
    cgb_wram_->fill(0);
    apu_.initialize_power_on(model);
    staged_speed_switch_ = model == HardwareModel::cgb || model == HardwareModel::cgb_e;
    ppu_.set_sgb_mode(true);
    static_cast<void>(joypad_.write(0x30));
    sgb_adapter_.set_enabled(true);
}

void MemoryBus::install_boot_rom(const DiagnosticBootRom& rom) noexcept {
    boot_rom_ = rom;
    boot_rom_enabled_ = true;
}

bool MemoryBus::boot_rom_enabled() const noexcept { return boot_rom_enabled_; }

std::uint8_t MemoryBus::read8(const std::uint16_t address) const noexcept {
    if (boot_rom_enabled_ && address < boot_rom_.size()) {
        return boot_rom_[address];
    }
    if (address <= 0x7FFF || (address >= 0xA000 && address <= 0xBFFF)) {
        return cartridge_.read(address);
    }
    if (address <= 0x9FFF) {
        return ppu_.read_vram(address);
    }
    if (address <= 0xFDFF) {
        return read_wram(address);
    }
    if (address <= 0xFE9F) {
        return ppu_.read_oam(address);
    }
    if (address <= 0xFEFF) {
        return 0xFF;
    }
    if (address == 0xFF00) {
        return sgb_adapter_.read_joypad(joypad_);
    }
    switch (address) {
    case 0xFF01: return serial_.read_data();
    case 0xFF02: return serial_.read_control();
    case 0xFF04: return timer_.divider();
    case 0xFF05: return timer_.counter();
    case 0xFF06: return timer_.modulo();
    case 0xFF07: return timer_.control();
    case 0xFF0F: return static_cast<std::uint8_t>(0xE0 | io_[0x0F]);
    case 0xFF44: return ppu_.visible_ly(double_speed_);
    case 0xFF46: return io_[0x46];
    case 0xFF50: return boot_rom_enabled_ ? 0x00 : 0xFF;
    case 0xFF4D:
        return cgb_mode_
                   ? static_cast<std::uint8_t>(
                         0x7E | (double_speed_ ? 0x80 : 0) |
                         (speed_switch_requested_ ? 0x01 : 0))
                   : 0xFF;
    case 0xFF51: return cgb_mode_ ? static_cast<std::uint8_t>(hdma_source_ >> 8)
                                  : 0xFF;
    case 0xFF52: return cgb_mode_ ? static_cast<std::uint8_t>(hdma_source_ & 0xF0)
                                  : 0xFF;
    case 0xFF53:
        return cgb_mode_ ? static_cast<std::uint8_t>(0xE0 |
                                                     ((hdma_destination_ >> 8) & 0x1F))
                         : 0xFF;
    case 0xFF54:
        return cgb_mode_ ? static_cast<std::uint8_t>(hdma_destination_ & 0xF0)
                         : 0xFF;
    case 0xFF55:
        if (!cgb_mode_) return 0xFF;
        if (gdma_phase_ != 0 && hdma_blocks_remaining_ != 0)
            return static_cast<std::uint8_t>(hdma_blocks_remaining_ - 1);
        return hdma_active_
                   ? static_cast<std::uint8_t>(hdma_blocks_remaining_ - 1)
                   : static_cast<std::uint8_t>(
                         0x80 | (hdma_blocks_remaining_ == 0
                                     ? 0x7F
                                     : hdma_blocks_remaining_ - 1));
    case 0xFF70:
        return cgb_mode_ ? static_cast<std::uint8_t>(0xF8 | wram_bank_) : 0xFF;
    case 0xFF72:
    case 0xFF73: return cgb_hardware_ ? io_[address - 0xFF00] : 0xFF;
    case 0xFF74: return cgb_mode_ ? io_[0x74] : 0xFF;
    case 0xFF75:
        return cgb_hardware_
                   ? static_cast<std::uint8_t>(0x8F | (io_[0x75] & 0x70))
                   : 0xFF;
    case 0xFF76: return apu_.pcm12();
    case 0xFF77: return apu_.pcm34();
    default: break;
    }
    if (Apu::handles_register(address)) {
        return apu_.read_register(address);
    }
    if (Ppu::handles_register(address)) {
        return ppu_.read_register(address);
    }
    if (address <= 0xFF7F) {
        // Unmapped hardware I/O reads as an open bus with every bit set.
        return 0xFF;
    }
    if (address <= 0xFFFE) {
        return hram_[address - 0xFF80];
    }
    return interrupt_enable_;
}

std::uint16_t MemoryBus::read16(const std::uint16_t address) const noexcept {
    const auto low = read8(address);
    const auto high = read8(static_cast<std::uint16_t>(address + 1));
    return static_cast<std::uint16_t>(low | (static_cast<std::uint16_t>(high) << 8));
}

std::uint8_t MemoryBus::cpu_read8(const std::uint16_t address) const noexcept {
    if (address == 0xFF46) return read8(address);
    if (oam_dma_blocks(address)) {
        if (address >= 0xFE00 && address <= 0xFE9F) return 0xFF;
        // A contending CPU sees the source byte driven by DMA, including
        // instruction fetches and stack reads. The current index names the
        // byte on the next DMA machine cycle; raw/debug reads stay unaffected.
        return read8(static_cast<std::uint16_t>(oam_dma_source_ + oam_dma_index_));
    }
    if (cgb_mode_ && (address == 0xFF69 || address == 0xFF6B)) {
        return ppu_.cpu_read_palette(address, double_speed_);
    }
    if (address >= 0x8000 && address <= 0x9FFF) return ppu_.cpu_read_vram(address, double_speed_);
    return read8(address);
}

void MemoryBus::cpu_write8(const std::uint16_t address,
                           const std::uint8_t value) noexcept {
    if (address != 0xFF46 && oam_dma_blocks(address)) return;
    if (cgb_mode_ && (address == 0xFF69 || address == 0xFF6B)) {
        trace_io_write(address, value);
        if (ppu_.cpu_write_palette(address, value, double_speed_, debug_bus_cycles_)) {
            request_interrupt(1);
        }
        return;
    }
    if (address == 0xFF07) {
        timer_.write_control(value, true);
        return;
    }
    if (address >= 0x8000 && address <= 0x9FFF) {
        ppu_.cpu_write_vram(address, value, double_speed_);
        return;
    }
    const bool observed = control_write_observer_ && (address < 0x8000 || address == 0xFF40);
    if (observed) control_write_observer_(control_write_context_, *this, address, value, true);
    write8(address, value);
    if (observed) control_write_observer_(control_write_context_, *this, address, value, false);
}

bool MemoryBus::oam_dma_blocks(const std::uint16_t address) const noexcept {
    if (!oam_dma_active_) return false;
    if (address >= 0xFE00 && address <= 0xFE9F) return true;

    const auto dma_uses_video_bus =
        oam_dma_source_ >= 0x8000 && oam_dma_source_ <= 0x9FFF;
    if (address >= 0x8000 && address <= 0x9FFF) {
        return dma_uses_video_bus;
    }
    const auto cpu_uses_main_bus = address <= 0x7FFF ||
                                   (address >= 0xA000 && address <= 0xFDFF);
    if (!cpu_uses_main_bus || dma_uses_video_bus) return false;
    if (!cgb_hardware_) return true;
    // CGB has separate cartridge and WRAM buses. A ROM-source transfer must
    // not block WRAM stack traffic, and a WRAM source leaves ROM available.
    const bool source_is_wram = oam_dma_source_ >= 0xC000;
    const bool target_is_wram = address >= 0xC000;
    return source_is_wram == target_is_wram;
}

void MemoryBus::trace_io_write(const std::uint16_t address, const std::uint8_t value) noexcept {
    if (debug_io_trace_enabled_ && address >= 0xFF00 && address <= 0xFF7F) {
        debug_io_trace_.push_back(IoTraceEvent{
            debug_bus_cycles_, address, value,
            ppu_.visible_ly(double_speed_),
            static_cast<std::uint16_t>(ppu_.debug_dot()),
            ppu_.debug_mode()});
        if (debug_io_trace_.size() > 8192) {
            debug_io_trace_.erase(debug_io_trace_.begin(),
                                  debug_io_trace_.begin() + 4096);
        }
    }
}

void MemoryBus::write8(const std::uint16_t address, const std::uint8_t value) noexcept {
    trace_io_write(address, value);
    if (address <= 0x7FFF || (address >= 0xA000 && address <= 0xBFFF)) {
        cartridge_.write(address, value);
    } else if (address <= 0x9FFF) {
        ppu_.write_vram(address, value);
    } else if (address <= 0xFDFF) {
        write_wram(address, value);
    } else if (address <= 0xFE9F) {
        ppu_.write_oam(address, value);
    } else if (address <= 0xFEFF) {
        // This region is unusable on Game Boy hardware.
    } else if (address == 0xFF00) {
        if (sgb_adapter_.write_joypad(value, joypad_, ppu_)) {
            request_interrupt(4);
        }
    } else if (address == 0xFF01) {
        serial_.write_data(value);
        io_[0x01] = value;
    } else if (address == 0xFF02) {
        serial_.write_control(value);
        io_[0x02] = static_cast<std::uint8_t>(value & (cgb_mode_ ? 0x83 : 0x81));
    } else if (address == 0xFF04) {
        timer_.write_divider();
        for (auto ticks = timer_.take_apu_ticks(); ticks > 0; --ticks) {
            apu_.clock_frame_sequencer();
        }
    } else if (address == 0xFF05) {
        timer_.write_counter(value);
    } else if (address == 0xFF06) {
        timer_.write_modulo(value);
    } else if (address == 0xFF07) {
        timer_.write_control(value);
    } else if (address == 0xFF0F) {
        io_[0x0F] = static_cast<std::uint8_t>(value & 0x1F);
    } else if (address == 0xFF46) {
        io_[0x46] = value;
        const auto source_page = value >= 0xE0
                                     ? static_cast<std::uint8_t>(value - 0x20)
                                     : value;
        oam_dma_pending_source_ =
            static_cast<std::uint16_t>(source_page << 8);
        oam_dma_start_delay_ = oam_dma_start_cycles;
    } else if (address == 0xFF50 && boot_rom_enabled_) {
        io_[0x50] = value;
        if (value != 0) boot_rom_enabled_ = false;
    } else if (address == 0xFF4D) {
        if (cgb_mode_) speed_switch_requested_ = (value & 0x01) != 0;
    } else if (address >= 0xFF51 && address <= 0xFF55) {
        write_hdma_register(address, value);
    } else if (address == 0xFF70) {
        if (cgb_mode_) {
            wram_bank_ = static_cast<std::uint8_t>(value & 0x07);
        }
    } else if (cgb_hardware_ &&
               (address == 0xFF72 || address == 0xFF73)) {
        io_[address - 0xFF00] = value;
    } else if (cgb_mode_ && address == 0xFF74) {
        io_[0x74] = value;
    } else if (cgb_hardware_ && address == 0xFF75) {
        io_[0x75] = static_cast<std::uint8_t>(value & 0x70);
    } else if (Apu::handles_register(address)) {
        apu_.write_register(address, value,
                            address == 0xFF26 ? timer_.apu_signal() : false);
    } else if (Ppu::handles_register(address)) {
        if (ppu_.write_register(address, value, debug_bus_cycles_)) {
            request_interrupt(1);
        }
        if (!ppu_.lcd_enabled()) hdma_resume_pending_ = false;
    } else if (address <= 0xFF7F) {
        // Writes to unmapped hardware I/O are ignored.
    } else if (address <= 0xFFFE) {
        hram_[address - 0xFF80] = value;
    } else {
        interrupt_enable_ = value;
    }
}

void MemoryBus::tick(const unsigned cycles) noexcept {
    tick_cpu_clocks(cycles, true);
}

void MemoryBus::tick_cpu_clocks(const unsigned cycles, const bool permit_hblank_dma) noexcept {
    // Preserve per-byte visibility and peripheral/source ordering for both
    // general DMA and HBlank-scheduled VRAM DMA blocks.
    // The ordinary path retains its existing batching when no DMA is active.
    if ((gdma_phase_ != 0 || hdma_active_) && cycles > 1) {
        for (unsigned cycle = 0; cycle < cycles; ++cycle) tick_cpu_clocks(1, permit_hblank_dma);
        return;
    }
    debug_bus_cycles_ += cycles;
    // Preserve the half-dot phase when a double-speed bus cycle is split
    // (notably the 3+1 CPU clocks used to read IF). Rounding each call down
    // loses a PPU/cartridge clock. The saved normalized clock already carries
    // this phase; it is independent of the APU's retained speed-switch phase.
    const auto peripheral_cycles = double_speed_
        ? static_cast<unsigned>((static_cast<std::uint64_t>(cycles) +
                                  (normalized_clocks_ & 1U)) / 2)
        : cycles;
    normalized_clocks_ += static_cast<std::uint64_t>(cycles) * (double_speed_ ? 1 : 2);
    // OAM DMA takes 160 CPU M-cycles at either speed (320 PPU dots in
    // CGB double speed). HRAM delay routines must finish before WRAM RETs.
    tick_oam_dma(cycles);
    cartridge_.tick(peripheral_cycles);
    serial_.tick(cycles);
    io_[0x01] = serial_.read_data();
    io_[0x02] = static_cast<std::uint8_t>(
        serial_.read_control() & (cgb_mode_ ? 0x83 : 0x81));

    // DIV/APU edges are synchronous with the timer divider.  Processing the
    // timer in one batch and draining its edge count afterwards can postpone
    // a frame-sequencer clock until the end of an instruction, which is
    // observable when a register or PCM port is read on that boundary.  Keep
    // the timer and APU clocks paired one CPU cycle at a time.  In CGB double
    // speed, the APU advances once per two CPU cycles, matching the existing
    // peripheral-cycle conversion.
    auto timer_interrupt = false;
    if (peripheral_batch_enabled_ && !double_speed_ && !timer_paused_ && cycles &&
        cycles < timer_.cycles_until_apu_tick() && !apu_.sample_boundary_within(cycles)) {
        // No frame-sequencer edge or user sample callback inside this span:
        // the independent per-cycle arithmetic can run in its own tight loop.
        // Preserve TIMA's final-cycle reload lock, not an OR of earlier locks.
        apu_.tick(cycles);
        timer_interrupt = timer_.tick_bus(cycles);
    } else for (unsigned cycle = 0; cycle < cycles; ++cycle) {
        if (!double_speed_) {
            // Sound runs at its normal rate even while the CPU is in normal
            // speed.  Do not advance the 1 MHz phase here; doing so makes the
            // first APU tick after a later speed switch depend on how many
            // normal-speed cycles happened before STOP.
            apu_.tick(1);
        } else {
            // In CGB double speed each CPU bus cycle is a half APU clock.
            // Keep the phase across speed switches and tick on alternating
            // half-cycles, matching the hardware's 1 MHz alignment divider.
            if (apu_cycle_phase_) apu_.tick(1);
            apu_cycle_phase_ = !apu_cycle_phase_;
        }
        if (!timer_paused_) {
            timer_interrupt = timer_.tick(1) || timer_interrupt;
        }
        for (auto ticks = timer_.take_apu_ticks(); ticks > 0; --ticks) {
            apu_.clock_frame_sequencer();
        }
    }
    if (timer_interrupt) {
        request_interrupt(2);
    }
    // Keep HBlank notifications at dot granularity. PPU::tick() returns a
    // bitmask, so ticking a whole batch at once would collapse multiple
    // HBlanks into one notification and make an HDMA transfer miss blocks
    // whenever a caller advances across more than one scanline.
    std::uint8_t ppu_requests = 0;
    if (peripheral_batch_enabled_ && !hdma_active_) {
        // With no HDMA consumer, PPU::tick already ORs precisely the same
        // per-dot notifications. Preserve all dots, but avoid a cross-module
        // function call for every one of them.
        ppu_requests = ppu_.tick(peripheral_cycles, debug_bus_cycles_ - cycles);
    } else for (unsigned cycle = 0; cycle < peripheral_cycles; ++cycle) {
        const auto requests = ppu_.tick(1, debug_bus_cycles_ - cycles + cycle);
        ppu_requests = static_cast<std::uint8_t>(ppu_requests | requests);
        if ((requests & 0x04) != 0 && hdma_active_ && permit_hblank_dma) {
            transfer_hdma_block();
        }
    }
    // Keep the SCX-specific IF sampling marker alive for the complete
    // FF0F read. The STAT edge can occur during the read's third T-cycle,
    // while Cpu::read8 performs its final bus tick afterward.
    last_ppu_requests_ = static_cast<std::uint8_t>(
        (ppu_requests & 0x27) | (last_ppu_requests_ & 0x08) |
        (ppu_requests & 0x08));
    if ((ppu_requests & 0x01) != 0) {
        request_interrupt(0);
    }
    if ((ppu_requests & 0x02) != 0) {
        request_interrupt(1);
    }
    if ((ppu_requests & 0x10) != 0 && (interrupt_enable_ & 0x02) != 0) {
        request_interrupt(1);
    }
    if (gdma_phase_ != 0 && cycles != 0) tick_gdma(double_speed_ ? 1 : 2);
}

void MemoryBus::tick_without_timer(const unsigned cycles) noexcept {
    // CPU interrupt entry uses this only for the timer-specific internal
    // vector cycle.  PPU, APU, serial, DMA, and the debug clock must still
    // advance normally during that cycle.
    const auto previous = timer_paused_;
    timer_paused_ = true;
    tick(cycles);
    timer_paused_ = previous;
}

void MemoryBus::write_hdma_register(const std::uint16_t address,
                                    const std::uint8_t value) noexcept {
    if (!cgb_mode_ || gdma_phase_ != 0) return;
    switch (address) {
    case 0xFF51:
        hdma_source_ = static_cast<std::uint16_t>((value << 8) |
                                                  (hdma_source_ & 0x00F0));
        break;
    case 0xFF52:
        hdma_source_ = static_cast<std::uint16_t>((hdma_source_ & 0xFF00) |
                                                  (value & 0xF0));
        break;
    case 0xFF53:
        hdma_destination_ = static_cast<std::uint16_t>(
            0x8000 | ((value & 0x1F) << 8) | (hdma_destination_ & 0x00F0));
        break;
    case 0xFF54:
        hdma_destination_ = static_cast<std::uint16_t>(
            (hdma_destination_ & 0xFF00) | (value & 0xF0));
        break;
    case 0xFF55:
        hdma_resume_pending_ = false;
        if (hdma_active_ && (value & 0x80) == 0) {
            hdma_active_ = false;
            // Cancellation also latches the written length bits. The
            // physical IO-stack software-write witness reads 81 after 01;
            // writing 00 retains the established 80 cancellation status.
            // Reuse the serialized count; inactive transfers never drain it.
            hdma_blocks_remaining_ = static_cast<std::uint8_t>((value & 0x7F) + 1);
            return;
        }
        hdma_blocks_remaining_ = static_cast<std::uint8_t>((value & 0x7F) + 1);
        if ((value & 0x80) != 0) {
            hdma_active_ = true;
            if (ppu_.hblank_dma_available()) transfer_hdma_block();
        } else {
            hdma_active_ = false;
            gdma_phase_ = 1;
            gdma_ticks_ = 4;
            gdma_byte_ = gdma_latch_ = 0;
        }
        break;
    default: break;
    }
}

void MemoryBus::tick_gdma(const unsigned clocks_8mhz) noexcept {
    gdma_ticks_ = static_cast<std::uint8_t>(gdma_ticks_ - clocks_8mhz);
    if (gdma_ticks_ != 0) return;
    if (gdma_phase_ == 3) {
        gdma_phase_ = 0;
        return;
    }
    if (gdma_phase_ == 2) {
        ppu_.dma_write_vram(hdma_destination_, gdma_latch_);
        hdma_source_ = static_cast<std::uint16_t>(hdma_source_ + 1);
        hdma_destination_ = static_cast<std::uint16_t>(
            0x8000 | ((hdma_destination_ + 1) & 0x1FFF));
        gdma_byte_ = static_cast<std::uint8_t>((gdma_byte_ + 1) & 15);
        if (gdma_byte_ == 0) {
            --hdma_blocks_remaining_;
            const bool hblank_block = hdma_active_;
            if (hdma_blocks_remaining_ == 0) hdma_active_ = false;
            if (hdma_blocks_remaining_ == 0 || hblank_block) {
                gdma_latch_ = 0;
                gdma_phase_ = double_speed_ ? 0 : 3;
                gdma_ticks_ = double_speed_ ? 0 : 4;
                return;
            }
        }
    }
    // Two 4-MHz dots per byte at either CPU speed. Setup takes four
    // normalized ticks; normal speed also has a four-tick final alignment.
    gdma_latch_ = read8(hdma_source_);
    gdma_phase_ = 2;
    gdma_ticks_ = 4;
}

void MemoryBus::transfer_hdma_block() noexcept {
    if (hdma_blocks_remaining_ == 0) {
        hdma_active_ = false;
        return;
    }
    // HBlank chooses when a block starts, not an instantaneous copy. Reuse
    // the timed VRAM bus engine and release the CPU between complete blocks.
    if (gdma_phase_ != 0) return;
    hdma_resume_pending_ = false;
    gdma_phase_ = 1;
    gdma_ticks_ = 4;
    gdma_byte_ = gdma_latch_ = 0;
}

void MemoryBus::halt_hblank_dma() noexcept {
    // Starting HALT during an already active HBlank must not arm catch-up
    // for a later missed HBlank. The adjacent Gambatte m0halt inputs qualify
    // this separately from entry during mode 1/2/3.
    hdma_resume_pending_ = hdma_active_ && ppu_.lcd_enabled() && !ppu_.hblank_dma_available();
}

void MemoryBus::wake_hblank_dma() noexcept {
    // Permission is sampled at HALT exit, before the resumed fetch or IRQ
    // entry can cross the physical HBlank boundary (Gambatte m0unhalt_2).
    hdma_resume_pending_ = hdma_resume_pending_ && hdma_active_ &&
        ppu_.lcd_enabled() && ppu_.hblank_dma_available();
}

void MemoryBus::resume_hblank_dma() noexcept {
    const bool pending = hdma_resume_pending_;
    hdma_resume_pending_ = false;
    // A granted request survives the fetch/IRQ-entry boundary; it is not a
    // reusable notification for a later line. Cancellation/LCD-off clear it.
    if (pending && hdma_active_ && ppu_.lcd_enabled())
        transfer_hdma_block();
}

void MemoryBus::tick_oam_dma(const unsigned cycles) noexcept {
    const auto copy_byte = [this]() {
        const auto source = static_cast<std::uint16_t>(oam_dma_source_ +
                                                       oam_dma_index_);
        ppu_.dma_write_oam(oam_dma_index_, read8(source));
        ++oam_dma_index_;
        if (oam_dma_index_ == oam_dma_size) {
            oam_dma_active_ = false;
            oam_dma_cycle_ = 0;
        }
    };

    for (unsigned cycle = 0; cycle < cycles; ++cycle) {
        if (oam_dma_start_delay_ != 0) {
            --oam_dma_start_delay_;
            if (oam_dma_start_delay_ == 0) {
                oam_dma_source_ = oam_dma_pending_source_;
                oam_dma_index_ = 0;
                oam_dma_cycle_ = 0;
                oam_dma_active_ = true;
                continue;
            }
        }
        if (!oam_dma_active_) continue;
        if (++oam_dma_cycle_ == oam_dma_byte_cycles) {
            oam_dma_cycle_ = 0;
            copy_byte();
        }
    }
}

void MemoryBus::request_interrupt(const unsigned index) noexcept {
    if (index < 5) {
        io_[0x0F] = static_cast<std::uint8_t>(io_[0x0F] | (1U << index));
    }
}

void MemoryBus::set_button(const Button button, const bool pressed) noexcept {
    set_player_button(0, button, pressed);
}

void MemoryBus::set_player_button(const std::uint8_t player,
                                  const Button button,
                                  const bool pressed) noexcept {
    if (player > 3 || (player > 0 && !sgb_adapter_.enabled())) return;
    const auto active = sgb_adapter_.enabled()
                            ? sgb_adapter_.diagnostics().current_player
                            : std::uint8_t{0};
    if (joypad_.set_button(button, pressed, player) && player == active) {
        request_interrupt(4);
    }
}

void MemoryBus::write16(const std::uint16_t address, const std::uint16_t value) noexcept {
    write8(address, static_cast<std::uint8_t>(value & 0xFF));
    write8(static_cast<std::uint16_t>(address + 1),
           static_cast<std::uint8_t>(value >> 8));
}

const Cartridge& MemoryBus::cartridge() const noexcept {
    return cartridge_;
}

Cartridge& MemoryBus::cartridge() noexcept { return cartridge_; }

bool MemoryBus::cgb_mode() const noexcept { return cgb_mode_; }

unsigned MemoryBus::debug_ppu_dot() const noexcept { return ppu_.debug_dot(); }

std::uint8_t MemoryBus::debug_ppu_mode() const noexcept {
    return ppu_.debug_mode();
}

unsigned MemoryBus::debug_ppu_mode3_end_dot() const noexcept {
    return ppu_.debug_mode3_end_dot();
}

bool MemoryBus::double_speed() const noexcept { return double_speed_; }

void MemoryBus::set_dmg_palette(const DmgPalette& palette) noexcept {
    ppu_.set_dmg_palette(palette);
}

std::uint8_t MemoryBus::debug_read_vram(const std::uint8_t bank,
                                        const std::uint16_t offset) const noexcept {
    return ppu_.debug_read_vram(bank, offset);
}

std::uint8_t MemoryBus::debug_read_oam(const std::uint8_t offset) const noexcept {
    return ppu_.debug_read_oam(offset);
}

void MemoryBus::debug_write_oam(const std::uint8_t offset,
                                const std::uint8_t value) noexcept {
    ppu_.debug_write_oam(offset, value);
}

std::uint8_t MemoryBus::debug_read_cgb_bg_palette(
    const std::uint8_t index) const noexcept {
    return ppu_.debug_read_cgb_bg_palette(index);
}

std::uint8_t MemoryBus::debug_read_cgb_object_palette(
    const std::uint8_t index) const noexcept {
    return ppu_.debug_read_cgb_object_palette(index);
}

void MemoryBus::debug_write_vram(const std::uint8_t bank,
                                 const std::uint16_t offset,
                                 const std::uint8_t value) noexcept {
    ppu_.debug_write_vram(bank, offset, value);
}

bool MemoryBus::try_speed_switch() noexcept {
    if (!cgb_mode_ || !speed_switch_requested_) return false;
    speed_switch_requested_ = false;
    double_speed_ = !double_speed_;
    timer_.set_double_speed(double_speed_);
    return true;
}

bool MemoryBus::debug_apu_cycle_phase() const noexcept {
    return apu_cycle_phase_;
}

void MemoryBus::debug_enable_io_trace(const bool enabled) noexcept {
    debug_io_trace_enabled_ = enabled;
    debug_io_trace_.clear();
}

std::vector<MemoryBus::IoTraceEvent> MemoryBus::debug_take_io_trace() noexcept {
    std::vector<IoTraceEvent> output;
    output.swap(debug_io_trace_);
    return output;
}

std::uint8_t MemoryBus::read_wram(std::uint16_t address) const noexcept {
    if (address >= 0xE000) address = static_cast<std::uint16_t>(address - 0x2000);
    if (address < 0xD000 || !cgb_mode_ || wram_bank_ <= 1) {
        return wram_[address - 0xC000];
    }
    const auto offset = static_cast<std::size_t>(wram_bank_ - 2) * 0x1000 +
                        (address - 0xD000);
    return (*cgb_wram_)[offset];
}

void MemoryBus::write_wram(std::uint16_t address,
                           const std::uint8_t value) noexcept {
    if (address >= 0xE000) address = static_cast<std::uint16_t>(address - 0x2000);
    if (address < 0xD000 || !cgb_mode_ || wram_bank_ <= 1) {
        wram_[address - 0xC000] = value;
        return;
    }
    const auto offset = static_cast<std::size_t>(wram_bank_ - 2) * 0x1000 +
                        (address - 0xD000);
    (*cgb_wram_)[offset] = value;
}

void MemoryBus::flush_battery() { cartridge_.flush_battery(); }

const Ppu::Framebuffer& MemoryBus::framebuffer() const noexcept {
    return ppu_.framebuffer();
}

const Ppu::SgbFramebuffer& MemoryBus::sgb_framebuffer() const noexcept {
    return ppu_.sgb_framebuffer();
}

const Ppu::SgbViewportMask& MemoryBus::sgb_border_opaque_mask() const noexcept {
    return ppu_.sgb_border_opaque_mask();
}

std::uint64_t MemoryBus::debug_sgb_border_revision() const noexcept {
    return ppu_.debug_sgb_border_revision();
}

bool MemoryBus::frame_ready() const noexcept { return ppu_.frame_ready(); }

void MemoryBus::consume_frame() noexcept { ppu_.consume_frame(); }

std::vector<std::int16_t> MemoryBus::take_audio_samples() {
    auto samples = apu_.take_samples();
    if (sgb_adapter_.enabled()) sgb_host_audio_.mix_into(samples);
    return samples;
}

bool MemoryBus::submit_sgb_host_audio(
    const std::vector<std::int16_t>& stereo_samples) {
    return sgb_adapter_.enabled() && apu_.audio_enabled() &&
           sgb_host_audio_.enqueue(stereo_samples);
}

void MemoryBus::set_audio_enabled(const bool enabled) noexcept {
    apu_.set_audio_enabled(enabled);
    if (!enabled) sgb_host_audio_.clear();
}

bool MemoryBus::audio_enabled() const noexcept { return apu_.audio_enabled(); }

std::string MemoryBus::take_serial_output() {
    auto output = std::move(serial_output_);
    serial_output_.clear();
    return output;
}

SerialPort& MemoryBus::serial_port() noexcept { return serial_; }

const SerialPort& MemoryBus::serial_port() const noexcept { return serial_; }

void MemoryBus::serial_transfer_complete(void* context,
                                         const std::uint8_t transmitted,
                                         const std::uint8_t received) noexcept {
    static_cast<MemoryBus*>(context)->handle_serial_transfer(transmitted,
                                                             received);
}

void MemoryBus::handle_serial_transfer(const std::uint8_t transmitted,
                                       const std::uint8_t received) noexcept {
    auto value = received;
    if (printer_connected_) {
        try {
            value = printer_.transfer(transmitted);
        } catch (...) {
            printer_.reset();
            value = 0xFF;
        }
        serial_.write_data(value);
    } else if (!serial_.has_endpoint()) {
        serial_output_.push_back(static_cast<char>(transmitted));
    }
    io_[0x01] = value;
    io_[0x02] = static_cast<std::uint8_t>(io_[0x02] & ~0x80U);
    request_interrupt(3);
}

void MemoryBus::connect_printer(const bool connected) noexcept {
    printer_connected_ = connected;
    printer_.reset();
}

std::vector<PrinterImage> MemoryBus::take_printer_images() {
    return printer_.take_images();
}

} // namespace gameboy
