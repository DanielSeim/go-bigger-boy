#pragma once
#include "gameboy/sgb_frame_input.hpp"

#include "gameboy/snes_host_cpu.hpp"

#include "gameboy/emulator.hpp"

#include <array>
#include <cstdint>
#include <deque>
#include <filesystem>
#include <memory>
#include <vector>

namespace gameboy {

// Convert SNES master clocks to GB cycles without truncating at each host
// step. SGB1 shares the SNES oscillator; SGB2 uses a dedicated oscillator.
constexpr std::uint64_t sgb_icd_target_gb_cycles(
    const std::uint64_t master_elapsed, const unsigned divider,
    const gameboy::HardwareModel model,
    const SnesVideoRegion region = SnesVideoRegion::ntsc) noexcept {
    if (model != gameboy::HardwareModel::sgb2) {
        switch (divider) {
        case 4: return master_elapsed / 4;
        case 5: return master_elapsed / 5;
        case 7: return master_elapsed / 7;
        case 9: return master_elapsed / 9;
        default: return master_elapsed / divider;
        }
    }
    // Constant denominators let each supported oscillator profile use exact
    // multiply/shift division, rather than two hardware divisions on every
    // host rendezvous. Keep quotient/remainder splitting to avoid overflow.
    const auto convert = [master_elapsed](std::uint64_t denominator) constexpr {
        constexpr auto oscillator_hz = 20'971'520ULL;
        return master_elapsed / denominator * oscillator_hz +
            master_elapsed % denominator * oscillator_hz / denominator;
    };
    const auto divided = [&](std::uint64_t master_hz) constexpr {
        switch (divider) {
        case 4: return convert(master_hz * 4);
        case 5: return convert(master_hz * 5);
        case 7: return convert(master_hz * 7);
        case 9: return convert(master_hz * 9);
        default: return convert(master_hz * divider);
        }
    };
    return region == SnesVideoRegion::pal ? divided(snes_master_hz(SnesVideoRegion::pal))
                                        : divided(snes_master_hz(SnesVideoRegion::ntsc));
}

// Live GB input for the bounded firmware host. The GB clock follows the
// selected ICD divider. LCD events are clocked at physical pixel/line edges;
// uninitialized ring-buffer reads deliberately fail closed. Read/write collision
// behavior on an initialized bank is a deterministic model, not hardware proof.
class SgbIcdGbSource : public SnesIcdSource {
public:
    void set_native_gb_input(bool enabled) noexcept {
        // Configure before release. Input policy only: both replay policies
        // use the same complete cold GB reset.
        native_gb_input_ = enabled;
    }
    [[nodiscard]] std::uint8_t diagnostic_joypad_read() noexcept { return gb_->bus().read8(0xff00); }
    [[nodiscard]] std::uint8_t diagnostic_io_read(std::uint16_t address) noexcept { return gb_->bus().read8(address); }
    using BootObserver = void (*)(void*, char, std::uint64_t, std::uint32_t, std::uint64_t) noexcept;
    void set_boot_observer(BootObserver observer, void* context = nullptr) noexcept {
        boot_observer_ = observer;
        boot_observer_context_ = context;
    }
    using PacketObserver = void (*)(void*, std::uint64_t,
                                   const std::array<std::uint8_t, 16>&) noexcept;
    void set_packet_observer(PacketObserver observer, void* context = nullptr) noexcept {
        packet_observer_ = observer;
        packet_observer_context_ = context;
    }
    using LcdObserver = Ppu::SgbLcdSink;
    // Opt-in raw LCD timing trace. Coordinates have Ppu::SgbLcdSink semantics.
    void set_lcd_observer(LcdObserver observer, void* context = nullptr) noexcept {
        lcd_observer_ = observer; lcd_observer_context_ = context;
    }
    struct LcdDiagnostics {
        unsigned physical_line, selected_bank, stream_offset, valid_banks, complete_banks, pending_events;
    };
    [[nodiscard]] LcdDiagnostics lcd_diagnostics() const noexcept {
        unsigned mask = 0, complete = 0;
        for (unsigned n = 0; n < 4; ++n) {
            if (row_valid_[n]) mask |= 1U << n;
            if (row_complete_[n]) complete |= 1U << n;
        }
        return {last_ly_, selected_row_, row_stream_offset_, mask, complete, pending_lcd_count_};
    }
    explicit SgbIcdGbSource(std::vector<std::uint8_t> rom,
                             const gameboy::DiagnosticBootRom& boot_rom,
                             gameboy::HardwareModel model,
                             SnesVideoRegion region = SnesVideoRegion::ntsc);
    explicit SgbIcdGbSource(gameboy::Cartridge cartridge,
                             const gameboy::DiagnosticBootRom& boot_rom,
                             gameboy::HardwareModel model,
                             SnesVideoRegion region = SnesVideoRegion::ntsc);
    void import_battery_ram(const std::vector<std::uint8_t>& bytes) { gb_->import_battery_ram(bytes); }
    void import_battery_save(const std::vector<std::uint8_t>& bytes) { gb_->import_battery_save(bytes); }
    void import_rtc_data(const std::vector<std::uint8_t>& bytes) { gb_->import_rtc_data(bytes); }
    void set_camera_frame(const std::uint8_t* pixels, std::size_t size) noexcept { gb_->set_camera_frame(pixels, size); }
    [[nodiscard]] const Emulator& emulator() const noexcept { return *gb_; }
    void set_live_button(Button button, bool pressed) noexcept;
    // The local cable connects directly to the SGB2's SM83. Keep the
    // cable's lifetime inside this source's lifetime and advance both peers.
    [[nodiscard]] bool connect_serial_link(SerialCable& cable, SerialPort& peer) noexcept;

    [[nodiscard]] bool read(std::uint16_t address, std::uint64_t master_clocks,
                            std::uint8_t& value) noexcept override;
    [[nodiscard]] bool write(std::uint16_t address, std::uint64_t master_clocks,
                             std::uint8_t value) noexcept override;
    void advance_to(std::uint64_t master_clocks) noexcept {
        synchronize(master_clocks);
    }
    [[nodiscard]] std::uint64_t gb_cycles() const noexcept { return gb_cycles_; }
    [[nodiscard]] std::uint64_t packets_completed() const noexcept {
        return packets_completed_;
    }
    [[nodiscard]] std::uint64_t sound_commands() const noexcept {
        return sound_commands_;
    }
    [[nodiscard]] std::uint64_t packets_delivered() const noexcept {
        return packets_delivered_;
    }
    [[nodiscard]] std::uint64_t sound_packets_delivered() const noexcept {
        return sound_packets_delivered_;
    }
    [[nodiscard]] std::uint64_t audible_sound_packets_delivered() const noexcept {
        return audible_sound_packets_delivered_;
    }
    [[nodiscard]] const std::array<std::uint8_t, 16>& first_sound_packet()
        const noexcept { return first_sound_packet_; }
    [[nodiscard]] const std::array<std::uint8_t, 16>& last_delivered_sound_packet()
        const noexcept { return last_delivered_sound_packet_; }
    [[nodiscard]] std::uint64_t transfer_commands() const noexcept {
        return transfer_commands_;
    }
    [[nodiscard]] std::uint16_t missing_address() const noexcept {
        return missing_address_;
    }
    [[nodiscard]] std::uint64_t control_writes() const noexcept {
        return control_writes_;
    }
    [[nodiscard]] std::uint8_t last_control() const noexcept {
        return last_control_;
    }
    // Synthetic diagnostic only: replace the first GB SOUND payload while
    // preserving the packet's real delivery timing and command framing.
    void set_audible_sound_substitution(bool enabled) noexcept {
        audible_sound_substitution_ = enabled;
    }
    struct InputEvent { unsigned frame{}; std::uint8_t mask{}; };
    void set_input_events(const std::vector<InputEvent>& events);
    void set_audio_enabled(bool enabled) noexcept { gb_->set_audio_enabled(enabled); }
    using AudioSink = void (*)(void*, std::uint64_t, std::int16_t, std::int16_t) noexcept;
    using AudioResetSink = void (*)(void*, std::uint64_t) noexcept;
    // Raw GB APU output, independent of the frontend's host-audio mixer.
    // Configure before release. Timestamps include the ICD reset-release clock.
    void set_audio_sink(AudioSink sink, AudioResetSink reset, void* context) noexcept;
    [[nodiscard]] std::uint64_t audio_samples_captured() const noexcept { return audio_captured_; }
    [[nodiscard]] std::uint64_t completed_frames() const noexcept {
        return completed_frames_;
    }
    [[nodiscard]] std::uint64_t input_events_applied() const noexcept {
        return input_events_applied_;
    }
    [[nodiscard]] std::uint64_t audible_sound_commands() const noexcept {
        return audible_sound_commands_;
    }
    [[nodiscard]] const std::array<std::uint8_t, 16>& first_audible_sound_packet()
        const noexcept { return first_audible_sound_packet_; }
    [[nodiscard]] std::uint64_t first_audible_frame() const noexcept {
        return first_audible_frame_;
    }

private:
    std::uint64_t next_sync_clock_{};
    bool next_sync_clock_known_{}; // Earliest CPU/LCD rendezvous; not serialized.
    friend class SgbHost;
    friend class SgbHostStateCodec;
    AudioSink audio_sink_{};
    AudioResetSink audio_reset_sink_{};
    void* audio_context_{};
    std::uint64_t audio_samples_{}, audio_captured_{}, audio_gap_cycles_{};
    struct PendingAudio {
        std::uint64_t cycle{}; // Zero when neither sample nor timestamp is pending.
        std::int16_t left{}, right{};
    } pending_audio_;
    void drain_audio(std::uint64_t target) noexcept;
    struct ClockPosition { std::uint64_t cycle, phase; };
    [[nodiscard]] ClockPosition clock_position(std::uint64_t master_clocks) const noexcept;
    [[nodiscard]] std::uint64_t master_at_cycle(std::uint64_t gb_cycle) const noexcept;
    [[nodiscard]] bool valid_clock_epoch() const noexcept;
    void synchronize(std::uint64_t master_clocks) noexcept;
    void joyp_write(std::uint8_t value) noexcept;
    void complete_packet() noexcept;
    void bind_lcd_sink() noexcept;
    struct LcdEvent {
        std::uint64_t clock{};
        std::uint8_t x{}, y{}, pixel{};
    };
    void receive_lcd_event(LcdEvent event) noexcept;
    void apply_lcd_event(const LcdEvent& event) noexcept;
    void drain_lcd_events(std::uint64_t target) noexcept;
    std::array<LcdEvent, 32> pending_lcd_{};
    unsigned pending_lcd_head_{}, pending_lcd_count_{};
    // Derived for each synchronization/CPU instruction; never serialized.
    std::uint64_t lcd_target_{}, lcd_clock_bias_{};
    LcdObserver lcd_observer_{};
    void* lcd_observer_context_{};
    void apply_input(std::uint64_t frame) noexcept;


    std::unique_ptr<gameboy::Emulator> gb_;
    gameboy::DiagnosticBootRom boot_image_{};
    std::uint64_t release_clock_{};
    // At releases this is cycle/phase zero. Live changes reanchor here.
    std::uint64_t divider_epoch_clock_{}, divider_epoch_cycle_{}, divider_phase_{};
    std::uint64_t master_snapshot_{};
    std::uint64_t gb_cycles_{};
    std::uint64_t packets_completed_{};
    std::uint64_t sound_commands_{};
    std::uint64_t packets_delivered_{};
    std::uint64_t sound_packets_delivered_{};
    std::uint64_t audible_sound_packets_delivered_{};
    std::array<std::uint8_t, 16> first_sound_packet_{};
    std::array<std::uint8_t, 16> last_delivered_sound_packet_{};
    std::array<std::uint8_t, 16> first_audible_sound_packet_{};
    std::uint64_t audible_sound_commands_{};
    std::uint64_t first_audible_frame_{};
    std::uint64_t completed_frames_{};
    std::uint64_t input_events_applied_{};
    std::vector<InputEvent> input_events_;
    std::size_t next_input_event_{};
    std::uint8_t held_buttons_{};
    SgbFrameInput frame_input_;
    void set_input_buttons(std::uint8_t mask) noexcept;
    bool native_gb_input_{};
    std::uint64_t transfer_commands_{};
    std::uint16_t missing_address_{};
    std::uint64_t control_writes_{};
    std::uint8_t last_control_{};
    unsigned divider_{5};
    gameboy::HardwareModel model_{};
    SnesVideoRegion region_;
    bool released_{};
    bool boot_reported_{};
    BootObserver boot_observer_{};
    void* boot_observer_context_{};
    PacketObserver packet_observer_{};
    void* packet_observer_context_{};
    bool pulse_armed_{true};
    bool receiving_{};
    bool packet_pending_{};
    bool audible_sound_substitution_{};
    unsigned bit_count_{};
    unsigned continuation_packets_{};
    unsigned last_ly_{};
    unsigned selected_row_{};
    unsigned row_stream_offset_{};
    std::array<std::array<std::uint8_t, 320>, 4> rows_{};
    std::array<bool, 4> row_valid_{};
    std::array<bool, 4> row_complete_{};
    std::array<std::uint8_t, 16> building_{};
    std::array<std::uint8_t, 16> latched_{};
    std::deque<std::array<std::uint8_t, 16>> queued_;
};

} // namespace gameboy
