#include "gameboy/emulator.hpp"
#include "gameboy/ppu.hpp"

#include <algorithm>
#include <array>
#include <cstdint>
#include <exception>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace {

constexpr std::uint16_t program_address = 0x0100;
int failures = 0;

void check(const bool condition, const std::string& message) {
    if (!condition) {
        std::cerr << "FAIL: " << message << '\n';
        ++failures;
    }
}

std::uint32_t state_crc32(const std::uint8_t* data,
                          const std::size_t size) noexcept {
    auto crc = UINT32_C(0xFFFFFFFF);
    for (std::size_t index = 0; index < size; ++index) {
        crc ^= data[index];
        for (unsigned bit = 0; bit < 8; ++bit) {
            crc = (crc >> 1) ^
                  ((crc & 1) != 0 ? UINT32_C(0xEDB88320) : 0);
        }
    }
    return ~crc;
}

void write_little_u32(std::vector<std::uint8_t>& bytes,
                      const std::size_t offset,
                      const std::uint32_t value) {
    for (unsigned byte = 0; byte < 4; ++byte) {
        bytes[offset + byte] =
            static_cast<std::uint8_t>(value >> (byte * 8));
    }
}

std::vector<std::uint8_t> banked_rom(const unsigned banks,
                                     const std::uint8_t type,
                                     const std::uint8_t rom_size_code,
                                     const std::uint8_t ram_size_code) {
    std::vector<std::uint8_t> rom(static_cast<std::size_t>(banks) * 0x4000);
    for (unsigned bank = 0; bank < banks; ++bank) {
        std::fill(rom.begin() + static_cast<std::size_t>(bank) * 0x4000,
                  rom.begin() + static_cast<std::size_t>(bank + 1) * 0x4000,
                  static_cast<std::uint8_t>(bank));
        rom[static_cast<std::size_t>(bank) * 0x4000 + 1] =
            static_cast<std::uint8_t>(bank >> 8);
    }
    const std::string title = "MBC1 TEST";
    for (std::size_t index = 0; index < title.size(); ++index) {
        rom[0x134 + index] = static_cast<std::uint8_t>(title[index]);
    }
    rom[0x147] = type;
    rom[0x148] = rom_size_code;
    rom[0x149] = ram_size_code;
    return rom;
}

void test_save_state_round_trip_and_validation() {
    auto rom = banked_rom(4, 0x03, 0x01, 0x03);
    const std::array<std::uint8_t, 7> program{
        0x3E, 0x42,       // LD A,42
        0xEA, 0x00, 0xC0, // LD (C000),A
        0x04,             // INC B
        0x00,             // NOP
    };
    std::copy(program.begin(), program.end(), rom.begin() + program_address);

    gameboy::Emulator emulator{gameboy::Cartridge{rom}};
    emulator.bus().write8(0x0000, 0x0A);
    emulator.bus().write8(0x6000, 1);
    emulator.bus().write8(0x4000, 2);
    emulator.bus().write8(0xA123, 0x5A);
    emulator.bus().write8(0xFF07, 0x05);
    emulator.bus().write8(0xFF06, 0x77);
    emulator.bus().write8(0xFF24, 0x77);
    emulator.bus().write8(0xFF25, 0x22);
    emulator.bus().write8(0xFF17, 0xF0);
    emulator.bus().write8(0xFF19, 0x80);
    emulator.set_button(gameboy::Button::start, true);
    static_cast<void>(emulator.step());
    static_cast<void>(emulator.step());
    emulator.bus().tick(1234);

    const auto saved = emulator.save_state();
    const auto saved_pc = emulator.cpu().registers().pc;
    const auto saved_cycles = emulator.cpu().total_cycles();
    check(saved.size() > 100000 && emulator.bus().read8(0xA123) == 0x5A,
          "save states include framebuffer, mapper RAM, and subsystem state");

    auto startup_snapshot_storage = std::make_unique<gameboy::Emulator>(
        gameboy::Cartridge{rom});
    auto& startup_snapshot = *startup_snapshot_storage;
    startup_snapshot.bus().tick(79);
    const auto startup_saved = startup_snapshot.save_state();
    startup_snapshot.bus().tick(1);
    check((startup_snapshot.bus().read8(0xFF41) & 0x03) == 3,
          "LCD startup advances after a saved boundary");
    startup_snapshot.load_state(startup_saved);
    check((startup_snapshot.bus().read8(0xFF41) & 0x03) == 0,
          "save states restore the LCD startup phase");
    startup_snapshot.bus().tick(1);
    check((startup_snapshot.bus().read8(0xFF41) & 0x03) == 3,
          "restored LCD startup resumes on the original dot");

    auto pipeline_snapshot_storage = std::make_unique<gameboy::Emulator>(
        gameboy::Cartridge{rom});
    auto& pipeline_snapshot = *pipeline_snapshot_storage;
    pipeline_snapshot.bus().tick(452 + 80);
    const auto pipeline_saved = pipeline_snapshot.save_state();
    check((pipeline_snapshot.bus().read8(0xFF41) & 0x03) == 2 &&
              pipeline_snapshot.bus().read8(0x8000) == 0xFF,
          "internal mode 3 can precede its CPU-visible STAT mode");
    pipeline_snapshot.bus().tick(1);
    pipeline_snapshot.load_state(pipeline_saved);
    check((pipeline_snapshot.bus().read8(0xFF41) & 0x03) == 2 &&
              pipeline_snapshot.bus().read8(0x8000) == 0xFF,
          "save states restore the internal STAT pipeline phase");
    pipeline_snapshot.bus().tick(1);
    check((pipeline_snapshot.bus().read8(0xFF41) & 0x03) == 3,
          "restored STAT mode becomes visible on the original dot");

    constexpr std::size_t state_header_size = 28;
    constexpr std::size_t version_two_dma_size = 7;
    constexpr std::size_t version_three_ppu_size = 6;
    constexpr std::size_t version_four_cgb_size =
        0x6000 + 0x2000 + 0x40 + 0x40 + 4 + 6 + 2;
    constexpr std::size_t version_five_ppu_size = 1;
    constexpr std::size_t version_six_state_size = 5;
    constexpr std::size_t version_seven_camera_size = 1;
    constexpr std::size_t version_eight_ppu_size = 1;
    constexpr std::size_t version_ten_window_latch_size = 4;
    constexpr std::size_t version_eleven_fetcher_size = 2;
    constexpr std::size_t version_twelve_sprite_size = 1;
    constexpr std::size_t version_thirteen_sprite_fetch_size = 8;
    constexpr std::size_t version_fourteen_sprite_deadline_size = 40;
    constexpr std::size_t version_fifteen_sprite_render_size = 48;
    constexpr std::size_t version_sixteen_audio_integrator_size = 8;
    constexpr std::size_t version_seventeen_background_history_size =
        gameboy::Ppu::screen_width * 3;
    constexpr std::size_t version_eighteen_object_deadline_size =
        gameboy::Ppu::screen_width;
    constexpr std::size_t version_nineteen_apu_size = 6;
    constexpr std::size_t version_twenty_timing_size = 3;
    constexpr std::size_t version_twenty_one_pulse_timing_size = 10;
    // Version 23 adds SGB border transfer latches and mask state after the
    // version 22 joypad/parser, palette, and attribute block. Version 24
    // appends serial transfer timing, version 25 appends the CGB SCY latch,
    // and version 26 appends transferred SGB palette/attribute memories.
    // Version 27 appends the explicit SGB PCT transfer latch. Version 28
    // appends the in-flight SGB transfer destination and countdown. Version
    // 29 appends the custom-border loading latch. Version 30 appends the
    // diagnostic boot-ROM mapping state. Version 31 appends the LCD restart
    // edge-latch state. Version 32 appends the pending late-SCX timing state.
    // Version 33 appends the early-SCX HBlank request latch. Version 34
    // appends the last PPU request mask used by the IF read race. Version 35
    // appends the SCX-specific IF race latch. Version 36 appends the pending
    // startup-SCX race latch. Version 37 appends independent SGB player input.
    // Version 38 appends the SGB LCD hold state (two bytes when inactive).
    // Strip all newer blocks when constructing
    // the legacy fixtures below, just like the earlier version deltas.
    constexpr std::size_t version_twenty_two_sgb_size = 237 + 393;
    constexpr std::size_t version_twenty_three_sgb_border_size =
        1 + 0x2000 + 0x1000;
    constexpr std::size_t version_twenty_four_serial_size = 9;
    constexpr std::size_t version_twenty_five_scy_latch_size = 3;
    constexpr std::size_t version_twenty_six_sgb_memory_size =
        2 + 0x800 * 2 + 0x2D * 90;
    constexpr std::size_t version_twenty_seven_sgb_latch_size = 1;
    constexpr std::size_t version_twenty_eight_sgb_transfer_size = 2;
    constexpr std::size_t version_twenty_nine_sgb_loading_size = 1;
    constexpr std::size_t version_thirty_boot_rom_size = 1;
    constexpr std::size_t version_thirty_one_lcd_restart_size = 1;
    constexpr std::size_t version_thirty_two_scx_timing_size = 1;
    constexpr std::size_t version_thirty_three_scx_hblank_size = 1;
    constexpr std::size_t version_thirty_four_ppu_request_size = 1;
    constexpr std::size_t version_thirty_five_scx_if_size = 1;
    constexpr std::size_t version_thirty_six_startup_scx_if_size = 1;
    constexpr std::size_t version_thirty_seven_sgb_inputs_size = 6;
    constexpr std::size_t version_thirty_eight_sgb_freeze_size = 2;
    constexpr std::size_t version_thirty_nine_sgb_sound_size = 8 + 8 + 4;
    constexpr std::size_t version_nine_fetcher_size =
        737 + version_ten_window_latch_size + version_eleven_fetcher_size +
        version_twelve_sprite_size + version_thirteen_sprite_fetch_size +
        version_fourteen_sprite_deadline_size + version_fifteen_sprite_render_size;
    // No SOU_TRN has completed in this fixture, so version 39 adds two
    // revisions and the last four-byte SOUND request to the payload.
    auto version_forty = saved;
    version_forty.resize(version_forty.size() - 45); // Version 49 recognition, version 48 opportunity, version 45 GDMA, version 44 transition/clock, version 43 mapper marker, version 42 splash metadata.
    auto version_forty_one = version_forty;
    version_forty_one[8] = 41;
    const auto v41_size = static_cast<std::uint32_t>(version_forty_one.size() - state_header_size);
    write_little_u32(version_forty_one, 20, v41_size);
    write_little_u32(version_forty_one, 24,
                    state_crc32(version_forty_one.data() + state_header_size, v41_size));
    gameboy::Emulator v41_loader{gameboy::Cartridge{rom}};
    v41_loader.load_state(version_forty_one);
    check(v41_loader.cpu().total_cycles() == saved_cycles && !v41_loader.startup_animation_active(),
          "version 41 restores without startup presentation metadata");
    version_forty.pop_back(); // Version 41 appends the STAT acknowledgment phase.
    version_forty[8] = 40;
    const auto v40_payload_size = static_cast<std::uint32_t>(
        version_forty.size() - state_header_size);
    write_little_u32(version_forty, 20, v40_payload_size);
    write_little_u32(version_forty, 24,
                    state_crc32(version_forty.data() + state_header_size,
                                v40_payload_size));
    gameboy::Emulator v40_loader{gameboy::Cartridge{rom}};
    v40_loader.load_state(version_forty);
    check(v40_loader.cpu().registers().pc == saved_pc &&
              v40_loader.cpu().total_cycles() == saved_cycles,
          "version 40 states load without a STAT acknowledgment phase");
    auto version_thirty_eight = version_forty;
    version_thirty_eight.resize(version_thirty_eight.size() -
                               version_thirty_nine_sgb_sound_size);
    version_thirty_eight[8] = 38;
    const auto v38_payload_size = static_cast<std::uint32_t>(
        version_thirty_eight.size() - state_header_size);
    write_little_u32(version_thirty_eight, 20, v38_payload_size);
    write_little_u32(version_thirty_eight, 24,
                     state_crc32(version_thirty_eight.data() + state_header_size,
                                 v38_payload_size));
    gameboy::Emulator v38_loader{gameboy::Cartridge{rom}};
    v38_loader.load_state(version_thirty_eight);
    check(v38_loader.cpu().registers().pc == saved_pc &&
              v38_loader.cpu().total_cycles() == saved_cycles,
          "version 38 states load without an SGB sound transfer");
    auto version_thirty_seven = version_thirty_eight;
    version_thirty_seven.resize(version_thirty_seven.size() -
                                version_thirty_eight_sgb_freeze_size);
    version_thirty_seven[8] = 37;
    const auto v37_payload_size = static_cast<std::uint32_t>(
        version_thirty_seven.size() - state_header_size);
    write_little_u32(version_thirty_seven, 20, v37_payload_size);
    write_little_u32(version_thirty_seven, 24,
                     state_crc32(version_thirty_seven.data() + state_header_size,
                                 v37_payload_size));
    gameboy::Emulator v37_loader{gameboy::Cartridge{rom}};
    v37_loader.load_state(version_thirty_seven);
    check(v37_loader.cpu().registers().pc == saved_pc &&
              v37_loader.cpu().total_cycles() == saved_cycles,
          "version 37 states load without an SGB LCD hold");
    auto version_thirty_six = version_thirty_eight;
    version_thirty_six.resize(version_thirty_six.size() -
                              version_thirty_eight_sgb_freeze_size -
                              version_thirty_seven_sgb_inputs_size);
    version_thirty_six[8] = 36;
    const auto v36_payload_size = static_cast<std::uint32_t>(
        version_thirty_six.size() - state_header_size);
    write_little_u32(version_thirty_six, 20, v36_payload_size);
    write_little_u32(version_thirty_six, 24,
                     state_crc32(version_thirty_six.data() + state_header_size,
                                 v36_payload_size));
    gameboy::Emulator v36_loader{gameboy::Cartridge{rom}};
    v36_loader.load_state(version_thirty_six);
    check(v36_loader.cpu().registers().pc == saved_pc &&
              v36_loader.cpu().total_cycles() == saved_cycles,
          "version 36 states load without independent SGB player input");
    auto legacy_saved = version_thirty_eight;
    legacy_saved.resize(legacy_saved.size() -
                        version_thirty_eight_sgb_freeze_size -
                        version_thirty_seven_sgb_inputs_size -
                        version_thirty_six_startup_scx_if_size -
                        version_thirty_five_scx_if_size -
                        version_thirty_four_ppu_request_size -
                        version_thirty_three_scx_hblank_size -
                        version_thirty_two_scx_timing_size -
                        version_thirty_one_lcd_restart_size -
                        version_thirty_boot_rom_size -
                        version_twenty_nine_sgb_loading_size -
                        version_twenty_eight_sgb_transfer_size -
                        version_twenty_seven_sgb_latch_size -
                        version_twenty_six_sgb_memory_size -
                        version_twenty_five_scy_latch_size -
                        version_twenty_four_serial_size -
                        version_twenty_three_sgb_border_size -
                        version_twenty_two_sgb_size -
                        version_twenty_one_pulse_timing_size -
                        version_twenty_timing_size -
                        version_nineteen_apu_size -
                        version_eighteen_object_deadline_size -
                        version_seventeen_background_history_size -
                        version_sixteen_audio_integrator_size);
    auto version_one = legacy_saved;
    version_one.resize(version_one.size() - version_two_dma_size -
                       version_three_ppu_size - version_four_cgb_size -
                       version_five_ppu_size - version_six_state_size -
                       version_seven_camera_size - version_eight_ppu_size -
                       version_nine_fetcher_size);
    version_one[8] = 1;
    const auto old_payload_size = static_cast<std::uint32_t>(
        version_one.size() - state_header_size);
    write_little_u32(version_one, 20, old_payload_size);
    write_little_u32(
        version_one, 24,
        state_crc32(version_one.data() + state_header_size, old_payload_size));
    gameboy::Emulator old_state_loader{gameboy::Cartridge{rom}};
    old_state_loader.load_state(version_one);
    check(old_state_loader.cpu().registers().pc == saved_pc &&
              old_state_loader.cpu().total_cycles() == saved_cycles &&
              old_state_loader.bus().read8(0xA123) == 0x5A,
          "version 1 save states remain loadable after adding DMA state");

    auto version_two = legacy_saved;
    version_two.resize(version_two.size() - version_three_ppu_size -
                       version_four_cgb_size - version_five_ppu_size -
                       version_six_state_size - version_seven_camera_size -
                       version_eight_ppu_size - version_nine_fetcher_size);
    version_two[8] = 2;
    const auto version_two_payload_size = static_cast<std::uint32_t>(
        version_two.size() - state_header_size);
    write_little_u32(version_two, 20, version_two_payload_size);
    write_little_u32(
        version_two, 24,
        state_crc32(version_two.data() + state_header_size,
                    version_two_payload_size));
    gameboy::Emulator version_two_loader{gameboy::Cartridge{rom}};
    version_two_loader.load_state(version_two);
    check(version_two_loader.cpu().registers().pc == saved_pc &&
              version_two_loader.cpu().total_cycles() == saved_cycles &&
              version_two_loader.bus().read8(0xA123) == 0x5A,
          "version 2 save states remain loadable after adding PPU timing state");

    auto version_three = legacy_saved;
    version_three.resize(version_three.size() - version_four_cgb_size -
                         version_five_ppu_size - version_six_state_size -
                         version_seven_camera_size - version_eight_ppu_size -
                         version_nine_fetcher_size);
    version_three[8] = 3;
    const auto version_three_payload_size = static_cast<std::uint32_t>(
        version_three.size() - state_header_size);
    write_little_u32(version_three, 20, version_three_payload_size);
    write_little_u32(
        version_three, 24,
        state_crc32(version_three.data() + state_header_size,
                    version_three_payload_size));
    gameboy::Emulator version_three_loader{gameboy::Cartridge{rom}};
    version_three_loader.load_state(version_three);
    check(version_three_loader.cpu().registers().pc == saved_pc &&
              version_three_loader.cpu().total_cycles() == saved_cycles &&
              version_three_loader.bus().read8(0xA123) == 0x5A,
          "version 3 save states remain loadable after adding CGB state");

    auto version_four = legacy_saved;
    version_four.erase(version_four.end() - version_four_cgb_size -
                           version_five_ppu_size - version_six_state_size -
                           version_seven_camera_size - version_eight_ppu_size -
                           version_nine_fetcher_size,
                       version_four.end() - version_four_cgb_size -
                           version_seven_camera_size - version_eight_ppu_size -
                           version_nine_fetcher_size);
    version_four.resize(version_four.size() - version_seven_camera_size -
                        version_eight_ppu_size - version_nine_fetcher_size);
    version_four[8] = 4;
    const auto version_four_payload_size = static_cast<std::uint32_t>(
        version_four.size() - state_header_size);
    write_little_u32(version_four, 20, version_four_payload_size);
    write_little_u32(
        version_four, 24,
        state_crc32(version_four.data() + state_header_size,
                    version_four_payload_size));
    gameboy::Emulator version_four_loader{gameboy::Cartridge{rom}};
    version_four_loader.load_state(version_four);
    check(version_four_loader.cpu().registers().pc == saved_pc &&
              version_four_loader.cpu().total_cycles() == saved_cycles &&
              version_four_loader.bus().read8(0xA123) == 0x5A,
          "version 4 save states remain loadable after adding PPU coincidence state");

    auto version_five = legacy_saved;
    version_five.erase(version_five.end() - version_four_cgb_size -
                           version_six_state_size - version_seven_camera_size -
                           version_eight_ppu_size - version_nine_fetcher_size,
                       version_five.end() - version_four_cgb_size -
                           version_seven_camera_size - version_eight_ppu_size -
                           version_nine_fetcher_size);
    version_five.resize(version_five.size() - version_seven_camera_size -
                        version_eight_ppu_size - version_nine_fetcher_size);
    version_five[8] = 5;
    const auto version_five_payload_size = static_cast<std::uint32_t>(
        version_five.size() - state_header_size);
    write_little_u32(version_five, 20, version_five_payload_size);
    write_little_u32(
        version_five, 24,
        state_crc32(version_five.data() + state_header_size,
                    version_five_payload_size));
    auto version_five_loader_storage = std::make_unique<gameboy::Emulator>(
        gameboy::Cartridge{rom});
    auto& version_five_loader = *version_five_loader_storage;
    version_five_loader.load_state(version_five);
    check(version_five_loader.cpu().registers().pc == saved_pc &&
              version_five_loader.cpu().total_cycles() == saved_cycles &&
              version_five_loader.bus().read8(0xA123) == 0x5A,
          "version 5 save states remain loadable after adding PPU startup state");

    auto version_six = legacy_saved;
    version_six.resize(version_six.size() - version_seven_camera_size -
                       version_eight_ppu_size - version_nine_fetcher_size);
    version_six[8] = 6;
    const auto version_six_payload_size = static_cast<std::uint32_t>(
        version_six.size() - state_header_size);
    write_little_u32(version_six, 20, version_six_payload_size);
    write_little_u32(
        version_six, 24,
        state_crc32(version_six.data() + state_header_size,
                    version_six_payload_size));
    gameboy::Emulator version_six_loader{gameboy::Cartridge{rom}};
    version_six_loader.load_state(version_six);
    check(version_six_loader.cpu().registers().pc == saved_pc &&
              version_six_loader.cpu().total_cycles() == saved_cycles &&
              version_six_loader.bus().read8(0xA123) == 0x5A,
          "version 6 save states remain loadable after adding camera state");

    auto version_seven = legacy_saved;
    version_seven.resize(version_seven.size() - version_eight_ppu_size -
                         version_nine_fetcher_size);
    version_seven[8] = 7;
    const auto version_seven_payload_size = static_cast<std::uint32_t>(
        version_seven.size() - state_header_size);
    write_little_u32(version_seven, 20, version_seven_payload_size);
    write_little_u32(
        version_seven, 24,
        state_crc32(version_seven.data() + state_header_size,
                    version_seven_payload_size));
    gameboy::Emulator version_seven_loader{gameboy::Cartridge{rom}};
    version_seven_loader.load_state(version_seven);
    check(version_seven_loader.cpu().registers().pc == saved_pc &&
              version_seven_loader.cpu().total_cycles() == saved_cycles &&
              version_seven_loader.bus().read8(0xA123) == 0x5A,
          "version 7 save states remain loadable after adding PPU dot state");

    auto version_eight = legacy_saved;
    version_eight.resize(version_eight.size() - version_nine_fetcher_size);
    version_eight[8] = 8;
    const auto version_eight_payload_size = static_cast<std::uint32_t>(
        version_eight.size() - state_header_size);
    write_little_u32(version_eight, 20, version_eight_payload_size);
    write_little_u32(
        version_eight, 24,
        state_crc32(version_eight.data() + state_header_size,
                    version_eight_payload_size));
    gameboy::Emulator version_eight_loader{gameboy::Cartridge{rom}};
    version_eight_loader.load_state(version_eight);
    check(version_eight_loader.cpu().registers().pc == saved_pc &&
              version_eight_loader.cpu().total_cycles() == saved_cycles &&
              version_eight_loader.bus().read8(0xA123) == 0x5A,
          "version 8 save states remain loadable after adding PPU fetcher state");

    auto version_nine = legacy_saved;
    version_nine.resize(version_nine.size() - version_ten_window_latch_size -
                        version_eleven_fetcher_size -
                        version_twelve_sprite_size -
                        version_thirteen_sprite_fetch_size -
                        version_fourteen_sprite_deadline_size -
                        version_fifteen_sprite_render_size);
    version_nine[8] = 9;
    const auto version_nine_payload_size = static_cast<std::uint32_t>(
        version_nine.size() - state_header_size);
    write_little_u32(version_nine, 20, version_nine_payload_size);
    write_little_u32(
        version_nine, 24,
        state_crc32(version_nine.data() + state_header_size,
                    version_nine_payload_size));
    auto version_nine_loader_storage = std::make_unique<gameboy::Emulator>(
        gameboy::Cartridge{rom});
    auto& version_nine_loader = *version_nine_loader_storage;
    version_nine_loader.load_state(version_nine);
    check(version_nine_loader.cpu().registers().pc == saved_pc &&
              version_nine_loader.cpu().total_cycles() == saved_cycles &&
              version_nine_loader.bus().read8(0xA123) == 0x5A,
          "version 9 save states remain loadable after adding window latches");

    auto version_ten = legacy_saved;
    version_ten.resize(version_ten.size() - version_eleven_fetcher_size -
                       version_twelve_sprite_size -
                       version_thirteen_sprite_fetch_size -
                       version_fourteen_sprite_deadline_size -
                       version_fifteen_sprite_render_size);
    version_ten[8] = 10;
    const auto version_ten_payload_size = static_cast<std::uint32_t>(
        version_ten.size() - state_header_size);
    write_little_u32(version_ten, 20, version_ten_payload_size);
    write_little_u32(
        version_ten, 24,
        state_crc32(version_ten.data() + state_header_size,
                    version_ten_payload_size));
    gameboy::Emulator version_ten_loader{gameboy::Cartridge{rom}};
    version_ten_loader.load_state(version_ten);
    check(version_ten_loader.cpu().registers().pc == saved_pc &&
              version_ten_loader.cpu().total_cycles() == saved_cycles &&
              version_ten_loader.bus().read8(0xA123) == 0x5A,
          "version 10 save states remain loadable after refining fetch startup");

    auto version_eleven = legacy_saved;
    version_eleven.resize(version_eleven.size() - version_twelve_sprite_size -
                          version_thirteen_sprite_fetch_size -
                          version_fourteen_sprite_deadline_size -
                          version_fifteen_sprite_render_size);
    version_eleven[8] = 11;
    const auto version_eleven_payload_size = static_cast<std::uint32_t>(
        version_eleven.size() - state_header_size);
    write_little_u32(version_eleven, 20, version_eleven_payload_size);
    write_little_u32(
        version_eleven, 24,
        state_crc32(version_eleven.data() + state_header_size,
                    version_eleven_payload_size));
    gameboy::Emulator version_eleven_loader{gameboy::Cartridge{rom}};
    version_eleven_loader.load_state(version_eleven);
    check(version_eleven_loader.cpu().registers().pc == saved_pc &&
              version_eleven_loader.cpu().total_cycles() == saved_cycles &&
              version_eleven_loader.bus().read8(0xA123) == 0x5A,
          "version 11 save states remain loadable after adding sprite fetch state");

    auto version_twelve = legacy_saved;
    version_twelve.resize(version_twelve.size() - version_thirteen_sprite_fetch_size -
                          version_fourteen_sprite_deadline_size -
                          version_fifteen_sprite_render_size);
    version_twelve[8] = 12;
    const auto version_twelve_payload_size = static_cast<std::uint32_t>(
        version_twelve.size() - state_header_size);
    write_little_u32(version_twelve, 20, version_twelve_payload_size);
    write_little_u32(
        version_twelve, 24,
        state_crc32(version_twelve.data() + state_header_size,
                    version_twelve_payload_size));
    gameboy::Emulator version_twelve_loader{gameboy::Cartridge{rom}};
    version_twelve_loader.load_state(version_twelve);
    check(version_twelve_loader.cpu().registers().pc == saved_pc &&
              version_twelve_loader.cpu().total_cycles() == saved_cycles &&
              version_twelve_loader.bus().read8(0xA123) == 0x5A,
          "version 12 save states remain loadable after adding pending sprite state");

    auto version_thirteen = legacy_saved;
    version_thirteen.resize(version_thirteen.size() -
                            version_fourteen_sprite_deadline_size -
                            version_fifteen_sprite_render_size);
    version_thirteen[8] = 13;
    const auto version_thirteen_payload_size = static_cast<std::uint32_t>(
        version_thirteen.size() - state_header_size);
    write_little_u32(version_thirteen, 20, version_thirteen_payload_size);
    write_little_u32(
        version_thirteen, 24,
        state_crc32(version_thirteen.data() + state_header_size,
                    version_thirteen_payload_size));
    gameboy::Emulator version_thirteen_loader{gameboy::Cartridge{rom}};
    version_thirteen_loader.load_state(version_thirteen);
    check(version_thirteen_loader.cpu().registers().pc == saved_pc &&
              version_thirteen_loader.cpu().total_cycles() == saved_cycles &&
              version_thirteen_loader.bus().read8(0xA123) == 0x5A,
          "version 13 save states remain loadable after adding per-sprite deadlines");

    auto version_fourteen = legacy_saved;
    version_fourteen.resize(version_fourteen.size() -
                            version_fifteen_sprite_render_size);
    version_fourteen[8] = 14;
    const auto version_fourteen_payload_size = static_cast<std::uint32_t>(
        version_fourteen.size() - state_header_size);
    write_little_u32(version_fourteen, 20, version_fourteen_payload_size);
    write_little_u32(
        version_fourteen, 24,
        state_crc32(version_fourteen.data() + state_header_size,
                    version_fourteen_payload_size));
    gameboy::Emulator version_fourteen_loader{gameboy::Cartridge{rom}};
    version_fourteen_loader.load_state(version_fourteen);
    check(version_fourteen_loader.cpu().registers().pc == saved_pc &&
              version_fourteen_loader.cpu().total_cycles() == saved_cycles &&
              version_fourteen_loader.bus().read8(0xA123) == 0x5A,
          "version 14 save states remain loadable after adding rendered sprite state");

    emulator.bus().write8(0xA123, 0x99);
    emulator.bus().write8(0xC000, 0x11);
    emulator.set_button(gameboy::Button::start, false);
    static_cast<void>(emulator.step());
    emulator.bus().tick(4096);
    emulator.load_state(saved);
    check(emulator.cpu().registers().pc == saved_pc &&
              emulator.cpu().total_cycles() == saved_cycles &&
              emulator.bus().read8(0xC000) == 0x42 &&
              emulator.bus().read8(0xA123) == 0x5A,
          "loading a save state restores CPU, memory, and mapper state");
    check(emulator.save_state() == saved,
          "save-state serialization round trips byte for byte");

    gameboy::Emulator replay{gameboy::Cartridge{rom}};
    replay.load_state(saved);
    for (unsigned instruction = 0; instruction < 64; ++instruction) {
        static_cast<void>(emulator.step());
        static_cast<void>(replay.step());
    }
    check(emulator.save_state() == replay.save_state(),
          "restored emulators continue deterministically");

    auto version_twenty_three = version_thirty_eight;
    version_twenty_three.resize(version_twenty_three.size() -
                                version_thirty_eight_sgb_freeze_size -
                                version_thirty_seven_sgb_inputs_size -
                                version_thirty_six_startup_scx_if_size -
                                version_thirty_five_scx_if_size -
                                version_thirty_four_ppu_request_size -
                                version_thirty_three_scx_hblank_size -
                                version_thirty_two_scx_timing_size -
                                version_thirty_one_lcd_restart_size -
                                version_thirty_boot_rom_size -
                                version_twenty_nine_sgb_loading_size -
                                version_twenty_eight_sgb_transfer_size -
                                version_twenty_seven_sgb_latch_size -
                                version_twenty_six_sgb_memory_size -
                                version_twenty_five_scy_latch_size -
                                version_twenty_four_serial_size);
    version_twenty_three[8] = 23;
    const auto version_twenty_three_payload_size = static_cast<std::uint32_t>(
        version_twenty_three.size() - state_header_size);
    write_little_u32(version_twenty_three, 20,
                     version_twenty_three_payload_size);
    write_little_u32(
        version_twenty_three, 24,
        state_crc32(version_twenty_three.data() + state_header_size,
                    version_twenty_three_payload_size));
    gameboy::Emulator version_twenty_three_loader{gameboy::Cartridge{rom}};
    version_twenty_three_loader.load_state(version_twenty_three);
    check(version_twenty_three_loader.cpu().registers().pc == saved_pc &&
              version_twenty_three_loader.cpu().total_cycles() == saved_cycles,
          "version 23 save states remain loadable after appending serial timing");

    const auto unchanged = emulator.save_state();
    auto corrupted = saved;
    corrupted.back() ^= 0x80;
    auto rejected_corruption = false;
    try {
        emulator.load_state(corrupted);
    } catch (const gameboy::SaveStateError&) {
        rejected_corruption = true;
    }
    check(rejected_corruption && emulator.save_state() == unchanged,
          "corrupt save states are rejected without changing emulator state");

    auto truncated = saved;
    truncated.resize(truncated.size() - 1);
    auto rejected_truncation = false;
    try {
        emulator.load_state(truncated);
    } catch (const gameboy::SaveStateError&) {
        rejected_truncation = true;
    }
    check(rejected_truncation && emulator.save_state() == unchanged,
          "truncated save states are rejected without changing emulator state");

    auto version_sixteen = version_thirty_eight;
    version_sixteen.resize(version_sixteen.size() -
                           version_thirty_eight_sgb_freeze_size -
                           version_thirty_seven_sgb_inputs_size -
                           version_thirty_six_startup_scx_if_size -
                           version_thirty_five_scx_if_size -
                           version_thirty_four_ppu_request_size -
                           version_thirty_three_scx_hblank_size -
                           version_thirty_two_scx_timing_size -
                           version_thirty_one_lcd_restart_size -
                           version_thirty_boot_rom_size -
                           version_twenty_nine_sgb_loading_size -
                           version_twenty_eight_sgb_transfer_size -
                           version_twenty_seven_sgb_latch_size -
                           version_twenty_six_sgb_memory_size -
                           version_twenty_five_scy_latch_size -
                           version_twenty_four_serial_size -
                           version_twenty_three_sgb_border_size -
                           version_twenty_two_sgb_size -
                           version_twenty_one_pulse_timing_size -
                           version_twenty_timing_size -
                           version_nineteen_apu_size -
                           version_eighteen_object_deadline_size -
                           version_seventeen_background_history_size);
    version_sixteen[8] = 16;
    const auto version_sixteen_payload_size = static_cast<std::uint32_t>(
        version_sixteen.size() - state_header_size);
    write_little_u32(version_sixteen, 20, version_sixteen_payload_size);
    write_little_u32(
        version_sixteen, 24,
        state_crc32(version_sixteen.data() + state_header_size,
                    version_sixteen_payload_size));
    gameboy::Emulator version_sixteen_loader{gameboy::Cartridge{rom}};
    version_sixteen_loader.load_state(version_sixteen);
    check(version_sixteen_loader.cpu().registers().pc == saved_pc &&
              version_sixteen_loader.cpu().total_cycles() == saved_cycles &&
              version_sixteen_loader.bus().read8(0xA123) == 0x5A,
          "version 16 save states remain loadable after adding PPU background history");

    auto version_seventeen = version_thirty_eight;
    version_seventeen.resize(version_seventeen.size() -
                             version_thirty_eight_sgb_freeze_size -
                             version_thirty_seven_sgb_inputs_size -
                             version_thirty_six_startup_scx_if_size -
                             version_thirty_five_scx_if_size -
                             version_thirty_four_ppu_request_size -
                             version_thirty_three_scx_hblank_size -
                             version_thirty_two_scx_timing_size -
                             version_thirty_one_lcd_restart_size -
                             version_thirty_boot_rom_size -
                             version_twenty_nine_sgb_loading_size -
                             version_twenty_eight_sgb_transfer_size -
                             version_twenty_seven_sgb_latch_size -
                             version_twenty_six_sgb_memory_size -
                             version_twenty_five_scy_latch_size -
                             version_twenty_four_serial_size -
                             version_twenty_three_sgb_border_size -
                             version_twenty_two_sgb_size -
                             version_twenty_one_pulse_timing_size -
                             version_twenty_timing_size -
                             version_nineteen_apu_size -
                             version_eighteen_object_deadline_size);
    version_seventeen[8] = 17;
    const auto version_seventeen_payload_size = static_cast<std::uint32_t>(
        version_seventeen.size() - state_header_size);
    write_little_u32(version_seventeen, 20, version_seventeen_payload_size);
    write_little_u32(
        version_seventeen, 24,
        state_crc32(version_seventeen.data() + state_header_size,
                    version_seventeen_payload_size));
    gameboy::Emulator version_seventeen_loader{gameboy::Cartridge{rom}};
    version_seventeen_loader.load_state(version_seventeen);
    check(version_seventeen_loader.cpu().registers().pc == saved_pc &&
              version_seventeen_loader.cpu().total_cycles() == saved_cycles &&
              version_seventeen_loader.bus().read8(0xA123) == 0x5A,
          "version 17 save states remain loadable after adding object deadlines");

    auto future_version = saved;
    write_little_u32(future_version, 8, UINT32_C(0xFFFFFFFF));
    auto rejected_version = false;
    try {
        emulator.load_state(future_version);
    } catch (const gameboy::SaveStateError&) {
        rejected_version = true;
    }
    check(rejected_version && emulator.save_state() == unchanged,
          "unknown save-state versions are rejected without changing emulator state");

    auto other_rom = rom;
    other_rom[0x0200] ^= 1;
    gameboy::Emulator other{gameboy::Cartridge{std::move(other_rom)}};
    const auto other_unchanged = other.save_state();
    auto rejected_rom = false;
    try {
        other.load_state(saved);
    } catch (const gameboy::SaveStateError&) {
        rejected_rom = true;
    }
    check(rejected_rom && other.save_state() == other_unchanged,
          "save states cannot be loaded into a different ROM");

    gameboy::Emulator rtc_emulator{
        gameboy::Cartridge{banked_rom(2, 0x10, 0x00, 0x03)}};
    rtc_emulator.bus().write8(0x0000, 0x0A);
    rtc_emulator.bus().write8(0x4000, 0x0C);
    rtc_emulator.bus().write8(0xA000, 0x40); // Halt the RTC for determinism.
    rtc_emulator.bus().write8(0x4000, 0x08);
    rtc_emulator.bus().write8(0xA000, 12);
    rtc_emulator.bus().write8(0x6000, 0);
    rtc_emulator.bus().write8(0x6000, 1);
    const auto rtc_state = rtc_emulator.save_state();
    rtc_emulator.bus().write8(0xA000, 34);
    rtc_emulator.load_state(rtc_state);
    check(rtc_emulator.bus().read8(0xA000) == 12 &&
              rtc_emulator.save_state() == rtc_state,
          "save states restore live and latched MBC3 RTC state");
}

void test_saved_pulse_enable_phase() {
    auto rom = banked_rom(2, 0, 0, 0);
    rom[0x143] = 0x80;
    for (const unsigned offset : {0U, 5U}) {
        for (unsigned phase = 0; phase < 4; ++phase) {
            gameboy::Emulator emulator{gameboy::Cartridge{rom}, gameboy::HardwareModel::cgb_e};
            auto& bus = emulator.bus();
            bus.write8(0xFF26, 0);
            bus.write8(0xFF26, 0x80);
            bus.tick(80 + phase);
            bus.write8(0xFF11 + offset, 0x80);
            bus.write8(0xFF12 + offset, 0x80);
            bus.write8(0xFF13 + offset, 0xFF);
            const auto state = emulator.save_state();
            const auto record = [&]() {
                bus.write8(0xFF14 + offset, 0x87);
                std::vector<std::uint8_t> pcm;
                for (unsigned cycle = 0; cycle < 64; ++cycle) {
                    bus.tick(1);
                    pcm.push_back(bus.read8(0xFF76));
                }
                return pcm;
            };
            const auto expected = record();
            bus.tick(3); // Disturb phase before restoring into the same machine.
            emulator.load_state(state);
            check(emulator.save_state() == state,
                  "save states retain NR52-relative pulse phase bits");
            check(record() == expected,
                  "restoring before a pulse trigger preserves subsequent PCM edges");
        }
    }
}

void test_saved_pulse_frequency_window() {
    auto rom = banked_rom(2, 0, 0, 0);
    rom[0x143] = 0x80;
    for (const unsigned offset : {0U, 5U}) {
        for (unsigned age = 0; age <= 4; ++age) {
            gameboy::Emulator emulator{gameboy::Cartridge{rom}, gameboy::HardwareModel::cgb_e};
            auto& bus = emulator.bus();
            bus.write8(0xFF26, 0);
            bus.write8(0xFF26, 0x80);
            bus.write8(0xFF11 + offset, 0);
            bus.write8(0xFF12 + offset, 0xF0);
            bus.write8(0xFF13 + offset, 0xFC);
            bus.write8(0xFF14 + offset, 0x87);
            bus.tick(104 + age);
            const auto state = emulator.save_state();
            const auto record = [&]() {
                bus.write8(0xFF14 + offset, 0);
                std::vector<std::uint8_t> pcm;
                for (unsigned i = 0; i < 100; ++i) {
                    bus.tick(1);
                    pcm.push_back(bus.read8(0xFF76));
                }
                return pcm;
            };
            const auto expected = record();
            bus.tick(3);
            emulator.load_state(state);
            check(emulator.save_state() == state,
                  "save states retain the pending frequency-write window");
            check(record() == expected,
                  "restoring around reload preserves the frequency-write collision");
            check(expected.back() == (age < 4 ? 0 : offset == 0 ? 15 : 240),
                  "restored CGB-E high-write window has the expected closing edge");
        }
    }
}

void test_saved_active_pulse_retrigger() {
    auto rom = banked_rom(2, 0, 0, 0);
    rom[0x143] = 0x80;
    for (const unsigned offset : {0U, 5U}) {
        for (const unsigned warm : {10U, 12U, 26U, 74U}) {
            gameboy::Emulator emulator{gameboy::Cartridge{rom}, gameboy::HardwareModel::cgb_e};
            auto& bus = emulator.bus();
            bus.set_audio_enabled(false);
            bus.write8(0xFF26, 0);
            bus.write8(0xFF26, 0x80);
            bus.write8(0xFF11 + offset, 0);
            bus.write8(0xFF12 + offset, 0xF0);
            bus.write8(0xFF13 + offset, 0xFC);
            bus.write8(0xFF14 + offset, 0x87);
            bus.tick(warm);
            const auto state = emulator.save_state();
            const auto record = [&]() {
                bus.write8(0xFF14 + offset, 0x87);
                std::vector<std::uint8_t> pcm;
                for (unsigned i = 0; i < 160; ++i) {
                    bus.tick(1);
                    pcm.push_back(bus.read8(0xFF76));
                }
                return pcm;
            };
            const auto expected = record();
            bus.tick(3);
            emulator.load_state(state);
            check(emulator.save_state() == state,
                  "save states retain the active pulse and NR52 clock phase");
            check(record() == expected,
                  "restoring before an active retrigger preserves subsequent PCM edges");
        }
    }
}

} // namespace

int main() {
    try {
        test_save_state_round_trip_and_validation();
        test_saved_pulse_enable_phase();
        test_saved_pulse_frequency_window();
        test_saved_active_pulse_retrigger();
    } catch (const std::exception& error) {
        std::cerr << "Unexpected exception: " << error.what() << '\n';
        return 1;
    }

    if (failures == 0) {
        std::cout << "All save-state contract tests passed\n";
    }
    return failures == 0 ? 0 : 1;
}
