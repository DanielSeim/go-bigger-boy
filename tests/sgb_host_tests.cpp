#include "gameboy/sgb_host.hpp"
#include <algorithm>
#include <fstream>
#include <iostream>
#include <iterator>
#include <limits>
#include <stdexcept>
#include <string_view>

namespace {
using Host=gameboy::SgbHost;
int failures{};
void check(bool value,const char* text) { if(!value) { std::cerr<<"FAIL: "<<text<<'\n'; ++failures; } }
gameboy::SgbHostConfig config(gameboy::HardwareModel model=gameboy::HardwareModel::sgb2) {
    gameboy::SgbHostConfig c;
    c.model=model;
    c.program_rom.resize(0x40000);
    c.program_rom[0x7fd5]=0x20; c.program_rom[0x7ffc]=4; c.program_rom[0x7ffd]=0x81;
    // Release GB, then mutate WRAM forever. No commercial code or firmware.
    const std::uint8_t snes[]{0x78,0xa9,0x81,0x8d,3,0x60,0xe6,0,0x80,0xfc};
    std::copy(std::begin(snes),std::end(snes),c.program_rom.begin()+0x104);
    c.game_rom.resize(32768); c.game_rom[0x146]=3;
    c.game_rom[0x100]=0xc3; c.game_rom[0x101]=0x50; c.game_rom[0x102]=1;
    c.game_rom[0x150]=0xc3; c.game_rom[0x151]=0x50; c.game_rom[0x152]=1;
    // Original minimal boot: LCD on, jump to our cartridge loop. No SGB packets.
    const std::uint8_t boot[]{0x3e,0x80,0xe0,0x26,0x3e,0x77,0xe0,0x24,
        0x3e,0x11,0xe0,0x25,0x3e,0x80,0xe0,0x11,0x3e,0xf3,0xe0,0x12,
        0x3e,0xc0,0xe0,0x13,0x3e,0x87,0xe0,0x14,0x3e,0x91,0xe0,0x40,0xc3,0,1};
    std::copy(std::begin(boot),std::end(boot),c.gb_boot_rom.begin());
    c.spc_ipl[0]=0x2f; c.spc_ipl[1]=0xfe;
    c.input_events={{0,0x80},{1,0},{2,0x10},{3,0}};
    return c;
}
std::vector<Host::StereoSample> drain(Host& h) {
    std::vector<Host::StereoSample> out; Host::StereoSample s;
    while(h.pop_sample(s)) out.push_back(s); return out;
}
bool equal(const std::vector<Host::StereoSample>& a,const std::vector<Host::StereoSample>& b) {
    return a.size()==b.size() && std::equal(a.begin(),a.end(),b.begin(),
        [](auto x,auto y){ return x.left==y.left && x.right==y.right; });
}
void pal_clock_domains() {
    using gameboy::SnesVideoRegion;
    constexpr std::uint64_t master_hz = 21'281'370;
    constexpr std::uint64_t field_clocks = 425'568;
    constexpr std::uint64_t first_vblank = 225 * 1364;
    gameboy::SnesHostTiming beam(SnesVideoRegion::pal);
    beam.advance(first_vblank - 1);
    check((beam.hvbjoy() & 0x80) == 0 && (beam.stat78() & 0x10),
          "PAL region bit and last active clock");
    beam.advance(1);
    check((beam.hvbjoy() & 0x80) && (beam.rdnmi() & 0x80),
          "PAL VBlank and NMI latch start on line 225");
    beam.advance(field_clocks - first_vblank);
    check(beam.line() == 0 && beam.field() && beam.frame_start_clocks() == field_clocks,
          "even PAL field is 312 lines");
    beam.advance(field_clocks - 1);
    check(beam.line() == 311 && beam.horizontal_clock() == 1363 && beam.frames() == 1,
          "odd PAL field has no short line");
    beam.advance(1);
    check(beam.line() == 0 && !beam.field() && beam.frame_start_clocks() == field_clocks * 2,
          "odd PAL field wrap");

    for (auto model : {gameboy::HardwareModel::sgb, gameboy::HardwareModel::sgb2}) {
        auto cfg = config(model);
        const auto oscillator = model == gameboy::HardwareModel::sgb2
            ? 20'971'520ULL : master_hz;
        gameboy::SgbIcdGbSource icd(cfg.game_rom, cfg.gb_boot_rom, model, SnesVideoRegion::pal);
        check(icd.write(0x6003, 0, 0x81), "release PAL guest at clock zero");
        icd.advance_to(field_clocks);
        const auto guest = field_clocks * oscillator / (master_hz * 5);
        check(icd.gb_cycles() >= guest && icd.gb_cycles() < guest + 24,
              "both ICD clock sources align with the PAL master");

        cfg.combined_audio = true;
        cfg.console_amplifier_mute = true;
        Host ntsc(cfg);
        cfg.region = SnesVideoRegion::pal;
        Host host(cfg), restored(cfg);
        const auto target = field_clocks - 80;
        (void)host.run_until(target, 100000);
        const auto clock = host.cpu().timing().clocks();
        check(host.status() == Host::Status::ready && clock >= target &&
              host.cpu().timing().line() == 311 &&
              host.apu_half_clocks() == clock * 2'048'000 / master_hz &&
              host.samples_produced() == clock * 48000 / master_hz,
              "PAL host synchronizes SPC and mixed PCM at the last scanline");
        const auto saved = host.save_state();
        const auto ntsc_before = ntsc.save_state();
        check(!ntsc.load_state(saved) && ntsc.save_state() == ntsc_before &&
              !host.load_state(ntsc_before) && host.save_state() == saved,
              "cross-region save states are rejected without changing either host");
        check(restored.load_state(saved) && restored.save_state() == saved,
              "PAL snapshot retains pending samples and scanline phase");
        for (auto* running : {&host, &restored})
            (void)running->run_until(field_clocks + 20000, 20000);
        check(host.cpu().timing().frames() == 1 && host.cpu().timing().field() &&
              host.status() == Host::Status::ready && host.save_state() == restored.save_state() &&
              equal(drain(host), drain(restored)),
              "PAL replay crosses field wrap with the same CPU state and mixed audio");
    }
}
void board_serial_link() {
    for (auto model : {gameboy::HardwareModel::sgb, gameboy::HardwareModel::sgb2}) {
        const bool has_connector = model == gameboy::HardwareModel::sgb2;
        auto cfg = config(model);
        // The Game Boy writes SB=A6 and starts an internally clocked transfer.
        const std::uint8_t game[]{0x3e,0xa6,0xe0,1,0x3e,0x81,0xe0,2,0x18,0xfe};
        std::copy(std::begin(game),std::end(game),cfg.game_rom.begin()+0x150);
        gameboy::SgbIcdGbSource source(cfg.game_rom,cfg.gb_boot_rom,model);
        gameboy::SerialPort peer;
        gameboy::SerialCable cable;
        check(source.connect_serial_link(cable,peer)==has_connector,"only SGB2 has a serial connector");
        for (std::uint64_t clock : {0ULL,40000ULL}) {
            check(source.write(0x6003,clock,0x01),"ICD resets the Game Boy");
            peer.write_data(0x39);
            peer.write_control(0x80);
            check(source.write(0x6003,clock,0x81),"ICD releases the Game Boy");
            source.advance_to(clock+40000);
            const auto& port=source.emulator().bus().serial_port();
            check(port.transfers_completed()==1 && port.last_transmitted()==0xa6,
                  "Game Boy completes one internally clocked byte after reset");
            check(port.last_received()==(has_connector ? 0x39 : 0xff),
                  "SGB2 receives peer byte and SGB1 reads disconnected pull-up");
            check((source.diagnostic_io_read(0xff0f)&8)!=0,
                  "serial completion requests the SM83 interrupt");
        }
        check(peer.transfers_completed()==(has_connector ? 2 : 0)
                  && peer.read_data()==(has_connector ? 0xa6 : 0x39),
              "only the SGB2 clocks the peer through both launches");
    }
}
void install_serial_exchange(std::vector<std::uint8_t>& rom,
                             std::uint8_t send, bool internal, bool wait_for_a = false,
                             bool lcd_off = false) {
    std::size_t entry = 0x150;
    if (wait_for_a) {
        const std::uint8_t wait[]{
            // Select the button row of JOYP. Poll A until the host is ready.
            0x3e, 0x10, 0xe0, 0x00, 0xf0, 0x00, 0xcb, 0x47, 0x20, 0xfa,
        };
        std::copy(std::begin(wait), std::end(wait), rom.begin() + entry);
        entry += sizeof(wait);
    }
    if (lcd_off) {
        // Wait for guest VBlank before disabling the LCD. The full host
        // can then stop generating long viewport DMAs while the cable is
        // in flight, so each host instruction is a viable checkpoint.
        const std::uint8_t quiet_lcd[]{
            0xf0, 0x40, 0xcb, 0x7f, 0x28, 0x08, // Skip if LCDC.7 is already clear.
            0xf0, 0x44, 0xfe, 0x90, 0x38, 0xfa, // Wait for LY >= 144.
            0xaf, 0xe0, 0x40,
            0x3e, 0x51, 0xea, 0x02, 0xc0,       // Publish that the LCD is off.
            0xf0, 0x00, 0xcb, 0x47, 0x28, 0xfa, // Wait for A to be released.
        };
        std::copy(std::begin(quiet_lcd), std::end(quiet_lcd), rom.begin() + entry);
        entry += sizeof(quiet_lcd);
    }
    const std::uint8_t game[]{
        // DI; establish a stack and clear the completion marker and IF.
        0xf3, 0x31, 0xff, 0xdf, 0xaf, 0xea, 0x00, 0xc0, 0xe0, 0x0f,
        // Enable only the serial interrupt; write SB and arm SC.
        0x3e, 0x08, 0xea, 0xff, 0xff, 0x3e, send, 0xe0, 0x01,
        0x3e, static_cast<std::uint8_t>(internal ? 0x81 : 0x80), 0xe0, 0x02,
        // EI; HALT; remain at the successor after the interrupt.
        0xfb, 0x76, 0x18, 0xfe,
    };
    const std::uint8_t handler[]{
        // Read SB into WRAM, then mark the serial vector as reached.
        0xf0, 0x01, 0xea, 0x01, 0xc0, 0x3e, 0x7e, 0xea, 0x00, 0xc0, 0xd9,
    };
    std::copy(std::begin(game), std::end(game), rom.begin() + entry);
    std::copy(std::begin(handler), std::end(handler), rom.begin() + 0x58);
    // Code changes leave the cartridge header intact. Update its global sum.
    rom[0x14e] = rom[0x14f] = 0;
    std::uint16_t sum = 0;
    for (auto byte : rom) sum = static_cast<std::uint16_t>(sum + byte);
    rom[0x14e] = static_cast<std::uint8_t>(sum >> 8);
    rom[0x14f] = static_cast<std::uint8_t>(sum);
}

void serial_irq_link_between_consoles() {
    for (bool sgb2_supplies_clock : {false, true}) {
        auto cfg = config();
        auto peer_rom = cfg.game_rom;
        install_serial_exchange(cfg.game_rom, 0xa6, sgb2_supplies_clock);
        install_serial_exchange(peer_rom, 0x39, !sgb2_supplies_clock);
        // The small host fixture normally keeps the boot map enabled. This
        // cartridge needs its own serial interrupt vector at $0058.
        const auto boot_jump = cfg.gb_boot_rom.begin() + 32;
        const std::uint8_t jump_to_handoff[]{0xc3, 0xfc, 0x00};
        std::copy(std::begin(jump_to_handoff), std::end(jump_to_handoff), boot_jump);
        const std::uint8_t handoff[]{0x3e, 0x01, 0xe0, 0x50};
        std::copy(std::begin(handoff), std::end(handoff), cfg.gb_boot_rom.begin() + 0xfc);
        gameboy::SgbIcdGbSource source(cfg.game_rom, cfg.gb_boot_rom, cfg.model);
        gameboy::Emulator peer(gameboy::Cartridge(std::move(peer_rom)), gameboy::HardwareModel::dmg);
        gameboy::SerialCable cable;
        check(source.connect_serial_link(cable, peer.bus().serial_port()),
              "SGB2 connects to a running Game Boy");
        for (std::uint64_t clock : {0ULL, 40000ULL}) {
            peer.reset();
            check(source.write(0x6003, clock, 0x01) && source.write(0x6003, clock, 0x81),
                  "linked SGB2 restarts through the ICD");
            const auto advance = [&](std::uint64_t end) {
                for (auto elapsed = peer.cpu().total_cycles() * 5; elapsed < end;
                     elapsed = peer.cpu().total_cycles() * 5) {
                    source.advance_to(clock + elapsed);
                    (void)peer.step();
                }
                source.advance_to(clock + end);
            };
            const auto& sgb_port = source.emulator().bus().serial_port();
            const auto& peer_port = peer.bus().serial_port();
            advance(6000);
            check(!source.emulator().bus().boot_rom_enabled() &&
                      sgb_port.transfer_active() && peer_port.transfer_active() &&
                      sgb_port.bits_shifted() > 0 && sgb_port.bits_shifted() == peer_port.bits_shifted() &&
                      sgb_port.internal_clock() == sgb2_supplies_clock &&
                      peer_port.internal_clock() != sgb2_supplies_clock,
                  "both cartridges wait in the same in-flight exchange with the selected clock owner");
            check(source.diagnostic_io_read(0xc000) == 0 && peer.bus().read8(0xc000) == 0,
                  "neither serial interrupt handler runs before all eight bits reach both guests");
            advance(40000);
            check(!sgb_port.transfer_active() && !peer_port.transfer_active() &&
                      source.diagnostic_io_read(0xc000) == 0x7e && peer.bus().read8(0xc000) == 0x7e &&
                      source.diagnostic_io_read(0xc001) == 0x39 && peer.bus().read8(0xc001) == 0xa6,
                  "each guest's serial interrupt handler observes the other cartridge's byte");
        }

        cable.disconnect();
        peer.reset();
        {
            Host host(cfg);
            check(host.connect_serial_link(peer.bus().serial_port()), "full SGB2 host connects");
            const auto advance = [&](std::uint64_t target) {
                while (host.cpu().timing().clocks() < target) {
                    if (!host.step()) {
                        check(false, "linked SGB2 host advances");
                        return;
                    }
                    while (peer.cpu().total_cycles() * 5 < host.cpu().timing().clocks())
                        (void)peer.step();
                }
            };
            const auto port = [&]() -> const gameboy::SerialPort& {
                return host.icd().emulator().bus().serial_port();
            };
            advance(8000);
            check(port().transfer_active() && port().bits_shifted() > 0 &&
                      port().bits_shifted() == peer.bus().serial_port().bits_shifted(),
                  "whole-host checkpoint contains a partially shifted cable byte");
            const auto host_state = host.save_state(), peer_state = peer.save_state();
            advance(40000);
            const auto last_host = host.save_state(), last_peer = peer.save_state();
            check(port().last_received() == 0x39 &&
                      peer.bus().serial_port().last_received() == 0xa6 &&
                      port().transfers_completed() == 1 &&
                      host.icd().emulator().bus().debug_cpu_read8(0xc000) == 0x7e &&
                      host.icd().emulator().bus().debug_cpu_read8(0xc001) == 0x39 &&
                      peer.bus().read8(0xc000) == 0x7e && peer.bus().read8(0xc001) == 0xa6,
                  "both guests receive the cable byte through the full host");
            peer.load_state(peer_state);
            auto invalid = host_state;
            invalid.back() ^= 1;
            check(!host.load_state(invalid) && host.save_state() == last_host &&
                      peer.save_state() == peer_state,
                  "a rejected full-host snapshot leaves both cable endpoints alone");
            check(host.load_state(host_state) && host.save_state() == host_state &&
                      peer.save_state() == peer_state,
                  "restoring the full host rebinds without changing either guest's serial state");
            advance(40000);
            check(host.save_state() == last_host && peer.save_state() == last_peer,
                  "full-host replay reproduces guest interrupts, link bytes, timing and pending PCM");
            peer.load_state(peer_state);
            check(host.load_state(host_state), "mid-byte restore before cold reset");
            host.reset();
            check(!peer.bus().serial_port().transfer_active() &&
                      peer.bus().serial_port().has_endpoint() && port().has_endpoint(),
                  "cold reset aborts the partial byte and keeps both ends attached");
            peer.reset();
            advance(40000);
            check(port().last_received() == 0x39 &&
                      peer.bus().serial_port().last_received() == 0xa6,
                  "the cable works on a new launch after cold reset");
            host.disconnect_serial_link();
            check(!port().has_endpoint() && !peer.bus().serial_port().has_endpoint(),
                  "disconnect clears both local endpoints");
            check(host.connect_serial_link(peer.bus().serial_port()),
                  "a disconnected Game Boy can reconnect to the full host");
        }
        check(!peer.bus().serial_port().has_endpoint(), "host destruction releases the Game Boy port");
    }
    Host sgb1(config(gameboy::HardwareModel::sgb));
    gameboy::SerialPort peer;
    check(!sgb1.connect_serial_link(peer) && !peer.has_endpoint(), "full SGB1 host has no connector");
}

std::vector<std::uint8_t> link_image(const std::filesystem::path& path, std::size_t size) {
    std::ifstream input(path, std::ios::binary);
    std::vector<std::uint8_t> bytes(size);
    if (!input.read(reinterpret_cast<char*>(bytes.data()), static_cast<std::streamsize>(size)) ||
        input.peek() != std::char_traits<char>::eof() || input.bad())
        throw std::runtime_error("missing or wrong-sized image " + path.string());
    return bytes;
}

void exported_serial_link(const std::filesystem::path& suite, gameboy::HardwareModel model,
                          bool guest_clocks, bool live_viewport = false, bool readback = false) {
    const bool connected = model == gameboy::HardwareModel::sgb2;
    const std::string name = connected ? "sgb2" : "sgb1";
    gameboy::SgbHostConfig cfg;
    cfg.model = model;
    cfg.program_rom = link_image(suite / (name + ".program.rom"), connected ? 0x80000 : 0x40000);
    const auto region_code = cfg.program_rom[0x7fd9];
    if (region_code != 0 && region_code != 2)
        throw std::runtime_error("expected NTSC or PAL portable program image");
    const auto region = gameboy::sgb_program_region(region_code);
    cfg.region = region;
    const auto boot = link_image(suite / (name + ".boot.rom"), cfg.gb_boot_rom.size());
    const auto ipl = link_image(suite / "spc700.rom", cfg.spc_ipl.size());
    std::copy(boot.begin(), boot.end(), cfg.gb_boot_rom.begin());
    std::copy(ipl.begin(), ipl.end(), cfg.spc_ipl.begin());
    std::vector<std::uint8_t> peer_rom;
    if (readback) {
        cfg.game_rom = link_image(suite / (guest_clocks ? "serial-readback-sgb-internal.gb"
                                                       : "serial-readback-sgb-external.gb"), 0x8000);
        peer_rom = link_image(suite / (guest_clocks ? "serial-readback-peer-external.gb"
                                                  : "serial-readback-peer-internal.gb"), 0x8000);
    } else {
        cfg.game_rom = link_image(suite / "viewport.gb", 0x8000);
        peer_rom = cfg.game_rom;
        install_serial_exchange(cfg.game_rom, 0xa6, guest_clocks, true, !live_viewport);
        install_serial_exchange(peer_rom, 0x39, !guest_clocks);
    }
    gameboy::Emulator peer(gameboy::Cartridge(std::move(peer_rom)), gameboy::HardwareModel::dmg);
    // The test observes serial and SNES PCM. Leave the unrelated DMG
    // presentation resampler out of the byte-exact peer snapshot.
    peer.set_audio_enabled(false);
    Host host(std::move(cfg));
    if (host.connect_serial_link(peer.bus().serial_port()) != connected)
        throw std::runtime_error("wrong board connector");

    const auto clock = [&] { return host.cpu().timing().clocks(); };
    const auto guest_bus = [&]() -> const gameboy::MemoryBus& { return host.icd().emulator().bus(); };
    const auto guest_port = [&]() -> const gameboy::SerialPort& { return guest_bus().serial_port(); };
    const auto& peer_port = peer.bus().serial_port();
    const auto tick = [&]() {
        if (!host.step())
            throw std::runtime_error("host stopped before the cable checkpoint");
        const auto target = gameboy::sgb_icd_target_gb_cycles(
            clock(), 5, gameboy::HardwareModel::sgb2, region);
        while (peer.cpu().total_cycles() < target)
            (void)peer.step();
        Host::StereoSample sample;
        while (host.pop_sample(sample)) {}
    };
    const auto same_snapshot = [](const auto& live, const auto& expected, const char* label) {
        const auto [left, right] = std::mismatch(live.begin(), live.end(), expected.begin(), expected.end());
        if (left == live.end() && right == expected.end()) return true;
        std::cerr << label << " differs at byte " << std::distance(live.begin(), left)
                  << " (sizes " << live.size() << '/' << expected.size() << ")\n";
        return false;
    };
    const auto boot_bound = 2ULL * gameboy::snes_master_hz(region);
    // Let firmware setup and its large initial DMA finish before arming
    // the guest. The bounded host observes snapshots at instruction edges.
    while (clock() < boot_bound && (guest_bus().boot_rom_enabled() ||
           host.icd().packets_delivered() < 6))
        tick();
    if (guest_bus().boot_rom_enabled() || host.icd().packets_delivered() != 6) {
        std::cerr << name << " clock=" << clock() << " guest_cycles=" << host.icd().gb_cycles()
                  << " boot_mapped=" << guest_bus().boot_rom_enabled()
                  << " packets=" << host.icd().packets_completed()
                  << " serial_bits=" << unsigned(guest_port().bits_shifted()) << '\n';
        throw std::runtime_error("firmware did not finish its six-packet cartridge boot");
    }
    // Wait a further 12 host fields for the startup card and first VRAM
    // publication. Stop updating peer time only at snapshot boundaries.
    const auto ready = clock() + gameboy::snes_field_lines(region) * 1364ULL * 12;
    while (clock() < ready) tick();
    const auto field = gameboy::snes_field_lines(region) * 1364ULL;
    if (readback) {
        const auto ready_bound = clock() + 8 * field;
        while (clock() < ready_bound && (guest_bus().debug_cpu_read8(0xc002) != 0x52 ||
               peer.bus().debug_cpu_read8(0xc002) != 0x52))
            tick();
        if (clock() >= ready_bound)
            throw std::runtime_error("serial readback did not show both clock labels");
        if (guest_clocks) peer.set_button(gameboy::Button::a, true);
        else host.set_button(gameboy::Button::a, true);
        const auto arm_bound = clock() + 2 * field;
        while (clock() < arm_bound && !(guest_clocks ? peer_port : guest_port()).transfer_active())
            tick();
        if (clock() >= arm_bound)
            throw std::runtime_error("external clock side did not arm before the clock owner");
        if (guest_clocks) host.set_button(gameboy::Button::a, true);
        else peer.set_button(gameboy::Button::a, true);
    } else if (live_viewport) {
        // Arm close enough to VBlank that a byte is still in flight when
        // firmware queues a viewport transfer. Snapshot after the MDMAEN
        // write, while the host is still about to service the DMA. Start
        // on line 222 so the NTSC fast path can overlap at least one
        // serial edge before it queues the transfer on line 225.
        const auto first_frame = host.cpu().timing().frames() + 2;
        while (host.cpu().timing().frames() < first_frame || host.cpu().timing().line() < 222)
            tick();
        host.set_button(gameboy::Button::a, true);
        const auto dma_bound = clock() + field;
        const auto vram_requests = host.cpu().dma_destination_count(0x18);
        while (clock() < dma_bound && host.cpu().dma_destination_count(0x18) == vram_requests)
            tick();
        if (clock() >= dma_bound || (guest_bus().debug_cpu_read8(0xff40) & 0x80) == 0)
            throw std::runtime_error("serial witness did not queue a live viewport DMA");
    } else {
        host.set_button(gameboy::Button::a, true);
        const auto lcd_bound = clock() + 3 * field;
        while (clock() < lcd_bound && guest_bus().debug_cpu_read8(0xc002) != 0x51) tick();
        if (guest_bus().debug_cpu_read8(0xc002) != 0x51 || (guest_bus().debug_cpu_read8(0xff40) & 0x80) != 0)
            throw std::runtime_error("serial witness did not disable its LCD");
        // Let any complete image already staged before LCD off finish its DMA.
        // The guest arms its serial port only when it observes the A release.
        const auto drained = clock() + 2 * field;
        while (clock() < drained) tick();
        host.set_button(gameboy::Button::a, false);
    }
    const auto serial_bound = clock() + 3 * field;
    if (!live_viewport) {
        while (clock() < serial_bound && guest_port().bits_shifted() < (connected ? 3 : 8))
            tick();
    }
    if (!connected) {
        while (clock() < serial_bound && guest_bus().debug_cpu_read8(0xc000) != 0x7e) tick();
        check(guest_bus().debug_cpu_read8(0xc000) == 0x7e &&
              guest_bus().debug_cpu_read8(0xc001) == 0xff && guest_port().transfers_completed() == 1 &&
              !peer_port.has_endpoint() && peer_port.transfer_active() &&
              peer_port.transfers_completed() == 0 && peer.bus().debug_cpu_read8(0xc000) == 0,
              "portable SGB1 IRQ reads pull-ups and leaves the peer waiting");
    } else {
        const auto bits = guest_port().bits_shifted();
        if (!guest_port().transfer_active() || !peer_port.transfer_active() ||
            bits < (live_viewport ? 1U : 3U) || bits >= 8 || peer_port.bits_shifted() != bits ||
            guest_port().internal_clock() != guest_clocks || peer_port.internal_clock() == guest_clocks ||
            guest_bus().debug_cpu_read8(0xc000) || peer.bus().debug_cpu_read8(0xc000)) {
            std::cerr << name << ' ' << (guest_clocks ? "guest-clock" : "peer-clock")
                      << " guest_bits=" << unsigned(bits)
                      << " peer_bits=" << unsigned(peer_port.bits_shifted())
                      << " guest_done=" << unsigned(guest_bus().debug_cpu_read8(0xc000))
                      << " peer_done=" << unsigned(peer.bus().debug_cpu_read8(0xc000)) << '\n';
            throw std::runtime_error("both ports must be partway through the same byte before either IRQ");
        }
        const auto first_host = host.save_state(), first_peer = peer.save_state();
        const auto end = clock() + 60'000;
        if (live_viewport) {
            const auto before = clock();
            tick();
            check(clock() - before >= 8 * 2'880 && !guest_port().transfer_active() &&
                      !peer_port.transfer_active(),
                  "the two cable ports complete during the queued half or full viewport DMA");
            std::cout << "DMA step " << before << ".." << clock() << ". ";
        }
        while (clock() < end) tick();
        check(guest_bus().debug_cpu_read8(0xc000) == 0x7e &&
              guest_bus().debug_cpu_read8(0xc001) == 0x39 && guest_port().transfers_completed() == 1 &&
              peer.bus().debug_cpu_read8(0xc000) == 0x7e &&
              peer.bus().debug_cpu_read8(0xc001) == 0xa6 && peer_port.transfers_completed() == 1,
              "portable SGB2 and DMG handlers receive one cable byte in each direction");
        const auto final_host = host.save_state(), final_peer = peer.save_state();
        peer.load_state(first_peer);
        if (!host.load_state(first_host))
            throw std::runtime_error("could not restore the exported firmware checkpoint");
        const auto host_roundtrip = same_snapshot(host.save_state(), first_host, "host immediately after restore");
        const auto peer_roundtrip = same_snapshot(peer.save_state(), first_peer, "peer immediately after restore");
        check(host_roundtrip && peer_roundtrip,
              "both serialized checkpoints round trip");
        while (clock() < end) tick();
        const auto host_replayed = same_snapshot(host.save_state(), final_host, "host after serial replay");
        const auto peer_replayed = same_snapshot(peer.save_state(), final_peer, "peer after serial replay");
        check(host_replayed && peer_replayed, "exported SGB2 replays the exchange from the mid-byte checkpoint");
        std::cout << "replayed at " << unsigned(bits) << " shifted bits. ";
    }

    if (readback) {
        // The hardware witness also updates the visible tilemap only after
        // the interrupt. Capture the literal hexadecimal digits it draws.
        const auto result_bound = clock() + 4 * field;
        while (clock() < result_bound && (guest_bus().debug_cpu_read8(0xc002) != 0x53 ||
               (connected && peer.bus().debug_cpu_read8(0xc002) != 0x53)))
            tick();
        check(clock() < result_bound, "serial readback reached its completed display");
        // Inspect the tile map directly. A CPU read at this arbitrary
        // checkpoint can be blocked by mode 3 even when the map is correct.
        const auto high = guest_bus().debug_read_vram(0, 0x1844);
        const auto low = guest_bus().debug_read_vram(0, 0x1845);
        check(high == (connected ? '3' : 'F') && low == (connected ? '9' : 'F'),
              "SGB serial readback draws the received byte");
        if (connected) {
            check(peer.bus().debug_read_vram(0, 0x1844) == 'A' && peer.bus().debug_read_vram(0, 0x1845) == '6',
                  "peer serial readback draws the received byte");
        }
        std::cout << "readback " << char(high) << char(low) << ". ";
    }
    std::cout << name << ' ' << (region_code == 0 ? "NTSC" : "PAL")
              << (guest_clocks ? " guest-clock" : " peer-clock")
              << " packets=" << host.icd().packets_delivered()
              << " guest_rx=" << unsigned(guest_port().last_received())
              << " peer_rx=" << unsigned(peer_port.last_received()) << '\n';
}

void clocked_lcd_rows() {
    struct Event {
        std::uint64_t clock; unsigned x,y; std::uint8_t pixel;
        bool operator==(const Event& b) const noexcept {
            return clock==b.clock && x==b.x && y==b.y && pixel==b.pixel;
        }
    };
    const auto observer=[](void* c,std::uint64_t clock,unsigned x,unsigned y,std::uint8_t pixel) noexcept {
        static_cast<std::vector<Event>*>(c)->push_back({clock,x,y,pixel});
    };
    for(auto model:{gameboy::HardwareModel::sgb,gameboy::HardwareModel::sgb2}) for(unsigned control=0;control<4;++control) {
        auto cfg=config(model);
        // Change tile data before bank zero is reused; distinguishes arrived
        // new pixels from retained old data and from future instruction output.
        const std::uint8_t palette_change[]{0xf0,0x44,0xfe,32,0x20,0xfa,
            0x3e,0xaa,0xea,0,0x80,0x3e,0xcc,0xea,1,0x80,0x18,0xfe};
        std::copy(std::begin(palette_change),std::end(palette_change),cfg.game_rom.begin()+0x150);
        cfg.gb_boot_rom.fill(0);
        // Original tile pattern: eight repetitions of low=55, high=33.
        const std::uint8_t boot[]{0x21,0,0x80,0x06,8,0x3e,0x55,0x22,0x3e,0x33,0x22,
            0x05,0x20,0xf7,0x3e,0xe4,0xe0,0x47,0x3e,0x91,0xe0,0x40,0xc3,0,1};
        std::copy(std::begin(boot),std::end(boot),cfg.gb_boot_rom.begin());
        gameboy::Emulator oracle(gameboy::Cartridge(cfg.game_rom),model,gameboy::BootRomMode::replacement);
        oracle.bus().install_boot_rom(cfg.gb_boot_rom);
        std::vector<Event> expected;
        oracle.bus().set_sgb_lcd_sink(observer,&expected);
        while(oracle.cpu().total_cycles()<35000) (void)oracle.step();
        auto completion=std::find_if(expected.begin(),expected.end(),[](auto e){return e.x==159 && e.y==7;});
        auto wrap=std::find_if(expected.begin(),expected.end(),[](auto e){return e.x==160 && e.y==32;});
        check(completion!=expected.end() && wrap!=expected.end(),"LCD oracle reaches row completion and bank wrap");
        if(completion==expected.end() || wrap==expected.end()) continue;
        const auto host_clock=[&](std::uint64_t cycles) {
            constexpr unsigned dividers[]{4,5,7,9};
            const auto scale=21477273ULL*dividers[control];
            return model==gameboy::HardwareModel::sgb ? cycles*dividers[control] : (cycles*scale+20971519)/20971520;
        };
        gameboy::SgbIcdGbSource source(cfg.game_rom,cfg.gb_boot_rom,model);
        std::vector<Event> actual;
        source.set_lcd_observer(observer,&actual);
        check(source.write(0x6003,0,static_cast<std::uint8_t>(0x80|control)),"clocked pixel fixture releases GB");
        source.advance_to(host_clock(completion->clock-1));
        check(std::all_of(actual.begin(),actual.end(),[&](auto e){return e.clock<completion->clock;}),
              "instruction overshoot cannot expose future LCD pixels");
        source.advance_to(host_clock(completion->clock));
        check(actual==std::vector<Event>(expected.begin(),completion+1),"clocked LCD trace agrees with standalone physical emission");
        std::uint8_t value{};
        check(source.read(0x6000,host_clock(completion->clock),value) && value==0,
              "complete first row is published during line-seven HBlank, before tile-row status changes");
        check(source.write(0x6001,host_clock(completion->clock),0),"select complete row");
        for(unsigned n=0;n<512;++n) {
            check(source.read(0x7800+(n&15),host_clock(completion->clock),value) &&
                  value==(n<320 ? ((n&1)?0x33:0x55) : 0xff),"exact planar row, register aliases and FF tail");
        }
        check(source.read(0x7800,host_clock(completion->clock),value) && value==0x55,"row stream wraps after 512 bytes");
        source.advance_to(host_clock(wrap->clock-1));
        check(source.read(0x6000,host_clock(wrap->clock-1),value) && value==0x1b,
              "status does not jump ahead across a CPU instruction's future line boundary");
        source.advance_to(host_clock(wrap->clock));
        check(source.read(0x6000,host_clock(wrap->clock),value) && value==0x20,"status changes at exact physical boundary");
        check(source.lcd_diagnostics().valid_banks==15 && source.lcd_diagnostics().complete_banks==14,
              "bank reuse retains initialized RAM but distinguishes incomplete current generation");
        check(source.write(0x6001,host_clock(wrap->clock),0) &&
              source.read(0x7800,host_clock(wrap->clock),value) && value==0x55,
              "before overwrite, a reused initialized bank retains known previous pixels");
        const auto byte_edge=std::find_if(expected.begin(),expected.end(),[](auto e){return e.x==7 && e.y==32;});
        check(byte_edge!=expected.end(),"oracle reaches first overwritten byte");
        if(byte_edge!=expected.end()) {
            std::uint8_t before=0x55;
            for(auto i=wrap;i!=byte_edge;++i) if(i->x<8 && i->y==32) {
                const auto bit=static_cast<std::uint8_t>(1U<<(7-i->x));
                before=static_cast<std::uint8_t>((before&~bit)|((i->pixel&1)?bit:0));
            }
            check(source.write(0x6001,host_clock(byte_edge->clock-1),0) &&
                  source.read(0x7800,host_clock(byte_edge->clock-1),value) && value==before,
                  "initialized bank contains only physically arrived bits, never future instruction pixels");
            check(source.write(0x6001,host_clock(byte_edge->clock),0) &&
                  source.read(0x7800,host_clock(byte_edge->clock),value) && value==0xaa,
                  "last bit of a changed tile byte becomes visible at its exact LCD clock");
            // Exercise cached deadlines with many rendezvous between physical
            // edges, including the fractional SGB2 oscillator. A queued pixel
            // must wake the bridge before the next whole GB instruction.
            gameboy::SgbIcdGbSource dense(cfg.game_rom,cfg.gb_boot_rom,model);
            std::vector<Event> dense_events;
            dense.set_lcd_observer(observer,&dense_events);
            check(dense.write(0x6003,0,static_cast<std::uint8_t>(0x80|control)),
                  "dense-rendezvous fixture releases GB");
            const auto end=host_clock(byte_edge->clock);
            for(std::uint64_t clock=1;clock<=end;++clock) dense.advance_to(clock);
            check(dense_events==std::vector<Event>(expected.begin(),byte_edge+1),
                  "every-master-clock rendezvous preserves all physical LCD edges");
            check(dense.gb_cycles()==source.gb_cycles() &&
                  dense.emulator().save_state()==source.emulator().save_state() &&
                  dense.write(0x6001,end,0) && dense.read(0x7800,end,value) && value==0xaa,
                  "dense and sparse rendezvous expose identical CPU and ring RAM state");
        }
        gameboy::SgbIcdGbSource early(cfg.game_rom,cfg.gb_boot_rom,model);
        check(early.write(0x6003,0,static_cast<std::uint8_t>(0x80|control)) && early.write(0x6001,0,0),"early-read fixture");
        check(!early.read(0x7800,host_clock(completion->clock-1),value),"row remains unavailable one GB clock before last pixel");
    }
}
void lcd_sink_batch_oracle() {
    struct Event { std::uint64_t clock; unsigned x,y; std::uint8_t pixel; };
    const auto sink=[](void* c,std::uint64_t clock,unsigned x,unsigned y,std::uint8_t pixel) noexcept {
        static_cast<std::vector<Event>*>(c)->push_back({clock,x,y,pixel});
    };
    for(unsigned fine_scroll:{0U,7U}) for(unsigned mask:{0U,1U,2U,3U}) {
        gameboy::Ppu batched, scalar;
        std::vector<Event> a,b;
        for(auto* p:{&batched,&scalar}) {
            p->set_sgb_mode(true);
            // Disable the power-on LCD before configuring FIFO delays.
            (void)p->write_register(0xff40,0);
            for(unsigned n=0;n<16;++n) p->write_vram(0x8000+n,(n&1)?0x33:0x55);
            p->write_oam(0xfe00,16); p->write_oam(0xfe01,24);
            (void)p->write_register(0xff47,0xe4);
            (void)p->write_register(0xff43,static_cast<std::uint8_t>(fine_scroll));
            (void)p->write_register(0xff4a,0); (void)p->write_register(0xff4b,6);
            std::array<std::uint8_t,112> packet{}; packet[0]=0xb9; packet[1]=mask;
            p->apply_sgb_command(packet,16);
        }
        batched.set_sgb_lcd_sink(sink,&a); scalar.set_sgb_lcd_sink(sink,&b);
        (void)batched.write_register(0xff40,0xb3,100);
        (void)scalar.write_register(0xff40,0xb3,100);
        (void)batched.tick(4000,100);
        for(unsigned n=0;n<4000;++n) (void)scalar.tick(1,100+n);
        check(!a.empty() && a.size()==b.size() && std::equal(a.begin(),a.end(),b.begin(),[](auto x,auto y){
            return x.clock==y.clock && x.x==y.x && x.y==y.y && x.pixel==y.pixel;
        }),"batched and literal LCD clocks agree with SCX/window/OBJ stalls and all SNES masks");
        check(batched.framebuffer()==scalar.framebuffer(),"LCD sink cannot change framebuffer composition");
        const auto count=a.size();
        (void)batched.write_register(0xff40,0,4100);
        (void)batched.tick(4000,4100);
        check(a.size()==count+1 && a.back().x==161 && a.back().pixel==0 && a.back().clock==4100,
              "LCD off is timestamped and emits no fictitious pixels or scanlines");
    }
}
void cold_gb_reset() {
    for (auto model : {gameboy::HardwareModel::sgb, gameboy::HardwareModel::sgb2}) {
        auto cfg=config(model);
        cfg.game_rom[0x147]=9; cfg.game_rom[0x149]=2; // RAM/battery, no mapper.
        // Deliberately dirty WRAM/HRAM, wave RAM, serial, timer, IRQs and DMA.
        // Battery RAM is persistent and must survive the ICD's CPU reset.
        const std::uint8_t poison[]{0x3e,0xa5,0xea,0,0xc0,0xea,0,0xa0,
            0xe0,0x80,0xe0,0x30,0xe0,1,0x3e,5,0xe0,7,0x3e,0x83,0xe0,2,
            0x3e,0x1f,0xe0,0xff,0xe0,0x0f,
            // Start DMA from an HRAM routine and stay there: ROM fetches
            // would consume undefined WRAM source bytes while DMA owns the bus.
            0x3e,0x3e,0xe0,0x90,0x3e,0xc0,0xe0,0x91,
            0x3e,0xe0,0xe0,0x92,0x3e,0x46,0xe0,0x93,
            0x3e,0x18,0xe0,0x94,0x3e,0xfe,0xe0,0x95,0xc3,0x90,0xff};
        std::copy(std::begin(poison),std::end(poison),cfg.game_rom.begin()+0x150);
        const auto loop=0x150+sizeof(poison);
        cfg.game_rom[loop]=0xc3; cfg.game_rom[loop+1]=static_cast<std::uint8_t>(loop);
        cfg.game_rom[loop+2]=static_cast<std::uint8_t>(loop>>8);
        const std::vector<std::uint8_t> battery(8192,0x5a);
        gameboy::Emulator oracle(gameboy::Cartridge(cfg.game_rom),model,
                                 gameboy::BootRomMode::replacement);
        oracle.bus().install_boot_rom(cfg.gb_boot_rom);
        // cold-sgb-v1 predates the synthetic DMG/CGB power-on RAM pattern.
        // It is a reproducible playback profile, not a measured SRAM image.
        bool cold_wram_zero = true;
        for (unsigned address = 0xc000; address < 0xe000; ++address)
            cold_wram_zero &= oracle.bus().read8(static_cast<std::uint16_t>(address)) == 0;
        check(cold_wram_zero, "cold SGB playback retains its zero-filled WRAM profile");
        oracle.import_battery_ram(battery);
        gameboy::SgbIcdGbSource source(cfg.game_rom,cfg.gb_boot_rom,model);
        source.import_battery_ram(battery);
        auto cold=oracle.save_state();
        check(source.emulator().save_state()==cold,"ICD construction matches complete standalone cold state");
        source.set_native_gb_input(true);
        source.set_native_gb_input(false);
        check(source.emulator().save_state()==cold,"input-policy selection cannot reset or prime peripherals");
        std::vector<std::uint64_t> samples, resets;
        struct Capture { std::vector<std::uint64_t>& samples; std::vector<std::uint64_t>& resets; } capture{samples,resets};
        source.set_audio_sink([](void* context,std::uint64_t clock,std::int16_t,std::int16_t) noexcept {
            static_cast<Capture*>(context)->samples.push_back(clock);
        },[](void* context,std::uint64_t clock) noexcept {
            static_cast<Capture*>(context)->resets.push_back(clock);
        },&capture);
        check(source.write(0x6003,100,0x81),"cold reset fixture releases custom boot");
        source.advance_to(300000);
        check(!samples.empty() && source.emulator().save_state()!=cold,"custom firmware dirties live CPU/peripherals");
        check(source.emulator().export_battery_ram()[0]==0xa5,"cartridge changed persistent RAM before reset");
        oracle.bus().write8(0xa000,0xa5);
        cold=oracle.save_state();
        check(source.write(0x6003,300000,1),"ICD asserted reset rebuilds cold peripherals");
        check(source.emulator().save_state()==cold,"ICD reset clears all serialized transient GB state and preserves battery RAM");
        check(resets==std::vector<std::uint64_t>{300000},"presentation reset callback has exact bus timestamp");
        const auto previous=samples.size();
        check(source.write(0x6003,310000,0x81),"second release retains supplied boot image");
        source.advance_to(360000);
        check(samples.size()>previous && samples[previous]>=310000 && std::is_sorted(samples.begin(),samples.end()),
              "fresh APU retains destination callback and new absolute sample epoch");
        source.set_audio_enabled(false); oracle.set_audio_enabled(false);
        check(source.write(0x6003,360000,1) && source.emulator().save_state()==oracle.save_state(),
              "cold reset preserves frontend mute policy without warm sampler state");
        const auto muted=samples.size();
        check(source.write(0x6003,370000,0x81),"muted release remains supported");
        source.advance_to(420000);
        check(samples.size()==muted,"reset cannot unmute a disabled GB audio source");
        source.set_live_button(gameboy::Button::a,true);
        oracle.set_button(gameboy::Button::a,true);
        check(source.write(0x6003,420000,1) && source.emulator().save_state()==oracle.save_state(),
              "cold ICD reset preserves held live input without inheriting peripheral state");
        source.set_live_button(gameboy::Button::a,false);
        oracle.set_button(gameboy::Button::a,false);
        check(source.emulator().save_state()==oracle.save_state(),"held live input remains releasable after reset");
    }
}
void cold_audio_oracle() {
    for (auto model : {gameboy::HardwareModel::sgb,gameboy::HardwareModel::sgb2}) {
        auto cfg=config(model);
        gameboy::SgbIcdGbSource source(cfg.game_rom,cfg.gb_boot_rom,model);
        gameboy::Emulator oracle(gameboy::Cartridge(cfg.game_rom),model,
                                 gameboy::BootRomMode::replacement);
        oracle.bus().install_boot_rom(cfg.gb_boot_rom);
        std::vector<std::int16_t> raw;
        source.set_audio_sink([](void* context,std::uint64_t,std::int16_t left,std::int16_t right) noexcept {
            auto& out=*static_cast<std::vector<std::int16_t>*>(context);
            out.push_back(left); out.push_back(right);
        },nullptr,&raw);
        check(source.write(0x6003,0,0x81),"raw cold oracle releases GB");
        source.advance_to(1000000);
        while(oracle.cpu().total_cycles()<source.gb_cycles()) {
            (void)oracle.step();
            if(oracle.frame_ready()) oracle.consume_frame();
        }
        check(raw==oracle.take_audio_samples() && !raw.empty(),
              "ICD cold raw PCM matches standalone cold execution, not a warm audio pin");
        check(source.emulator().save_state()==oracle.save_state(),
              "raw sink and standalone sample-vector paths retain identical CPU/peripheral state");
    }
}
void checksum(std::vector<std::uint8_t>& state) {
    std::uint64_t h=14695981039346656037ULL;
    for(std::size_t n=0;n<state.size()-8;++n) { h^=state[n]; h*=1099511628211ULL; }
    for(unsigned n=0;n<8;++n) state[state.size()-8+n]=static_cast<std::uint8_t>(h>>(n*8));
}
void vblank_nmi_replay() {
    auto cfg = config();
    const std::uint8_t main[]{0x78,0xa9,0x80,0x8d,0,0x42,0x80,0xfe};
    const std::uint8_t handler[]{0xee,0x20,0,0x40};
    std::copy(std::begin(main),std::end(main),cfg.program_rom.begin()+0x104);
    std::copy(std::begin(handler),std::end(handler),cfg.program_rom.begin()+0x200);
    cfg.program_rom[0x7ffa]=0; cfg.program_rom[0x7ffb]=0x82;
    Host first(cfg), restored(cfg);
    while(!first.cpu().timing().vblank_flag()) {
        if(!first.step()) { check(false,"NMI fixture reaches VBlank"); return; }
        (void)drain(first);
    }
    const auto pending=first.save_state();
    check(restored.load_state(pending),"pending NMI state loads in a fresh host");
    for(unsigned n=0;n<12;++n)
        check(first.step() && restored.step(),"both hosts execute NMI and RTI");
    check(first.cpu().debug_wram_byte(0x20)==1 &&
              first.save_state()==restored.save_state(),
          "VBlank NMI is delivered once and replay is byte exact");
}
void wait_for_interrupt_replay() {
    using gameboy::SnesVideoRegion;
    for (auto region : {SnesVideoRegion::ntsc, SnesVideoRegion::pal}) {
        for (auto model : {gameboy::HardwareModel::sgb, gameboy::HardwareModel::sgb2}) {
            for (auto interrupt : {0x80, 0x20, 0x21}) {
                const bool nmi = interrupt == 0x80;
                const bool masked = interrupt == 0x20;
                auto cfg = config(model);
                cfg.region = region;
                cfg.combined_audio = true;
                const std::uint8_t code[]{
                    0x78, 0xa9, 0x81, 0x8d, 3, 0x60, // Release the Game Boy.
                    0xa9, 3, 0x8d, 9, 0x42,         // VTIME=3.
                    0xa9, static_cast<std::uint8_t>(interrupt & 0x80 ? 0x80 : 0x20),
                    0x8d, 0, 0x42,                   // Enable the interrupt source.
                    static_cast<std::uint8_t>(interrupt == 0x21 ? 0x58 : 0xea),
                    0xcb,                            // Wait at $8115.
                    0xad, 0x11, 0x42,                // Acknowledge and read TIMEUP.
                    0x85, 0x22, 0xe6, 0x21,          // Record the resumed instruction.
                    0x80, 0xfe,
                };
                const std::uint8_t handler[]{
                    0xad, static_cast<std::uint8_t>(nmi ? 0x10 : 0x11), 0x42,
                    0x85, 0x23, 0xe6, 0x20, 0x40}; // Record and acknowledge once.
                std::copy(std::begin(code), std::end(code), cfg.program_rom.begin() + 0x104);
                std::copy(std::begin(handler), std::end(handler), cfg.program_rom.begin() + 0x200);
                const auto vector = nmi ? 0x7ffa : 0x7ffe;
                cfg.program_rom[vector] = 0;
                cfg.program_rom[vector + 1] = 0x82;
                Host live(cfg), restored(cfg);
                constexpr auto wait_pc = 0x8115;
                const auto progresses = [](Host& host, auto condition) {
                    for (unsigned budget = 0; budget < 60'000 && !condition(host); ++budget) {
                        if (!host.step()) return false;
                        (void)drain(host);
                    }
                    return condition(host);
                };
                if (!progresses(live, [](const auto& h) { return h.cpu().registers().pc == wait_pc; })) {
                    check(false, "WAI fixture reaches its waiting instruction");
                    continue;
                }
                const auto clock_before = live.cpu().timing().clocks();
                const auto steps_before = live.cpu().steps();
                if (!live.step()) {
                    check(false, "CGB cartridge may issue SNES WAI");
                    continue;
                }
                check(live.cpu().registers().pc == wait_pc + 1 &&
                          live.cpu().timing().clocks() - clock_before == 20 &&
                          live.cpu().steps() == steps_before + 1,
                      "WAI enters in three CPU cycles and leaves the successor PC");
                const auto clocks = live.cpu().timing().clocks();
                const auto spc_clocks = live.apu_half_clocks();
                const auto gb_clocks = live.icd().gb_cycles();
                const auto stack = live.cpu().registers().s;
                for (unsigned n = 0; n < 16; ++n) check(live.step(), "waiting steps advance");
                check(live.cpu().steps() == steps_before + 1 &&
                          live.cpu().registers().pc == wait_pc + 1 &&
                          live.cpu().registers().s == stack &&
                          live.cpu().timing().clocks() - clocks == 16 * 6 &&
                          live.apu_half_clocks() > spc_clocks &&
                          live.icd().gb_cycles() > gb_clocks &&
                          live.cpu().debug_wram_byte(0x21) == 0,
                      "WAI idles without fetching or retiring its successor");
                const auto waiting = live.save_state();
                check(waiting[8] == 7 && restored.load_state(waiting) && restored.save_state() == waiting,
                      "v7 retains an in-flight WAI in a fresh host");
                const auto resumed = [](const auto& h) { return h.cpu().debug_wram_byte(0x21) == 1; };
                check(progresses(live, resumed) && progresses(restored, resumed),
                      "NMI and masked or unmasked timer IRQ all release WAI");
                check(live.cpu().debug_wram_byte(0x20) == (masked ? 0 : 1) &&
                          live.cpu().debug_wram_byte(0x22) == (masked ? 0x80 : 0) &&
                          live.cpu().irq_entries() == (interrupt == 0x21 ? 1 : 0) &&
                          live.cpu().registers().s == stack &&
                          live.save_state()[8] == 6 && live.save_state() == restored.save_state(),
                      "only unmasked sources vector, and wait replay is byte exact");
                check(live.load_state(waiting), "restore wait before cold reset");
                live.reset();
                const Host cold(cfg);
                check(live.save_state() == cold.save_state(), "host reset clears WAI");
            }
        }
    }
}
void snapshots(bool combined=false, unsigned rate=48000) {
    for(auto model:{gameboy::HardwareModel::sgb,gameboy::HardwareModel::sgb2}) {
        auto cfg=config(model); cfg.combined_audio=combined; cfg.output_hz=rate;
        Host h(cfg), other(cfg);
        const auto cold=h.save_state();
        check(h.load_state(cold),"cold host restores");
        for(unsigned boundary=0;boundary<32;++boundary) {
            const auto state=h.save_state();
            for(unsigned n=0;n<37;++n) check(h.step(),"synthetic instruction supported");
            const auto pcm=drain(h);
            const auto final=h.save_state();
            check(h.load_state(state),"same-instance whole-host restore");
            for(unsigned n=0;n<37;++n) check(h.step(),"restored instruction supported");
            check(equal(pcm,drain(h)) && h.save_state()==final,"whole-host continuation byte exact");
            check(other.load_state(state),"cross-instance whole-host restore");
            for(unsigned n=0;n<37;++n) check(other.step(),"cross-instance instruction supported");
            check(equal(pcm,drain(other)) && other.save_state()==final,"destination callbacks target restored owner");
        }
        const auto live=h.save_state();
        // v6 adds a trailing false boolean to the configuration fingerprint
        // for the digital mix. Its v5 component payload is byte identical.
        auto legacy=live;
        legacy[8]=5;
        std::uint64_t identity=0;
        for(unsigned n=0;n<8;++n) identity|=std::uint64_t(legacy[9+n])<<(n*8);
        identity*=14886173955864302971ULL; // Modular inverse of the FNV-1a prime.
        for(unsigned n=0;n<8;++n) legacy[9+n]=static_cast<std::uint8_t>(identity>>(n*8));
        checksum(legacy);
        check(other.load_state(legacy) && other.save_state()==live,
              "legacy v5 restores both digital modes without an amplifier queue");
        for(auto length:{std::size_t(0),std::size_t(8),live.size()-1}) {
            auto bad=live; bad.resize(length);
            check(!h.load_state(bad) && h.save_state()==live,"truncated restore is atomic");
        }
        auto bad=live; bad[8]=255;
        check(!h.load_state(bad) && h.save_state()==live,"unknown version rejected atomically");
        bad=live; bad[8]=2; checksum(bad);
        check(!h.load_state(bad) && h.save_state()==live,"legacy host snapshot without pending LCD events is rejected atomically");
        bad=live; bad[30]^=1;
        check(!h.load_state(bad) && h.save_state()==live,"corrupt payload rejected atomically");
        bad=live; bad.push_back(0);
        check(!h.load_state(bad) && h.save_state()==live,"trailing state rejected atomically");
        // Valid outer checksum, invalid inner ring index: exercise validation,
        // not merely the accidental-corruption guard.
        bad=live;
        constexpr auto head_offset=17+Host::buffer_capacity*16;
        bad[head_offset]=0; bad[head_offset+1]=0x40;
        checksum(bad);
        check(!h.load_state(bad) && h.save_state()==live,"invalid ring index rejected atomically after parsing");
        if(combined) {
            std::array<std::uint8_t,24> marker{};
            for(unsigned n=0;n<8;++n) {
                marker[n]=static_cast<std::uint8_t>(std::uint64_t(rate)>>(n*8));
                marker[8+n]=marker[16+n]=static_cast<std::uint8_t>(std::uint64_t(16384)>>(n*8));
            }
            const auto at=std::search(live.begin(),live.end(),marker.begin(),marker.end());
            check(at!=live.end(),"combined state contains explicit rate/gain header");
            if(at!=live.end()) {
                const auto offset=static_cast<std::size_t>(at-live.begin());
                bad=live; bad[offset]^=1; checksum(bad);
                check(!h.load_state(bad) && h.save_state()==live,"inner rate disagreement rejected with valid checksum");
                bad=live;
                const auto stream_head=offset+24+gameboy::SgbAudioMixer::capacity*24;
                bad[stream_head]=0; bad[stream_head+1]=0x40; checksum(bad);
                check(!h.load_state(bad) && h.save_state()==live,"invalid source queue index rejected with valid checksum");
            }
        }
        auto wrong=cfg; wrong.spc_ipl[63]=1; Host incompatible(std::move(wrong));
        check(!incompatible.load_state(live),"firmware identity bound to state");
        h.reset(); check(h.save_state()==cold,"full reset recreates exact cold state");
    }
}
void maximum_dma(bool combined=false, bool fastest=false) {
    auto cfg=config();
    cfg.combined_audio=combined;
    if(fastest) cfg.apu_clock_hz=1099968;
    std::vector<std::uint8_t> code{0x78,0xa9,0x81,0x8d,3,0x60};
    if(fastest) code[2]=0x80; // Fastest ICD divider /4 and highest supported APU rate.
    for(unsigned ch=0;ch<8;++ch) {
        const std::uint8_t values[]{0,0x18,0,0,0x7e,0,0};
        for(unsigned off=0;off<7;++off)
            code.insert(code.end(),{0xa9,values[off],0x8d,static_cast<std::uint8_t>(ch*16+off),0x43});
    }
    const auto trigger_pc=0x8104+code.size()+5;
    code.insert(code.end(),{0xa9,0xff,0x8d,0x0b,0x42,0x18,0x80,0xfd});
    std::copy(code.begin(),code.end(),cfg.program_rom.begin()+0x104);
    Host h(cfg), scalar(cfg);
    scalar.debug_set_apu_batch_enabled(false);
    scalar.debug_set_spc_idle_tail_cache_enabled(false);
    scalar.debug_set_direct_dsp_clock_enabled(false);
    scalar.debug_set_dsp_phase_dispatch_enabled(false);
    while(h.cpu().registers().pc<trigger_pc) {
        check(h.step() && scalar.step(),"DMA setup supported");
    }
    const auto pending=h.save_state();
    const auto before=h.samples_produced();
    const auto advanced=h.step();
    if(!advanced) std::cerr<<"DMA status="<<static_cast<unsigned>(h.status())<<" address="<<h.fault().address
                          <<" opcode="<<unsigned(h.fault().opcode)<<" pc="<<h.fault().pc<<'\n';
    check(advanced,"all eight maximum PPU DMA channels complete in one reservation");
    check(scalar.step() && scalar.save_state()==h.save_state(),
          "maximum DMA batched/scalar complete state and unread PCM identical");
    const auto samples=h.samples_produced()-before;
    check(combined ? samples>9000 && samples<Host::combined_instruction_reserve :
                     samples>6000 && samples<Host::instruction_reserve,
          "maximum DMA output bounded below reserved headroom");
    const auto pcm=drain(h);
    const auto final=h.save_state();
    check(h.load_state(pending) && h.step(),"pending DMA state restores and runs once");
    check(equal(pcm,drain(h)) && h.save_state()==final,"DMA timing and PCM continuation exact");
}
void backpressure(bool combined=false) {
    auto cfg=config(); cfg.combined_audio=combined;
    Host h(cfg), ref(cfg);
    ref.debug_set_direct_dsp_clock_enabled(false);
    ref.debug_set_dsp_phase_dispatch_enabled(false);
    std::uint64_t steps{};
    while(h.step()) { ++steps; if(steps>1000000) break; }
    check(h.status()==Host::Status::buffer_full && h.pending_samples()>0,"instruction reservation applies bounded backpressure");
    const auto full=h.save_state(); const auto clock=h.cpu().timing().clocks();
    check(!h.step() && h.save_state()==full,"blocked retry repeats no host IO, GB or APU clocks");
    Host restored(cfg); restored.debug_set_direct_dsp_clock_enabled(false);
    restored.debug_set_dsp_phase_dispatch_enabled(false);
    check(restored.load_state(full),"backpressured host restores");
    check(equal(drain(h),drain(restored)),"pending host PCM survives restore");
    for(std::uint64_t n=0;n<steps;++n) { check(ref.step(),"unbuffered reference advances"); (void)drain(ref); }
    check(h.save_state()==ref.save_state(),"draining pressure preserves exact complete state");
    check(h.run_until(clock,100)==0 && h.cpu().timing().clocks()==clock,"past target never rewinds or advances");
    check(h.run_until(clock+100000,0)==0,"zero instruction budget is no-op");
    check(h.run_until(clock+100000,100)==100,"instruction budget is honored");
    check(h.cpu().timing().clocks()>clock && h.apu_half_clocks()>0,"retry advances synchronized processors");
}
void mixer() {
    using Mixer=gameboy::SgbAudioMixer; using Source=Mixer::Source;
    // Fixed source/output rings are large: keep them off Windows' 1 MiB
    // default stack, just as the host's mixer is heap-owned.
    auto a_storage=std::make_unique<Mixer>(44100), b_storage=std::make_unique<Mixer>(44100);
    auto& a=*a_storage; auto& b=*b_storage;
    check(a.push(Source::gb,0,{10000,-10000}) && a.push(Source::snes,0,{20000,-20000}),"two sources accepted");
    check(b.push(Source::gb,0,{10000,-10000}) && b.push(Source::snes,0,{20000,-20000}),"reference sources accepted");
    check(a.push(Source::gb,1000,{-10000,10000}) && b.push(Source::gb,1000,{-10000,10000}),"sample transition accepted");
    check(a.advance_to(100000),"area sampler advances");
    std::vector<Host::StereoSample> reference, partitioned; Host::StereoSample sample;
    while(a.pop_sample(sample)) reference.push_back(sample);
    for(std::uint64_t clock=0;clock<=100000;clock+=137) {
        check(b.advance_to(clock),"partitioned sampler advances");
        while(b.pop_sample(sample)) partitioned.push_back(sample);
    }
    check(b.advance_to(100000),"final partial interval advances");
    while(b.pop_sample(sample)) partitioned.push_back(sample);
    check(equal(reference,partitioned),"44.1kHz area resampling independent of producer/consumer partitions");
    check(reference.size()==100000*44100ULL/Mixer::master_hz && reference[0].left==15000 &&
          reference[0].right==-15000,"rational count and exact DC gain");
    const auto before=1000*44100ULL-2*Mixer::master_hz;
    const auto expected=(15000*before+5000*(Mixer::master_hz-before)+Mixer::master_hz/2)/Mixer::master_hz;
    check(reference[2].left==expected && reference[2].right==-static_cast<int>(expected),
          "fractional transition has analytically exact area and symmetric rounding");
    auto gate_storage = std::make_unique<Mixer>(44100,32768,32768);
    auto& gate = *gate_storage;
    check(gate.push(Source::gb, 0, {6000, -6000}) &&
              gate.push(Source::snes, 0, {9000, -9000}) &&
              gate.set_amplifier_mute(700, true) &&
              gate.push(Source::gb, 1000, {1000, -1000}) &&
              gate.set_amplifier_mute(1500, false) &&
              gate.advance_to(2200),
          "shared amplifier accepts interleaved audio and mute transitions");
    const auto fraction = [](std::uint64_t duration, std::uint64_t magnitude) -> unsigned long long {
        return (duration * magnitude + Mixer::master_hz / 2) / Mixer::master_hz;
    };
    const auto partial_on = fraction(700 * 44100ULL - Mixer::master_hz, 15000);
    const auto partial_off = fraction(4 * Mixer::master_hz - 1500 * 44100ULL, 10000);
    for (const auto level : {15000ULL, partial_on, 0ULL, partial_off}) {
        check(gate.pop_sample(sample) && sample.left == static_cast<int>(level) &&
                  sample.right == -static_cast<int>(level),
              "amplifier edges integrate over the exact fraction of each stereo output sample");
    }
    check(!a.push(Source::gb,1,{}) && !a.advance_to(1),"late source/rewind rejected");
    auto isolated_storage=std::make_unique<Mixer>(32000,32768,0); auto& isolated=*isolated_storage;
    check(isolated.push(Source::gb,0,{12345,-23456}) && isolated.push(Source::snes,0,{-32768,32767}) &&
          isolated.advance_to(1000) && isolated.pop_sample(sample) && sample.left==12345 && sample.right==-23456,
          "muted SNES contribution cannot leak into GB-only output");
    auto snes_storage=std::make_unique<Mixer>(32000,0,32768); auto& snes_only=*snes_storage;
    check(snes_only.push(Source::gb,0,{-32768,32767}) && snes_only.push(Source::snes,0,{12345,-23456}) &&
          snes_only.advance_to(1000) && snes_only.pop_sample(sample) && sample.left==12345 && sample.right==-23456,
          "muted GB contribution cannot leak into SNES-only output");
    auto clipped_storage=std::make_unique<Mixer>(48000,32768,32768); auto& clipped=*clipped_storage;
    check(clipped.push(Source::gb,0,{32767,-32768}) && clipped.push(Source::snes,0,{32767,-32768}),"unity sources accepted");
    check(clipped.advance_to(1000) && clipped.pop_sample(sample) && sample.left==32767 && sample.right==-32768 &&
          clipped.clipped_samples()==2,"wide sum saturates, never wraps");
    auto pressure_storage=std::make_unique<Mixer>(); auto& pressure=*pressure_storage;
    check(pressure.advance_to(Mixer::master_hz/4),"first quarter second fills output");
    const auto produced=pressure.samples_produced();
    check(!pressure.advance_to(Mixer::master_hz) && pressure.samples_produced()==produced,
          "output preflight has no partial side effects");
    while(pressure.pop_sample(sample)) {}
    check(pressure.advance_to(Mixer::master_hz/3),"output retry continues exact timeline");
    auto inputs_storage=std::make_unique<Mixer>(); auto& inputs=*inputs_storage;
    for(std::size_t n=0;n<Mixer::capacity;++n)
        check(inputs.push(Source::gb,1000,{1,1}),"fixed source queue fills without allocation");
    check(!inputs.push(Source::gb,1001,{2,2}) && inputs.advance_to(1000) &&
          inputs.push(Source::gb,1001,{2,2}),"source overflow fails atomically and drain permits retry");
    check(!inputs.push(static_cast<Source>(255),1001,{}) &&
          !inputs.advance_to(std::numeric_limits<std::uint64_t>::max()),"invalid source and overflowing timeline rejected");
    auto reset_storage=std::make_unique<Mixer>(); auto& reset=*reset_storage;
    check(reset.push(Source::gb,0,{10000,10000}) && reset.push(Source::gb,1000,{20000,20000}) &&
          reset.reset_gb_at(500) && reset.advance_to(2000),"reset removes speculative GB data and inserts silence");
    unsigned nonzero{}; while(reset.pop_sample(sample)) { if(sample.left) ++nonzero; }
    check(nonzero==2,"no stale DAC data after reset");
    for(const auto rate:{8000U,32000U,44100U,48000U}) {
        auto drift_storage=std::make_unique<Mixer>(rate); auto& drift=*drift_storage;
        // Drain at deliberately awkward clock boundaries for a full second.
        for(std::uint64_t clock=1;clock<Mixer::master_hz;clock+=7919) {
            check(drift.advance_to(clock),"long rational progression");
            while(drift.pop_sample(sample)) {}
        }
        check(drift.advance_to(Mixer::master_hz) && drift.samples_produced()==rate,"one second has exactly configured sample count");
    }
    for (const auto rate : {8000U, 8001U, 16000U, 32000U, 44100U, 48000U}) {
        auto limits = std::make_unique<Mixer>(rate);
        const auto last_sample = std::numeric_limits<std::uint64_t>::max() / rate;
        const auto last_advance = (std::numeric_limits<std::uint64_t>::max() - Mixer::master_hz) / rate;
        check(limits->push(Source::gb, last_sample, {1,1}) &&
              !limits->push(Source::snes, last_sample + 1, {}) &&
              !limits->reset_gb_at(last_sample + 1) &&
              !limits->advance_to(last_advance + 1),
              "derived mixer limits preserve exact sample/reset/advance overflow boundaries");
        check(limits->samples_produced() == 0 && limits->pending_samples() == 0 &&
              limits->reset_gb_at(0) && limits->advance_to(100000),
              "overflow rejection preserves queues and permits valid reset/advancement");
        unsigned count{};
        while (limits->pop_sample(sample)) {
            check(!sample.left && !sample.right, "overflow rejection cannot leak future source data");
            ++count;
        }
        check(count == 100000ULL * rate / Mixer::master_hz,
              "derived mixer limit keeps exact rational sample count");
    }
    bool rejected=false; try { (void)std::make_unique<Mixer>(48001); } catch(const std::invalid_argument&) { rejected=true; }
    check(rejected,"unbounded rate rejected");
}
void raw_apu_sink() {
    gameboy::Apu vector, sink;
    vector.initialize_post_boot(gameboy::HardwareModel::sgb2);
    sink.initialize_post_boot(gameboy::HardwareModel::sgb2);
    std::vector<Host::StereoSample> captured;
    sink.set_sample_sink([](void* context,std::int16_t l,std::int16_t r) noexcept {
        static_cast<std::vector<Host::StereoSample>*>(context)->push_back({l,r});
    },&captured);
    for(auto* apu:{&vector,&sink}) {
        apu->write_register(0xff11,0x80); apu->write_register(0xff12,0xf3);
        apu->write_register(0xff13,0xc0); apu->write_register(0xff14,0x87);
    }
    for(unsigned n=0;n<1000;++n) { vector.tick(97); sink.tick(97); }
    const auto samples=vector.take_samples();
    check(samples.size()==captured.size()*2 && !captured.empty(),"raw callback has every stereo sample");
    for(std::size_t n=0;n<captured.size();++n)
        check(samples[2*n]==captured[n].left && samples[2*n+1]==captured[n].right,"raw capture leaves GB synthesis intact");
    check(sink.take_samples().empty(),"exclusive sink bypasses frontend/HLE mixing queue");
    sink.set_sample_sink(nullptr); sink.tick(1000);
    check(!sink.take_samples().empty(),"detaching restores ordinary frontend queue");
}
void combined_chunks_and_reset() {
    for(auto model:{gameboy::HardwareModel::sgb,gameboy::HardwareModel::sgb2}) {
        auto cfg=config(model); cfg.combined_audio=true; cfg.output_hz=44100;
        Host a(cfg), b(cfg);
        std::vector<Host::StereoSample> x,y;
        for(unsigned n=0;n<10000;++n) {
            check(a.step() && b.step(),"combined host advances");
            auto values=drain(a); x.insert(x.end(),values.begin(),values.end());
            if(n%257==0) { values=drain(b); y.insert(y.end(),values.begin(),values.end()); }
        }
        auto values=drain(b); y.insert(y.end(),values.begin(),values.end());
        check(equal(x,y) && a.save_state()==b.save_state(),"consumer chunk sizes cannot alter clocking or audio");
        check(a.gb_samples_captured()>0 && std::any_of(x.begin(),x.end(),[](auto s){return s.left || s.right;}),
              "combined host actually captures audible GB channels");
        check(a.sample_rate()==44100 && a.samples_produced()==a.cpu().timing().clocks()*44100/21477273,
              "combined output remains on absolute host timeline");
        auto wrong=cfg; wrong.gb_gain_q15=32768; Host gains(wrong);
        check(!gains.load_state(a.save_state()),"mix gains are part of state identity");
        wrong=cfg; wrong.output_hz=48000; Host rate(wrong);
        check(!rate.load_state(a.save_state()),"output rate is part of state identity");
    }
    // Repeated ICD reset/release while pulse audio is running. Reset semantics
    // and callback ownership must survive snapshots, not just cold startup.
    auto cfg=config(); cfg.combined_audio=true;
    const std::uint8_t code[]{0x78,0xa9,0x81,0x8d,3,0x60,0xa2,0,
        0xe6,0,0xca,0xd0,0xfb,0xa9,1,0x8d,3,0x60,0xa9,0x81,0x8d,3,0x60,0x80,0xed};
    std::copy(std::begin(code),std::end(code),cfg.program_rom.begin()+0x104);
    Host h(cfg);
    for(unsigned n=0;n<4000;++n) {
        check(h.step(),"warm reset/release supported"); (void)drain(h);
        if(n%73==0) check(h.load_state(h.save_state()),"warm reset presentation state restores");
    }
    check(h.icd().control_writes()>5 && h.gb_samples_captured()>0,"warm resets exercised with GB audio");
}

void amplifier_mute() {
    for (const auto model : {gameboy::HardwareModel::sgb, gameboy::HardwareModel::sgb2}) {
        auto cfg = config(model);
        cfg.combined_audio = true;
        cfg.console_amplifier_mute = true;
        // The owned IPL leaves the echo ring disabled and changes only FLG's
        // amplifier bit. The GB's pulse plays continuously across both edges.
        const std::uint8_t spc[]{
            0x8f,0x6c,0xf2, 0x8f,0x20,0xf3,
            0xcd,0x00, 0x1d,0xd0,0xfd,
            0x8f,0x60,0xf3,
            0xcd,0x00, 0x1d,0xd0,0xfd,
            0x8f,0x20,0xf3, 0x2f,0xfe
        };
        std::copy(std::begin(spc), std::end(spc), cfg.spc_ipl.begin());
        Host host(cfg), restored(cfg);
        bool audible_before = false, audible_after = false, muted = false;
        bool audible_inside = false;
        unsigned silent_inside = 0;
        std::vector<std::uint8_t> in_mute;
        for (unsigned step = 0; step < 10000; ++step) {
            const auto before = host.debug_dsp_register(0x6C);
            if (!host.step()) { check(false, "amplifier fixture advances"); break; }
            const auto after = host.debug_dsp_register(0x6C);
            const auto pcm = drain(host);
            const bool loud = std::any_of(pcm.begin(), pcm.end(), [](const auto& s) {
                return s.left || s.right;
            });
            if (before == 0x60 && after == 0x60) {
                if (!pcm.empty() && silent_inside == 0) {
                    // The first output can include signal accumulated before
                    // the mute edge. Check the fully muted intervals below.
                    ++silent_inside;
                } else if (!pcm.empty()) {
                    audible_inside |= loud;
                    if (++silent_inside == 12) in_mute = host.save_state();
                }
            }
            if (after == 0x60) muted = true;
            if (after == 0x20 && loud) {
                if (muted) audible_after = true;
                else audible_before = true;
            }
        }
        check(audible_before && audible_after && silent_inside > 20,
              "both amplifier edges occur while Game Boy audio is still playing");
        check(!audible_inside, "amplifier silence includes external GB audio");
        if (in_mute.empty()) continue;
        auto digital_config = cfg;
        digital_config.console_amplifier_mute = false;
        Host digital(digital_config);
        check(!digital.load_state(in_mute), "amp and digital snapshots have distinct identities");
        const auto final = host.save_state();
        check(restored.load_state(in_mute), "whole host restores while amplifier is muted");
        while (restored.cpu().timing().clocks() < host.cpu().timing().clocks()) {
            if (!restored.step()) { check(false, "muted state continues"); break; }
            (void)drain(restored);
        }
        check(restored.save_state() == final, "muted state and unmute replay exactly");
    }
}

void live_divider(gameboy::SnesVideoRegion region) {
    const std::uint64_t master_hz = region == gameboy::SnesVideoRegion::pal ? 21'281'370 : 21'477'273;
    constexpr std::uint64_t units = 1260;
    const auto period = master_hz * units;
    constexpr unsigned dividers[]{4,5,7,9};
    constexpr std::uint64_t switches[]{2171,4728,6089,10004,13984,17931,42069,63017};
    for (auto model : {gameboy::HardwareModel::sgb, gameboy::HardwareModel::sgb2}) {
        auto cfg = config(model);
        cfg.region = region;
        const auto oscillator = model == gameboy::HardwareModel::sgb2 ? 20'971'520ULL : master_hz;
        gameboy::SgbIcdGbSource source(cfg.game_rom, cfg.gb_boot_rom, model, region);
        std::vector<std::uint64_t> actual, expected;
        actual.reserve(512);
        source.set_audio_sink([](void* context, std::uint64_t clock,
                                 std::int16_t, std::int16_t) noexcept {
            static_cast<std::vector<std::uint64_t>*>(context)->push_back(clock);
        }, nullptr, &actual);
        check(source.write(0x6003, 0, 0x81), "clock fixture releases with the normal divider");
        std::uint64_t position = 0, samples = 1;
        auto select = 1U;
        auto next_switch = 0U;
        for (std::uint64_t master = 1; master <= 80000; ++master) {
            // Independent, one-master-clock integration across every change.
            position += oscillator * units / dividers[select];
            const auto next_sample = (samples * gameboy::hardware_clock_rate_hz(model) + 47999) / 48000;
            if (position / period >= next_sample) {
                expected.push_back(master);
                ++samples;
            }
            if (next_switch < std::size(switches) && master == switches[next_switch]) {
                select = (select + 1) & 3U;
                check(source.write(0x6003, master, static_cast<std::uint8_t>(0x80 | select)),
                      "live divider write succeeds with audio installed");
                ++next_switch;
            } else {
                source.advance_to(master);
            }
            check(source.gb_cycles() >= position / period &&
                      source.gb_cycles() <= position / period + 23,
                  "CPU reaches the accumulated clock within one instruction");
        }
        check(actual == expected && !actual.empty(),
              "Game Boy PCM timestamps preserve exact oscillator phase across live divider changes");

        cfg.combined_audio = true;
        const std::uint8_t program[]{0x78,0xa9,0x81,0x8d,3,0x60,
            0xa2,0,0xca,0xd0,0xfd,0xa9,0x83,0x8d,3,0x60,
            0xa2,0,0xca,0xd0,0xfd,0xa9,0x80,0x8d,3,0x60,0x80,0xea};
        std::copy(std::begin(program),std::end(program),cfg.program_rom.begin()+0x104);
        Host uninterrupted(cfg), restored(cfg);
        for (unsigned step = 0; step < 4000; ++step) {
            if (!uninterrupted.step()) {
                check(false, "combined host executes the scripted switch sequence");
                break;
            }
            (void)drain(uninterrupted);
            if (step % 71) continue;
            check(restored.load_state(uninterrupted.save_state()), "live clock state loads on a fresh host");
            for (unsigned n = 0; n < 37; ++n) {
                if (!uninterrupted.step() || !restored.step()) {
                    check(false, "both hosts continue through divider changes");
                    break;
                }
            }
            check(equal(drain(uninterrupted), drain(restored)) &&
                      uninterrupted.save_state() == restored.save_state(),
                  "live divider and pending sample restore with exact PCM and peripherals");
        }
        check(uninterrupted.icd().control_writes() >= 5 &&
                  uninterrupted.icd().audio_samples_captured() > 0,
              "snapshot witness reached repeated live changes with audio");
    }
}
void stop_timeline() {
    for(auto model:{gameboy::HardwareModel::sgb,gameboy::HardwareModel::sgb2}) {
        auto cfg=config(model);
        const std::uint8_t game[]{0x3e,0x10,0xe0,0,0x3e,0x10,0xe0,0xff,0x3e,0,0xe0,0x0f,
            0x01,0,1,0x0b,0x78,0xb1,0x20,0xfb,0x10,0,0xc3,0x66,1};
        std::copy(std::begin(game),std::end(game),cfg.game_rom.begin()+0x150);
        gameboy::SgbIcdGbSource source(cfg.game_rom,cfg.gb_boot_rom,model);
        source.set_native_gb_input(true); source.set_native_gb_input(false);
        std::vector<std::uint64_t> times;
        std::vector<std::uint64_t> lcd_times;
        source.set_lcd_observer([](void* context,std::uint64_t clock,unsigned x,unsigned,std::uint8_t) noexcept {
            if(x<160) static_cast<std::vector<std::uint64_t>*>(context)->push_back(clock);
        },&lcd_times);
        source.set_audio_sink([](void* context,std::uint64_t clock,std::int16_t,std::int16_t) noexcept {
            static_cast<std::vector<std::uint64_t>*>(context)->push_back(clock);
        },nullptr,&times);
        check(source.write(0x6003,0,0x81),"STOP fixture releases GB");
        source.advance_to(60000);
        const auto paused=times.size(); check(paused>0,"STOP follows audible APU clocking");
        const auto lcd_paused=lcd_times.size(); check(lcd_paused>0,"STOP follows physical pixel output");
        source.advance_to(80000);
        check(times.size()==paused,"STOP pauses APU sampling without dropping host time");
        check(lcd_times.size()==lcd_paused,"STOP emits no fabricated LCD pixels");
        check(source.write(0x6004,80000,0xef),"host A press wakes stopped GB");
        source.advance_to(90000);
        check(times.size()>paused && times[paused]>=80000 && std::is_sorted(times.begin(),times.end()),
              "resumed samples include stopped-clock gap, never timestamps in the past");
        check(lcd_times.size()>lcd_paused && lcd_times[lcd_paused]>=gameboy::sgb_icd_target_gb_cycles(80000,5,model)
              && std::is_sorted(lcd_times.begin(),lcd_times.end()),"resumed LCD timestamps retain STOP gap in their GB epoch");
        // Native host input cannot wake this fixture, so also exercise snapshots
        // while STOP is held and the host is continuing to emit output.
        cfg.combined_audio=true; Host host(cfg);
        for(unsigned n=0;n<5000;++n) {
            check(host.step(),"host remains live while GB is stopped"); (void)drain(host);
            if(n%211==0) check(host.load_state(host.save_state()),"STOP gap and partial sample state restore");
        }
    }
}
void faults() {
    auto c=config(); c.program_rom[0x104]=0xf8; Host host(std::move(c));
    check(!host.step() && host.status()==Host::Status::host_fault,"unsupported host opcode stops explicitly");
    const auto stopped=host.save_state();
    check(!host.step() && host.save_state()==stopped,"host fault cannot replay accesses");
    check(host.load_state(stopped) && !host.step(),"fault state remains terminal after restore");
    host.reset(); check(host.status()==Host::Status::ready,"reset clears terminal status");
    auto apu=config(); apu.spc_ipl[0]=0xff; Host af(std::move(apu));
    for(unsigned i=0;i<10 && af.step();++i) {}
    check(af.status()==Host::Status::apu_fault,"unsupported SPC instruction is reported separately");
    const auto astop=af.save_state(); check(af.load_state(astop) && !af.step(),"APU fault state restores without replay");
    auto icd=config(); icd.program_rom[0x10a]=0xad; icd.program_rom[0x10b]=8;
    icd.program_rom[0x10c]=0x60; Host cf(std::move(icd)); // LDA $6008 unsupported.
    for(unsigned i=0;i<10 && cf.step();++i) {}
    check(cf.status()==Host::Status::icd_fault,"unknown ICD write fails closed through host");
    bool rejected=false; try { auto wrong=config(); wrong.model=gameboy::HardwareModel::dmg; Host bad(std::move(wrong)); }
    catch(const std::invalid_argument&) { rejected=true; }
    check(rejected,"non-SGB model rejected");
}
void batch_oracle() {
    for(auto model:{gameboy::HardwareModel::sgb,gameboy::HardwareModel::sgb2})
    for(bool combined:{false,true}) for(bool fault:{false,true}) {
        auto cfg=config(model); cfg.combined_audio=combined;
        cfg.output_hz=model==gameboy::HardwareModel::sgb ? 48000 : 44100;
        cfg.apu_clock_hz=1099968;
        if(fault) {
            // Delay the unsupported STOP until several DSP outputs have
            // occurred, exercising failure inside a partially drained batch.
            const std::uint8_t spc[]{0xcd,0xff,0x1d,0xd0,0xfd,0xff};
            std::copy(std::begin(spc),std::end(spc),cfg.spc_ipl.begin());
        }
        Host batch(cfg), scalar(cfg); scalar.debug_set_apu_batch_enabled(false);
        scalar.debug_set_spc_idle_tail_cache_enabled(false);
        scalar.debug_set_direct_dsp_clock_enabled(false);
        scalar.debug_set_dsp_phase_dispatch_enabled(false);
        for(unsigned i=0;i<30000;++i) {
            const auto a=batch.step(), b=scalar.step();
            check(a==b,"batched/scalar terminal boundary identical");
            if(i%997==0 || !a) {
                check(batch.save_state()==scalar.save_state(),
                      "batched/scalar full state and sample timestamps identical");
                check(equal(drain(batch),drain(scalar)),"batched/scalar PCM identical");
            }
            if(!a) { check(fault,"only intentional SPC fault stops oracle"); break; }
        }
        check(!fault || batch.status()==Host::Status::apu_fault,"late SPC fault exercised");
    }
}
void batch_fault_phase_oracle() {
    // A terminal fetch can coincide with any DSP output/readback phase.
    // Reservation must preserve the pre-fault PC/cycle and leave output from
    // the failing half unread, just like the scalar scheduler.
    for (auto model : {gameboy::HardwareModel::sgb, gameboy::HardwareModel::sgb2})
    for (bool combined : {false, true}) for (unsigned delay = 0; delay < 64; ++delay) {
        auto cfg = config(model);
        cfg.combined_audio = combined;
        cfg.output_hz = model == gameboy::HardwareModel::sgb ? 48000 : 44100;
        cfg.apu_clock_hz = 1099968;
        cfg.spc_ipl.fill(0); // NOP: two clocks.
        unsigned end = delay / 2;
        if (delay & 1U) cfg.spc_ipl[end++] = 0xED; // NOTC: three clocks.
        cfg.spc_ipl[end] = 0xFF; // Unsupported STOP, fail closed.
        Host batch(cfg), scalar(cfg);
        scalar.debug_set_apu_batch_enabled(false);
        scalar.debug_set_direct_dsp_clock_enabled(false);
        scalar.debug_set_dsp_phase_dispatch_enabled(false);
        for (unsigned step = 0; step < 1000; ++step) {
            const bool a = batch.step(), b = scalar.step();
            check(a == b, "batch/scalar fault phase terminal boundary identical");
            if (!a) {
                check(batch.status() == Host::Status::apu_fault,
                      "batch fault phase reaches intentional unsupported fetch");
                check(batch.save_state() == scalar.save_state(),
                      "batch fault phase retains exact state and unread PCM");
                check(equal(drain(batch), drain(scalar)),
                      "batch fault phase retains exact emitted PCM");
                break;
            }
            check(step != 999, "batch fault phase does not run past terminal fetch");
        }
    }
}
}
int main(int argc, char** argv) {
    if (argc != 1) {
        const std::string_view mode = argv[1];
        if (argc != 3 || (mode != "--portable-link" && mode != "--portable-link-live-dma" &&
                          mode != "--portable-link-readback")) {
            std::cerr << "usage: gameboy_sgb_host_tests [--portable-link|--portable-link-live-dma|"
                         "--portable-link-readback SUITE]\n";
            return 2;
        }
        try {
            const bool live_viewport = mode == "--portable-link-live-dma";
            const bool readback = mode == "--portable-link-readback";
            if (!live_viewport) exported_serial_link(argv[2], gameboy::HardwareModel::sgb, true, false, readback);
            exported_serial_link(argv[2], gameboy::HardwareModel::sgb2, true, live_viewport, readback);
            exported_serial_link(argv[2], gameboy::HardwareModel::sgb2, false, live_viewport, readback);
        } catch (const std::exception& error) {
            std::cerr << "FAIL: " << error.what() << '\n';
            return 1;
        }
        return failures ? 1 : 0;
    }
    pal_clock_domains();
    board_serial_link();
    serial_irq_link_between_consoles();
    vblank_nmi_replay();
    wait_for_interrupt_replay();
    clocked_lcd_rows();
    lcd_sink_batch_oracle();
    cold_gb_reset();
    cold_audio_oracle();
    batch_oracle();
    batch_fault_phase_oracle();
    mixer(); raw_apu_sink(); snapshots(); backpressure(); maximum_dma(); faults();
    snapshots(true); snapshots(true,44100); backpressure(true); maximum_dma(true); maximum_dma(true,true);
    combined_chunks_and_reset(); amplifier_mute();
    live_divider(gameboy::SnesVideoRegion::ntsc);
    live_divider(gameboy::SnesVideoRegion::pal);
    stop_timeline(); return failures?1:0;
}
