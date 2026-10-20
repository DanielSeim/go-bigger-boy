#pragma once

#include "gameboy/apu.hpp"
#include "gameboy/boot_rom.hpp"
#include "gameboy/cartridge.hpp"
#include "gameboy/hardware_model.hpp"
#include "gameboy/joypad.hpp"
#include "gameboy/ppu.hpp"
#include "gameboy/printer.hpp"
#include "gameboy/serial.hpp"
#include "gameboy/sgb_adapter.hpp"
#include "gameboy/sgb_sound.hpp"
#include "gameboy/timer.hpp"

#include <array>
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

namespace gameboy {

class SaveStateCodec;
class SaveStateBusCodec;
class Cpu;

class MemoryBus {
public:
    struct IoTraceEvent {
        std::uint64_t cycle{};
        std::uint16_t address{};
        std::uint8_t value{};
        std::uint8_t ly{};
        std::uint16_t dot{};
        std::uint8_t mode{};
    };

    explicit MemoryBus(Cartridge cartridge);
    // Reproducible undefined power-on WRAM; no OS entropy or cartridge RAM.
    void initialize_work_ram_power_on() noexcept;
    void initialize_post_boot(HardwareModel model = HardwareModel::dmg) noexcept;
    // Deterministic DMG power-on state: no post-boot register/VRAM seeding.
    // Cartridge/mapper/battery data and host serial attachment are retained.
    void initialize_dmg_power_on();
    void initialize_sgb_power_on(HardwareModel model);
    // Deterministic CGB power-on in the cartridge's selected compatibility
    // mode; no post-boot peripheral snapshot is applied.
    void initialize_cgb_power_on(HardwareModel model);
    void install_boot_rom(const DiagnosticBootRom& rom) noexcept;
    [[nodiscard]] bool boot_rom_enabled() const noexcept;

    [[nodiscard]] std::uint8_t read8(std::uint16_t address) const noexcept;
    [[nodiscard]] std::uint16_t read16(std::uint16_t address) const noexcept;
    void write8(std::uint16_t address, std::uint8_t value) noexcept;
    void write16(std::uint16_t address, std::uint16_t value) noexcept;
    void tick(unsigned cycles) noexcept;
    void set_sgb_lcd_sink(Ppu::SgbLcdSink sink, void* context) noexcept {
        ppu_.set_sgb_lcd_sink(sink, context);
    }
    void request_interrupt(unsigned index) noexcept;
    void set_button(Button button, bool pressed) noexcept;
    void set_player_button(std::uint8_t player, Button button,
                           bool pressed) noexcept;

    [[nodiscard]] const Cartridge& cartridge() const noexcept;
    [[nodiscard]] Cartridge& cartridge() noexcept;
    [[nodiscard]] bool cgb_mode() const noexcept;
    [[nodiscard]] unsigned debug_ppu_dot() const noexcept;
    [[nodiscard]] std::uint8_t debug_ppu_scanline() const noexcept { return ppu_.debug_scanline(); }
    [[nodiscard]] std::uint16_t debug_divider_counter() const noexcept {
        return timer_.debug_divider_counter();
    }
    [[nodiscard]] std::array<unsigned, 18> debug_apu_clock_state() const noexcept {
        return apu_.debug_clock_state();
    }
    [[nodiscard]] std::uint8_t debug_ppu_mode() const noexcept;
    [[nodiscard]] unsigned debug_ppu_mode3_end_dot() const noexcept;
    [[nodiscard]] std::uint8_t debug_last_ppu_requests() const noexcept {
        return last_ppu_requests_;
    }
    [[nodiscard]] bool double_speed() const noexcept;
    [[nodiscard]] bool staged_speed_switch() const noexcept { return staged_speed_switch_; }
    // Elapsed bus time in 8-MHz ticks, independent of CPU speed.
    [[nodiscard]] std::uint64_t debug_normalized_clocks() const noexcept { return normalized_clocks_; }
    struct OamDmaDiagnostics {
        bool active;
        std::uint16_t source;
        std::uint16_t bytes_copied;
        unsigned start_delay;
    };
    [[nodiscard]] OamDmaDiagnostics debug_oam_dma() const noexcept {
        return {oam_dma_active_, oam_dma_source_, oam_dma_index_, oam_dma_start_delay_};
    }
    // Read without advancing time, applying the same DMA/PPU restrictions as CPU reads.
    [[nodiscard]] std::uint8_t debug_cpu_read8(std::uint16_t address) const noexcept {
        return cpu_read8(address);
    }
    // Host-only observer for accepted CPU writes to cartridge control and LCDC.
    // Called immediately before/after the write; blocked DMA writes are excluded.
    using ControlWriteObserver = void (*)(void*, const MemoryBus&, std::uint16_t,
                                          std::uint8_t, bool before) noexcept;
    void debug_set_control_write_observer(ControlWriteObserver observer, void* context) noexcept {
        control_write_observer_ = observer; control_write_context_ = context;
    }
    [[nodiscard]] std::uint64_t debug_bus_cycles() const noexcept { return debug_bus_cycles_; }
    // Diagnostic view of the CGB APU's 1 MHz phase.  The phase advances only
    // while the CPU is in double-speed mode; normal-speed APU clocks already
    // run once per bus cycle and must not perturb this half-cycle alignment.
    [[nodiscard]] bool debug_apu_cycle_phase() const noexcept;
    void debug_enable_io_trace(bool enabled) noexcept;
    void debug_set_peripheral_batch_enabled(bool enabled) noexcept { peripheral_batch_enabled_ = enabled; }
    void debug_set_apu_channel_batch_enabled(bool enabled) noexcept {
        apu_.debug_set_channel_batch_enabled(enabled);
    }
    void debug_set_sgb_palette_cache_enabled(bool enabled) noexcept {
        ppu_.debug_set_sgb_palette_cache_enabled(enabled);
    }
    [[nodiscard]] std::vector<IoTraceEvent> debug_take_io_trace() noexcept;
    void set_dmg_palette(const DmgPalette& palette) noexcept;
    [[nodiscard]] std::uint8_t debug_read_vram(std::uint8_t bank,
                                               std::uint16_t offset) const noexcept;
    [[nodiscard]] std::uint8_t debug_read_oam(std::uint8_t offset) const noexcept;
    void debug_write_oam(std::uint8_t offset, std::uint8_t value) noexcept;
    [[nodiscard]] std::uint8_t debug_read_cgb_bg_palette(
        std::uint8_t index) const noexcept;
    [[nodiscard]] std::uint8_t debug_read_cgb_object_palette(
        std::uint8_t index) const noexcept;
    void debug_write_vram(std::uint8_t bank, std::uint16_t offset,
                          std::uint8_t value) noexcept;
    void flush_battery();
    [[nodiscard]] const Ppu::Framebuffer& framebuffer() const noexcept;
    [[nodiscard]] const Ppu::SgbFramebuffer& sgb_framebuffer() const noexcept;
    [[nodiscard]] std::uint8_t debug_sgb_source_pixel(
        unsigned x, unsigned y) const noexcept {
        return ppu_.debug_sgb_source_pixel(x, y);
    }
    [[nodiscard]] const Ppu::SgbViewportMask& sgb_border_opaque_mask() const noexcept;
    [[nodiscard]] std::uint64_t debug_sgb_border_revision() const noexcept;
    [[nodiscard]] std::uint64_t debug_sgb_sound_transfer_revision() const noexcept {
        return ppu_.debug_sgb_sound_transfer_revision();
    }
    [[nodiscard]] std::uint8_t debug_read_sgb_sound_data(
        const std::uint16_t offset) const noexcept {
        return ppu_.debug_read_sgb_sound_data(offset);
    }
    [[nodiscard]] std::array<std::uint8_t, 4> debug_sgb_sound_request() const noexcept {
        return ppu_.debug_sgb_sound_request();
    }
    [[nodiscard]] std::uint64_t debug_sgb_sound_request_revision() const noexcept {
        return ppu_.debug_sgb_sound_request_revision();
    }
    [[nodiscard]] const SgbAdapter::Diagnostics& debug_sgb_diagnostics() const noexcept {
        return sgb_adapter_.diagnostics();
    }
    [[nodiscard]] std::uint64_t debug_sgb_state_hash() const noexcept;
    [[nodiscard]] const SgbAdapter& debug_sgb_adapter() const noexcept {
        return sgb_adapter_;
    }
    [[nodiscard]] bool frame_ready() const noexcept;
    void consume_frame() noexcept;
    [[nodiscard]] std::vector<std::int16_t> take_audio_samples();
    // Accept output from a separately implemented SNES-side renderer. The
    // emulator never fabricates sound for SOUND/SOU_TRN by itself.
    [[nodiscard]] bool submit_sgb_host_audio(
        const std::vector<std::int16_t>& stereo_samples);
    void set_audio_enabled(bool enabled) noexcept;
    [[nodiscard]] bool audio_enabled() const noexcept;
    [[nodiscard]] std::string take_serial_output();
    [[nodiscard]] SerialPort& serial_port() noexcept;
    [[nodiscard]] const SerialPort& serial_port() const noexcept;
    void connect_printer(bool connected = true) noexcept;
    [[nodiscard]] std::vector<PrinterImage> take_printer_images();

private:
    friend class Cpu;
    friend class SaveStateCodec;
    friend class SaveStateBusCodec;
    friend class SgbHostStateCodec;
    friend class SgbIcdGbSource;

    [[nodiscard]] std::uint8_t cpu_read8(std::uint16_t address) const noexcept;
    void cpu_write8(std::uint16_t address, std::uint8_t value) noexcept;
    void trace_io_write(std::uint16_t address, std::uint8_t value) noexcept;
    [[nodiscard]] bool oam_dma_blocks(std::uint16_t address) const noexcept;
    [[nodiscard]] std::uint8_t read_wram(std::uint16_t address) const noexcept;
    void write_wram(std::uint16_t address, std::uint8_t value) noexcept;
    void tick_oam_dma(unsigned cycles) noexcept;
    void write_hdma_register(std::uint16_t address, std::uint8_t value) noexcept;
    void transfer_hdma_block() noexcept;
    void resume_hblank_dma() noexcept;
    void halt_hblank_dma() noexcept;
    void wake_hblank_dma() noexcept;
    void tick_gdma(unsigned clocks_8mhz) noexcept;
    // HALT inhibits new HBlank requests; already active byte transfers and
    // all ordinary peripheral clocks retain their normal progression.
    void tick_cpu_clocks(unsigned cycles, bool permit_hblank_dma) noexcept;
    [[nodiscard]] bool try_speed_switch() noexcept;
    static void serial_transfer_complete(void*, std::uint8_t,
                                         std::uint8_t) noexcept;
    void handle_serial_transfer(std::uint8_t transmitted,
                                std::uint8_t received) noexcept;
    void tick_without_timer(unsigned cycles) noexcept;

    Cartridge cartridge_;
    DiagnosticBootRom boot_rom_{};
    bool boot_rom_enabled_{};
    std::array<std::uint8_t, 0x2000> wram_{};
    std::unique_ptr<std::array<std::uint8_t, 0x6000>> cgb_wram_;
    std::array<std::uint8_t, 0x80> io_{};
    std::array<std::uint8_t, 0x7F> hram_{};
    std::uint8_t interrupt_enable_{};
    Joypad joypad_{};
    SgbAdapter sgb_adapter_{};
    Apu apu_{};
    SgbHostAudioMixer sgb_host_audio_{};
    Ppu ppu_{};
    Timer timer_{};
    SerialPort serial_{};
    std::string serial_output_{};
    GameBoyPrinter printer_{};
    bool printer_connected_{};
    unsigned serial_cycles_remaining_{};
    std::uint16_t serial_clock_{};
    std::uint16_t oam_dma_source_{};
    std::uint16_t oam_dma_index_{};
    unsigned oam_dma_cycle_{};
    bool oam_dma_active_{};
    std::uint16_t oam_dma_pending_source_{};
    unsigned oam_dma_start_delay_{};
    std::uint8_t wram_bank_{1};
    bool cgb_mode_{};
    bool cgb_hardware_{};
    bool apu_cycle_phase_{};
    std::uint16_t hdma_source_{};
    std::uint16_t hdma_destination_{0x8000};
    std::uint8_t hdma_blocks_remaining_{};
    bool hdma_active_{};
    // HALT entered outside HBlank may resume a waiting transfer once.
    // Wake-up qualifies a grant before the resumed fetch; entry during
    // HBlank has already consumed that trigger (hardware tests).
    bool hdma_resume_pending_{};
    // General DMA suspends CPU execution while ordinary peripherals advance.
    // 0=idle, 1=setup, 2=byte in flight, 3=normal-speed final alignment.
    std::uint8_t gdma_phase_{};
    std::uint8_t gdma_ticks_{}; // Remaining normalized 8-MHz ticks (1..4).
    std::uint8_t gdma_byte_{};  // Offset within the current 16-byte block.
    std::uint8_t gdma_latch_{};
    bool double_speed_{};
    bool staged_speed_switch_{}; // Derived hardware profile; not serialized.
    std::uint64_t normalized_clocks_{};
    bool speed_switch_requested_{};
    std::uint8_t last_ppu_requests_{};
    std::uint64_t debug_bus_cycles_{};
    ControlWriteObserver control_write_observer_{};
    void* control_write_context_{};
    bool debug_io_trace_enabled_{};
    bool peripheral_batch_enabled_{true}; // Derived execution choice, not serialized.
    bool timer_paused_{};
    std::vector<IoTraceEvent> debug_io_trace_{};
};

} // namespace gameboy
