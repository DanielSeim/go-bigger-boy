#include "gameboy/emulator.hpp"
#include "gameboy/link_session.hpp"
#include "gameboy/gameboy_link_endpoint.hpp"
#include "gameboy/link_endpoint.hpp"
#include "gameboy/link_transport.hpp"
#include "gameboy/link_packet_channel.hpp"
#include "gameboy/tcp_link_channel.hpp"
#include "gameboy/tcp_serial_endpoint.hpp"
#include "gameboy/memory_bus.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <deque>
#include <iostream>
#include <optional>
#include <string>
#include <thread>
#include <string_view>
#include <vector>

namespace {

int failures = 0;

void check(const bool condition, const std::string& message) {
    if (!condition) {
        std::cerr << "FAIL: " << message << '\n';
        ++failures;
    }
}

class CountingLinkEndpoint final : public gameboy::LinkEndpoint {
public:
    [[nodiscard]] gameboy::SerialPort& serial_port() noexcept override {
        return serial_port_;
    }

    [[nodiscard]] unsigned step() override {
        ++steps_;
        return 4;
    }

    [[nodiscard]] unsigned steps() const noexcept { return steps_; }

private:
    gameboy::SerialPort serial_port_;
    unsigned steps_{};
};

// A deterministic in-memory packet channel stands in for a non-TCP stream.
// This keeps the endpoint contract test independent of socket availability
// while proving that transports only need to implement LinkPacketChannel.
class QueuePacketChannel final : public gameboy::LinkPacketChannel {
public:
    using State = gameboy::LinkPacketChannel::State;

    void connect_to(QueuePacketChannel& peer) noexcept {
        peer_ = &peer;
        state_ = State::connected;
    }
    void poll() noexcept override {}
    void close() noexcept override { state_ = State::disconnected; }
    void fail() noexcept { state_ = State::failed; }
    void drop_next_send() noexcept { dropped_sends_ = 1; }
    void drop_next_commit_ack() noexcept { drop_commit_ack_ = true; }
    void duplicate_next_send() noexcept { duplicated_sends_ = 1; }
    void delay_next_send() noexcept { delayed_sends_ = 1; }
    void release_delayed_send() noexcept {
        if (delayed_packet_.has_value() && peer_ != nullptr &&
            state_ == State::connected) {
            peer_->packets_.push_back(*delayed_packet_);
            delayed_packet_.reset();
        }
    }
    void inject(const gameboy::LinkPacket& packet) noexcept {
        packets_.push_back(packet);
    }
    void clear() noexcept {
        packets_.clear();
        delayed_packet_.reset();
    }
    [[nodiscard]] bool send(const gameboy::LinkPacket& packet) noexcept override {
        if (peer_ == nullptr || state_ != State::connected) return false;
        if (drop_commit_ack_ && packet.type == gameboy::LinkPacketType::clock_release &&
            (packet.flags & 0x30U) == 0x30U) {
            drop_commit_ack_ = false;
            return true;
        }
        if (dropped_sends_ != 0) {
            --dropped_sends_;
            return true;
        }
        peer_->packets_.push_back(packet);
        if (delayed_sends_ != 0) {
            --delayed_sends_;
            delayed_packet_ = packet;
            peer_->packets_.pop_back();
            return true;
        }
        if (duplicated_sends_ != 0) {
            --duplicated_sends_;
            peer_->packets_.push_back(packet);
        }
        return true;
    }
    [[nodiscard]] std::optional<gameboy::LinkPacket> receive() noexcept override {
        if (packets_.empty()) return std::nullopt;
        auto packet = packets_.front();
        packets_.pop_front();
        return packet;
    }
    [[nodiscard]] State state() const noexcept override { return state_; }

private:
    QueuePacketChannel* peer_{};
    State state_{State::disconnected};
    std::deque<gameboy::LinkPacket> packets_;
    unsigned dropped_sends_{};
    unsigned duplicated_sends_{};
    unsigned delayed_sends_{};
    bool drop_commit_ack_{};
    std::optional<gameboy::LinkPacket> delayed_packet_;
};

std::vector<std::uint8_t> test_rom(
    const std::vector<std::uint8_t>& program = {}) {
    std::vector<std::uint8_t> rom(0x8000, 0);
    constexpr std::string_view title = "SERIAL TEST";
    std::copy(title.begin(), title.end(), rom.begin() + 0x134);
    std::copy(program.begin(), program.end(), rom.begin() + 0x100);
    return rom;
}

std::vector<std::uint8_t> cgb_test_rom() {
    auto rom = test_rom();
    rom[0x143] = 0x80;
    return rom;
}

void test_serial_transfer() {
    gameboy::MemoryBus bus{gameboy::Cartridge{test_rom()}};
    bus.write8(0xFF0F, 0);
    bus.write8(0xFF01, 'A');
    bus.write8(0xFF02, 0x81);
    check(bus.read8(0xFF01) == 'A' && (bus.read8(0xFF02) & 0x80) != 0,
          "internal-clock serial transfer starts through SB/SC");
    bus.tick(4095);
    check(bus.take_serial_output().empty() &&
              (bus.read8(0xFF02) & 0x80) != 0,
          "serial transfer remains active before its eighth bit");
    bus.tick(1);
    check(bus.take_serial_output() == "A" &&
              (bus.read8(0xFF02) & 0x80) == 0 &&
              (bus.read8(0xFF0F) & 0x08) != 0,
          "serial transfer publishes its byte after eight clock edges");
    check(bus.take_serial_output().empty(),
          "taking serial output drains the observation buffer");

    bus.write8(0xFF0F, 0);
    bus.write8(0xFF01, 'B');
    bus.write8(0xFF02, 0x80); // External clock selected.
    bus.tick(8192);
    check(bus.take_serial_output().empty() &&
              (bus.read8(0xFF02) & 0x80) != 0 &&
              (bus.read8(0xFF0F) & 0x08) == 0,
          "external-clock serial transfer waits for an external peer");
}

void test_link_compatibility_profiles() {
    const auto pokemon_rom = [](const std::string_view title,
                                const std::uint8_t destination) {
        auto rom = test_rom();
        std::fill(rom.begin() + 0x134, rom.begin() + 0x144, 0);
        std::copy(title.begin(), title.end(), rom.begin() + 0x134);
        rom[0x14A] = destination;
        return rom;
    };
    const auto red = gameboy::Cartridge{pokemon_rom("POKEMON RED", 1)};
    const auto blue = gameboy::Cartridge{pokemon_rom("POKEMON BLUE", 1)};
    const auto yellow = gameboy::Cartridge{pokemon_rom("POKEMON YELLOW", 1)};
    const auto gold = gameboy::Cartridge{pokemon_rom("POKEMON G", 1)};
    const auto crystal = gameboy::Cartridge{pokemon_rom("POKEMON C", 1)};
    const auto gold_cgb = gameboy::Cartridge{pokemon_rom("POKEMON_GLD", 1)};
    const auto silver_cgb = gameboy::Cartridge{pokemon_rom("POKEMON_SLV", 1)};
    const auto crystal_cgb = gameboy::Cartridge{pokemon_rom("PM_CRYSTAL", 1)};
    const auto japanese = gameboy::Cartridge{pokemon_rom("POKEMON RED", 0)};
    check(red.link_compatibility_id() == blue.link_compatibility_id() &&
              blue.link_compatibility_id() == yellow.link_compatibility_id() &&
              yellow.link_compatibility_id() == gold.link_compatibility_id() &&
              gold.link_compatibility_id() == crystal.link_compatibility_id(),
          "Western Pokémon Gen I and Gen II releases share a link profile");
    check(red.link_compatibility_id() != japanese.link_compatibility_id(),
          "Japanese Pokémon releases use a separate link profile");
    const auto red_profile = red.link_compatibility_profile();
    const auto blue_profile = blue.link_compatibility_profile();
    const auto gen2_profile = gold.link_compatibility_profile();
    const auto japanese_profile = japanese.link_compatibility_profile();
    check(red_profile.known() && red_profile.generation == gameboy::LinkGeneration::gen1 &&
              gen2_profile.known() && gen2_profile.generation == gameboy::LinkGeneration::gen2,
          "Pokémon cartridges expose generation-aware link metadata");
    check(gold_cgb.link_compatibility_profile().known() &&
              gold_cgb.link_compatibility_profile().generation ==
                  gameboy::LinkGeneration::gen2 &&
              silver_cgb.link_compatibility_profile().known() &&
              crystal_cgb.link_compatibility_profile().known() &&
              gold_cgb.link_compatibility_id() == red.link_compatibility_id() &&
              silver_cgb.link_compatibility_id() == red.link_compatibility_id() &&
              crystal_cgb.link_compatibility_id() == red.link_compatibility_id(),
          "retail compact CGB Gen II headers expose the shared Time Capsule profile");
    check(gameboy::link_profiles_compatible(red_profile, blue_profile) &&
              gameboy::link_profiles_compatible(gen2_profile,
                                                 crystal.link_compatibility_profile()) &&
              gameboy::link_profiles_compatible(red_profile, gen2_profile),
          "Gen I, Gen II, and Time Capsule compatibility are negotiated explicitly");
    check(!gameboy::link_profiles_compatible(red_profile, japanese_profile),
          "cross-region Pokémon link sessions are rejected before serial traffic");
    const auto unknown = gameboy::Cartridge{test_rom()};
    check(unknown.link_compatibility_id() == unknown.rom_fingerprint(),
          "unknown software retains strict ROM link compatibility");
}

void test_serial_link_cable() {
    gameboy::MemoryBus first{gameboy::Cartridge{test_rom()}};
    gameboy::MemoryBus second{gameboy::Cartridge{test_rom()}};
    gameboy::SerialCable cable;
    cable.connect(first.serial_port(), second.serial_port());

    first.write8(0xFF01, 0xA5);
    second.write8(0xFF01, 0x3C);
    first.write8(0xFF02, 0x81);  // Player one supplies the clock.
    second.write8(0xFF02, 0x80); // Player two uses the external clock.

    first.tick(511);
    check(first.read8(0xFF01) == 0xA5 && second.read8(0xFF01) == 0x3C,
          "linked serial ports wait for the first clock edge");
    first.tick(512);
    check(first.read8(0xFF01) == 0x4A && second.read8(0xFF01) == 0x79,
          "linked serial ports exchange one bit on each clock edge");
    first.tick(7 * 512);
    check(first.read8(0xFF01) == 0x3C && second.read8(0xFF01) == 0xA5 &&
              (first.read8(0xFF02) & 0x80) == 0 &&
              (second.read8(0xFF02) & 0x80) == 0 &&
              (first.read8(0xFF0F) & 0x08) != 0 &&
              (second.read8(0xFF0F) & 0x08) != 0,
          "linked serial transfers complete on both consoles");

    check(first.serial_port().transfers_completed() == 1 &&
              second.serial_port().transfers_completed() == 1,
          "linked serial diagnostics count completed transfers");
    first.write8(0xFF01, 0xA5);
    second.write8(0xFF01, 0x5A);
    first.write8(0xFF02, 0x81);
    second.write8(0xFF02, 0x80);
    cable.disconnect();
    check(!first.serial_port().transfer_active() &&
              !second.serial_port().transfer_active() &&
              !first.serial_port().has_endpoint() &&
              !second.serial_port().has_endpoint(),
          "disconnecting a local cable resets both active serial ports");
    cable.connect(first.serial_port(), second.serial_port());
    first.serial_port().reset_diagnostics();
    second.serial_port().reset_diagnostics();
    check(first.serial_port().transfers_completed() == 0 &&
              second.serial_port().transfers_completed() == 0 &&
              first.serial_port().last_transmitted() == 0xFF &&
              first.serial_port().last_received() == 0xFF &&
              second.serial_port().last_transmitted() == 0xFF &&
              second.serial_port().last_received() == 0xFF,
          "serial diagnostics reset without changing link state");

    // Pokémon's Cable Club can have both consoles request the internal clock
    // during the same handshake window. A real cable has one clock source; the
    // first deterministic request wins, while the loser keeps its preceding
    // external probe byte available for the winning edge.
    first.write8(0xFF01, 0x02);
    second.write8(0xFF01, 0x02);
    first.write8(0xFF02, 0x80);
    second.write8(0xFF02, 0x80);
    first.write8(0xFF01, 0x01);
    second.write8(0xFF01, 0x01);
    first.write8(0xFF02, 0x81);
    second.write8(0xFF02, 0x81);
    check(first.serial_port().internal_clock() &&
              !second.serial_port().internal_clock(),
          "a linked cable arbitrates simultaneous internal-clock requests");
    first.tick(4096);
    check(first.read8(0xFF01) == 0x02 && second.read8(0xFF01) == 0x01 &&
              (first.read8(0xFF0F) & 0x08) != 0 &&
              (second.read8(0xFF0F) & 0x08) != 0,
          "arbitrated probe exchanges the preceding external byte");

    // Mirror the Gen I probe sequence: both sides arm external first, then
    // switch to internal to discover a peer that is already waiting.
    first.write8(0xFF01, 0x02);
    second.write8(0xFF01, 0x02);
    first.write8(0xFF02, 0x80);
    second.write8(0xFF02, 0x80);
    first.write8(0xFF02, 0x81);
    second.write8(0xFF02, 0x81);
    first.tick(4096);
    second.tick(4096);
    check(first.read8(0xFF01) == 0x02 && second.read8(0xFF01) == 0x02 &&
              (first.read8(0xFF0F) & 0x08) != 0 &&
              (second.read8(0xFF0F) & 0x08) != 0,
          "Gen I external-then-internal probe exchanges both role bytes");

    // A connected cable holds the first edge until its peer arms the receiver;
    // this prevents a startup probe from being consumed as pull-up bits.
    first.write8(0xFF0F, 0);
    second.write8(0xFF0F, 0);
    first.write8(0xFF01, 0x12);
    second.write8(0xFF01, 0x34);
    first.write8(0xFF02, 0x81);
    first.tick(4096);
    check(first.serial_port().transfer_active() &&
              first.serial_port().bits_shifted() == 0 &&
              (first.read8(0xFF0F) & 0x08) == 0,
          "connected internal clock waits for an unarmed external peer");
    second.write8(0xFF02, 0x80);
    // Arming the receiver releases only the next edge. Advance one bit at a
    // time so the test also guards against replaying the time spent waiting.
    for (unsigned bit = 0; bit < 8; ++bit) first.tick(512);
    check(!first.serial_port().transfer_active() &&
              !second.serial_port().transfer_active() &&
              first.read8(0xFF01) == 0x34 &&
              second.read8(0xFF01) == 0x12 &&
              (first.read8(0xFF0F) & 0x08) != 0 &&
              (second.read8(0xFF0F) & 0x08) != 0,
          "armed external peer receives the held transfer");

    // A peer edge is ignored while a port is the internal clock source; only
    // the cable owner's edge shifts both ports.
    second.write8(0xFF01, 0x80);
    second.write8(0xFF02, 0x81);
    static_cast<void>(second.serial_port().clock_external_bit(false));
    check(second.read8(0xFF01) == 0x80,
          "a cable edge does not shift an internal clock source");

    cable.disconnect();
    first.write8(0xFF0F, 0);
    first.write8(0xFF01, 0x00);
    first.write8(0xFF02, 0x81);
    first.tick(4096);
    check(first.read8(0xFF01) == 0xFF,
          "a disconnected link supplies pull-up one bits");

    gameboy::MemoryBus cgb{gameboy::Cartridge{cgb_test_rom()}};
    cgb.write8(0xFF01, 0x00);
    cgb.write8(0xFF02, 0x83);
    cgb.tick(127);
    check((cgb.read8(0xFF02) & 0x80) != 0,
          "CGB fast serial remains active before eight fast edges");
    cgb.tick(1);
    check((cgb.read8(0xFF02) & 0x80) == 0,
          "CGB fast serial completes after 128 CPU cycles");
}

void test_cgb_fast_serial_starts_on_divider_subperiod() {
    gameboy::MemoryBus cgb{gameboy::Cartridge{cgb_test_rom()}};

    // The serial divider keeps running before a transfer is armed. Starting
    // CGB fast mode must observe its 16-cycle sub-period, rather than treating
    // the retained normal-speed phase as a sequence of missed fast edges.
    cgb.tick(460);
    cgb.write8(0xFF01, 0x00);
    cgb.write8(0xFF02, 0x83);
    cgb.tick(3);
    check(cgb.serial_port().bits_shifted() == 0 &&
              cgb.serial_port().transfer_active(),
          "CGB fast serial waits for the next divider sub-period");
    cgb.tick(1);
    check(cgb.serial_port().bits_shifted() == 1 &&
              cgb.serial_port().transfer_active(),
          "CGB fast serial emits one edge at the aligned sub-period");
}

void test_serial_save_state_round_trip() {
    gameboy::Emulator original{gameboy::Cartridge{cgb_test_rom()}};
    original.bus().write8(0xFF01, 0xA5);
    original.bus().write8(0xFF02, 0x83);
    original.bus().tick(17); // One fast edge, with seven bits remaining.
    const auto state = original.save_state();

    gameboy::Emulator restored{gameboy::Cartridge{cgb_test_rom()}};
    restored.load_state(state);
    check(restored.bus().serial_port().transfer_active() &&
              restored.bus().serial_port().bits_shifted() == 1 &&
              restored.bus().serial_port().phase() == 1 &&
              restored.bus().serial_port().transfer_byte() == 0xA5,
          "save states preserve partial serial transfers and divider phase");

    original.bus().tick(111);
    restored.bus().tick(111);
    check(original.bus().read8(0xFF01) == restored.bus().read8(0xFF01) &&
              original.bus().read8(0xFF02) == restored.bus().read8(0xFF02) &&
              original.bus().take_serial_output() ==
                  restored.bus().take_serial_output(),
          "restored serial transfers complete with identical guest-visible data");
}

void test_external_serial_save_state_after_peer_edge() {
    for (const auto model : {gameboy::HardwareModel::dmg, gameboy::HardwareModel::cgb_e,
                            gameboy::HardwareModel::sgb, gameboy::HardwareModel::sgb2}) {
        for (unsigned saved_bits = 1; saved_bits < 8; ++saved_bits) {
            const auto rom = model == gameboy::HardwareModel::cgb_e ? cgb_test_rom() : test_rom();
            gameboy::Emulator original{gameboy::Cartridge(rom), model};
            gameboy::Emulator restored{gameboy::Cartridge(rom), model};
            auto& bus = original.bus();
            bus.write8(0xFF0F, 0);
            bus.write8(0xFF01, 0x3C);
            bus.write8(0xFF02, 0x80);
            for (unsigned bit = 0; bit < saved_bits; ++bit)
                (void)bus.serial_port().clock_external_bit((0xA5U & (0x80U >> bit)) != 0);
            // Deliberately no bus.tick(): the peer edge has changed live SB
            // but this console has not yet synchronized its I/O cache.
            restored.load_state(original.save_state());
            check(restored.bus().read8(0xFF01) == bus.read8(0xFF01) &&
                      restored.bus().serial_port().bits_shifted() == saved_bits &&
                      restored.bus().serial_port().link_state_signature() ==
                          bus.serial_port().link_state_signature(),
                  "saving immediately after an external edge preserves the live shift register");
            for (unsigned bit = saved_bits; bit < 8; ++bit) {
                const bool incoming = (0xA5U & (0x80U >> bit)) != 0;
                const bool outgoing = bus.serial_port().clock_external_bit(incoming);
                check(restored.bus().serial_port().clock_external_bit(incoming) == outgoing,
                      "restored external transfer emits the same remaining bits");
                check((restored.bus().read8(0xFF0F) & 8) == (bit == 7 ? 8 : 0),
                      "restored external transfer requests its interrupt only at the eighth edge");
            }
            check(bus.read8(0xFF01) == 0xA5 && restored.bus().read8(0xFF01) == 0xA5 &&
                      restored.bus().read8(0xFF02) == bus.read8(0xFF02) &&
                      !restored.bus().serial_port().transfer_active() &&
                      restored.bus().take_serial_output() == bus.take_serial_output() &&
                      restored.bus().take_serial_output().empty(),
                  "partial external saves complete with identical bytes and one completion");
        }
    }
}

void test_sgb2_local_cable_save_state() {
    for (bool sgb2_supplies_clock : {false, true}) {
        gameboy::Emulator sgb2{gameboy::Cartridge{test_rom()}, gameboy::HardwareModel::sgb2};
        gameboy::Emulator dmg{gameboy::Cartridge{test_rom()}, gameboy::HardwareModel::dmg};
        gameboy::Emulator restored_sgb2{gameboy::Cartridge{test_rom()}, gameboy::HardwareModel::sgb2};
        gameboy::Emulator restored_dmg{gameboy::Cartridge{test_rom()}, gameboy::HardwareModel::dmg};
        gameboy::SerialCable cable, restored_cable;
        cable.connect(sgb2.bus().serial_port(), dmg.bus().serial_port());
        restored_cable.connect(restored_sgb2.bus().serial_port(), restored_dmg.bus().serial_port());
        auto& source = sgb2_supplies_clock ? sgb2 : dmg;
        auto& receiver = sgb2_supplies_clock ? dmg : sgb2;
        auto& restored_source = sgb2_supplies_clock ? restored_sgb2 : restored_dmg;
        auto& restored_receiver = sgb2_supplies_clock ? restored_dmg : restored_sgb2;
        source.bus().write8(0xFF0F, 0);
        receiver.bus().write8(0xFF0F, 0);
        source.bus().write8(0xFF01, 0xA6);
        receiver.bus().write8(0xFF01, 0x39);
        receiver.bus().write8(0xFF02, 0x80);
        source.bus().write8(0xFF02, 0x81);
        source.bus().tick(512 * 3 + 127);
        restored_source.load_state(source.save_state());
        restored_receiver.load_state(receiver.save_state());
        check(restored_source.bus().serial_port().phase() == 127 &&
                  restored_source.bus().serial_port().bits_shifted() == 3 &&
                  restored_receiver.bus().serial_port().bits_shifted() == 3,
              "both restored console endpoints retain the serial edge and divider position");

        source.bus().tick(512 * 5 - 128);
        restored_source.bus().tick(512 * 5 - 128);
        check((source.bus().read8(0xFF0F) & 8) == 0 &&
                  (receiver.bus().read8(0xFF0F) & 8) == 0 &&
                  (restored_source.bus().read8(0xFF0F) & 8) == 0 &&
                  (restored_receiver.bus().read8(0xFF0F) & 8) == 0,
              "both linked exchanges wait for the eighth edge to request IRQs");
        source.bus().tick(1);
        restored_source.bus().tick(1);
        check(source.bus().read8(0xFF01) == 0x39 && receiver.bus().read8(0xFF01) == 0xA6 &&
                  restored_source.save_state() == source.save_state() &&
                  restored_receiver.save_state() == receiver.save_state() &&
                  (restored_source.bus().read8(0xFF0F) & 8) != 0 &&
                  (restored_receiver.bus().read8(0xFF0F) & 8) != 0,
              "restoring both linked consoles reproduces both completed bytes and IRQs");

        // The next byte is armed only by its clock owner at the save point.
        // After reload the peer competes for the clock before the first edge.
        source.bus().write8(0xFF02, 0x81);
        restored_source.load_state(source.save_state());
        restored_receiver.load_state(receiver.save_state());
        receiver.bus().write8(0xFF02, 0x81);
        restored_receiver.bus().write8(0xFF02, 0x81);
        check(!receiver.bus().serial_port().internal_clock() &&
                  !restored_receiver.bus().serial_port().internal_clock(),
              "a restored local cable retains its active peer's clock ownership");
    }
}

void test_serial_link_interrupt_handshake() {
    // A tiny ROM-level probe matching Pokémon's external-then-internal
    // connection routine. The ISR copies the received SB byte into the HRAM
    // connection marker, exactly as the game does.
    const std::vector<std::uint8_t> program{
        0x31, 0xFE, 0xFF,       // LD SP,$FFFE
        0x3E, 0x08, 0xEA, 0xFF, 0xFF, // LD A,$08; LD ($FFFF),A
        0xFB,                   // EI
        0x3E, 0xFF, 0xEA, 0xAA, 0xFF, // marker = connection pending
        0x3E, 0x02, 0xEA, 0x01, 0xFF, // SB = external probe
        0x3E, 0x80, 0xEA, 0x02, 0xFF, // SC = external start
        0x3E, 0x01, 0xEA, 0x01, 0xFF, // SB = internal probe
        0x3E, 0x81, 0xEA, 0x02, 0xFF, // SC = internal start
        0x18, 0xFE};            // spin
    auto first_rom = test_rom(program);
    auto second_rom = first_rom;
    first_rom[0x58] = 0xF0;     // LDH A,($01)
    first_rom[0x59] = 0x01;
    first_rom[0x5A] = 0xEA;     // LD ($FFAA),A
    first_rom[0x5B] = 0xAA;
    first_rom[0x5C] = 0xFF;
    first_rom[0x5D] = 0xD9;     // RETI
    second_rom[0x58] = 0xF0;
    second_rom[0x59] = 0x01;
    second_rom[0x5A] = 0xEA;
    second_rom[0x5B] = 0xAA;
    second_rom[0x5C] = 0xFF;
    second_rom[0x5D] = 0xD9;
    gameboy::Emulator first{gameboy::Cartridge{std::move(first_rom)}};
    gameboy::Emulator second{gameboy::Cartridge{std::move(second_rom)}};
    gameboy::SerialCable cable;
    cable.connect(first.bus().serial_port(), second.bus().serial_port());
    for (unsigned instruction = 0; instruction < 20000; ++instruction) {
        static_cast<void>(first.step());
        static_cast<void>(second.step());
    }
    const auto first_status = first.bus().read8(0xFFAA);
    const auto second_status = second.bus().read8(0xFFAA);
    if (first_status != 0x02 || second_status != 0x01) {
        std::cerr << "probe status first=" << unsigned(first_status)
                  << " second=" << unsigned(second_status)
                  << " sb=" << unsigned(first.bus().read8(0xFF01)) << "/"
                  << unsigned(second.bus().read8(0xFF01)) << " sc="
                  << unsigned(first.bus().read8(0xFF02)) << "/"
                  << unsigned(second.bus().read8(0xFF02)) << '\n';
    }
    check(first_status == 0x02 && second_status == 0x01,
          "serial cable delivers probe bytes through ROM interrupt handlers");
}

void test_serial_link_interrupt_rearm() {
    // Continue the probe with repeated master/slave transfers. This models
    // the Cable Club's byte exchange where the external side must re-arm SC
    // from its serial ISR before the next internal edge.
    const std::vector<std::uint8_t> program{
        0x31, 0xFE, 0xFF, 0x3E, 0x08, 0xEA, 0xFF, 0xFF, 0xFB,
        0x3E, 0xFF, 0xEA, 0xAA, 0xFF, // pending marker
        0x3E, 0x02, 0xEA, 0x01, 0xFF, 0x3E, 0x80, 0xEA, 0x02, 0xFF,
        0x3E, 0x01, 0xEA, 0x01, 0xFF, 0x3E, 0x81, 0xEA, 0x02, 0xFF,
        0xF0, 0xAA, 0xFE, 0x02, 0x20, 0xFA, // wait for internal role
        0x3E, 0x60, 0xEA, 0x01, 0xFF, 0x3E, 0x81, 0xEA, 0x02, 0xFF,
        0x18, 0xEB}; // repeat internal transfers
    auto first_rom = test_rom(program);
    auto second_rom = first_rom;
    const std::array<std::uint8_t, 0x1C> isr{{
        0xF0, 0xAA, 0xFE, 0xFF, 0x20, 0x06, // if pending, capture SB
        0xF0, 0x01, 0xEA, 0xAA, 0xFF,       // hstatus = received probe
        0xF0, 0xAA, 0xFE, 0x01, 0x20, 0x0A, // if external, re-arm below
        0x3E, 0x60, 0xEA, 0x01, 0xFF, 0x3E, 0x80, 0xEA, 0x02, 0xFF,
        0xD9}};
    std::copy(isr.begin(), isr.end(), first_rom.begin() + 0x58);
    std::copy(isr.begin(), isr.end(), second_rom.begin() + 0x58);
    gameboy::Emulator first{gameboy::Cartridge{std::move(first_rom)}};
    gameboy::Emulator second{gameboy::Cartridge{std::move(second_rom)}};
    gameboy::SerialCable cable;
    cable.connect(first.bus().serial_port(), second.bus().serial_port());
    for (unsigned instruction = 0; instruction < 50000; ++instruction) {
        static_cast<void>(first.step());
        static_cast<void>(second.step());
    }
    check(first.bus().read8(0xFF01) == 0x60 &&
              second.bus().read8(0xFF01) == 0x60,
          "external serial ISR re-arms repeated linked transfers");
}

void test_serial_link_asymmetric_scheduling() {
    // The desktop frontend advances both machines in cycle-sized slices, but
    // host scheduling can still let one CPU run several instructions ahead.
    // Keep the same repeated-transfer probe as above while deliberately
    // starving each side in alternating bursts. The cable must hold an edge
    // until the peer arms its receiver and must not lose the next transfer.
    const std::vector<std::uint8_t> program{
        0x31, 0xFE, 0xFF, 0x3E, 0x08, 0xEA, 0xFF, 0xFF, 0xFB,
        0x3E, 0xFF, 0xEA, 0xAA, 0xFF, // pending marker
        0x3E, 0x02, 0xEA, 0x01, 0xFF, 0x3E, 0x80, 0xEA, 0x02, 0xFF,
        0x3E, 0x01, 0xEA, 0x01, 0xFF, 0x3E, 0x81, 0xEA, 0x02, 0xFF,
        0xF0, 0xAA, 0xFE, 0x02, 0x20, 0xFA, // wait for internal role
        0x3E, 0x60, 0xEA, 0x01, 0xFF, 0x3E, 0x81, 0xEA, 0x02, 0xFF,
        0x18, 0xEB};
    auto first_rom = test_rom(program);
    auto second_rom = first_rom;
    const std::array<std::uint8_t, 0x1C> isr{{
        0xF0, 0xAA, 0xFE, 0xFF, 0x20, 0x06,
        0xF0, 0x01, 0xEA, 0xAA, 0xFF,
        0xF0, 0xAA, 0xFE, 0x01, 0x20, 0x0A,
        0x3E, 0x60, 0xEA, 0x01, 0xFF, 0x3E, 0x80, 0xEA, 0x02, 0xFF,
        0xD9}};
    std::copy(isr.begin(), isr.end(), first_rom.begin() + 0x58);
    std::copy(isr.begin(), isr.end(), second_rom.begin() + 0x58);
    gameboy::Emulator first{gameboy::Cartridge{std::move(first_rom)}};
    gameboy::Emulator second{gameboy::Cartridge{std::move(second_rom)}};
    gameboy::SerialCable cable;
    cable.connect(first.bus().serial_port(), second.bus().serial_port());

    for (unsigned instruction = 0; instruction < 100000; ++instruction) {
        // Alternate which side gets a 4:1 share of host time. Both consoles
        // continue to make progress, but neither has lockstep instruction
        // timing to hide a peer-readiness bug.
        const auto first_ahead = (instruction / 32U) % 2U == 0;
        if (first_ahead) {
            static_cast<void>(first.step());
            if (instruction % 4U == 0) static_cast<void>(second.step());
        } else {
            if (instruction % 4U == 0) static_cast<void>(first.step());
            static_cast<void>(second.step());
        }
    }
    check(first.bus().read8(0xFF01) == 0x60 &&
              second.bus().read8(0xFF01) == 0x60,
          "linked transfers survive asymmetric emulator scheduling");
}

void test_link_session_lifecycle() {
    gameboy::Emulator first{gameboy::Cartridge{test_rom()}};
    gameboy::Emulator second{gameboy::Cartridge{test_rom()}};
    gameboy::LocalLinkTransport transport;
    gameboy::LinkSession session{transport};
    gameboy::GameBoyLinkEndpoint first_endpoint{first};
    gameboy::GameBoyLinkEndpoint second_endpoint{second};

    check(session.state() == gameboy::LinkSession::State::disconnected &&
              !session.active(),
          "link session starts disconnected");

    session.start(first_endpoint, second_endpoint);
    check(session.state() == gameboy::LinkSession::State::connected &&
              session.active() && first.bus().serial_port().has_endpoint() &&
              second.bus().serial_port().has_endpoint() &&
              transport.connected(),
          "link session attaches both serial endpoints");

    first.bus().write8(0xFF01, 0xA5);
    second.bus().write8(0xFF01, 0x5A);
    first.bus().write8(0xFF02, 0x81);
    second.bus().write8(0xFF02, 0x80);
    check(session.state() == gameboy::LinkSession::State::transferring,
          "link session reports an active serial transfer");
    session.advance(4096);
    check(first.bus().read8(0xFF01) == 0x5A &&
              second.bus().read8(0xFF01) == 0xA5 &&
              session.state() == gameboy::LinkSession::State::connected &&
              session.transfers_completed() == 2,
          "link session scheduler completes a transfer on both consoles");
    check(first_endpoint.emulated_cycles() != 0 &&
              second_endpoint.emulated_cycles() != 0,
          "link endpoints expose cycle positions for diagnostics");

    session.mark_timeout();
    check(session.state() == gameboy::LinkSession::State::timed_out &&
              !session.active() && first.bus().serial_port().has_endpoint() &&
              second.bus().serial_port().has_endpoint(),
          "link session exposes an explicit timeout state");
    session.stop();
    check(session.state() == gameboy::LinkSession::State::disconnected &&
              !first.bus().serial_port().has_endpoint() &&
              !second.bus().serial_port().has_endpoint() &&
              !transport.connected(),
          "link session detaches both endpoints on stop");

    session.start(first_endpoint, second_endpoint);
    check(session.active() && session.state() ==
              gameboy::LinkSession::State::connected,
          "link session can reconnect after stopping");
    session.stop();
}

void test_link_session_timeout_and_retry() {
    gameboy::Emulator first{gameboy::Cartridge{test_rom()}};
    gameboy::Emulator second{gameboy::Cartridge{test_rom()}};
    // Use a short watchdog budget so a stalled external receiver is covered
    // without spending seconds emulating an entire production timeout.
    gameboy::LinkSession session{1024};
    gameboy::GameBoyLinkEndpoint first_endpoint{first};
    gameboy::GameBoyLinkEndpoint second_endpoint{second};
    session.start(first_endpoint, second_endpoint);
    first.bus().write8(0xFF01, 0xA5);
    first.bus().write8(0xFF02, 0x81);
    session.advance(1024);
    check(session.state() == gameboy::LinkSession::State::timed_out &&
              !session.active(),
          "link session watchdog detects a stalled transfer");

    session.retry();
    check(session.state() == gameboy::LinkSession::State::connected &&
              session.active() && first.bus().serial_port().has_endpoint() &&
              second.bus().serial_port().has_endpoint() &&
              !first.bus().serial_port().transfer_active(),
          "link retry clears protocol state without replacing emulators");

    // A recovered session must be usable for the next byte, not merely report
    // a connected lifecycle state. This protects the trade/battle retry path
    // from regressing into a second deadlock after the watchdog fires.
    first.bus().write8(0xFF01, 0xA5);
    second.bus().write8(0xFF01, 0x5A);
    first.bus().write8(0xFF02, 0x81);
    second.bus().write8(0xFF02, 0x80);
    session.advance(4096);
    check(first.bus().read8(0xFF01) == 0x5A &&
              second.bus().read8(0xFF01) == 0xA5 &&
              session.state() == gameboy::LinkSession::State::connected &&
              session.transfers_completed() == 2,
          "link retry permits a fresh transfer after a timeout");
    session.stop();
}

void test_link_session_core_neutral_endpoint() {
    CountingLinkEndpoint first;
    CountingLinkEndpoint second;
    gameboy::LinkSession session;

    session.start(first, second);
    session.advance(64);
    check(first.steps() != 0 && second.steps() != 0,
          "link session schedules core-neutral endpoints");
    check(first.emulated_cycles() == 0 && second.emulated_cycles() == 0,
          "cycle diagnostics remain optional for core-neutral endpoints");
    session.stop();
}

void test_link_transport_framing() {
    const gameboy::LinkPacket packet{gameboy::LinkPacketType::bit,
                                     UINT32_C(0xA1B2C3D4), 0x5A, 0x03};
    const auto wire = gameboy::LinkPacketCodec::encode(packet);
    const auto decoded = gameboy::LinkPacketCodec::decode(wire.data(),
                                                            wire.size());
    check(decoded && decoded->type == packet.type &&
              decoded->sequence == packet.sequence &&
              decoded->value == packet.value && decoded->flags == packet.flags,
          "link transport framing round-trips packet fields");

    auto corrupted = wire;
    corrupted[8] ^= 0x01;
    check(!gameboy::LinkPacketCodec::decode(corrupted.data(), corrupted.size()),
          "link transport framing rejects a corrupted packet");
    check(!gameboy::LinkPacketCodec::decode(wire.data(), wire.size() - 1),
          "link transport framing rejects a truncated packet");
}

void test_packet_channel_endpoint_contract() {
    QueuePacketChannel first_channel;
    QueuePacketChannel second_channel;
    first_channel.connect_to(second_channel);
    second_channel.connect_to(first_channel);
    gameboy::MemoryBus first{gameboy::Cartridge{test_rom()}};
    gameboy::MemoryBus second{gameboy::Cartridge{test_rom()}};
    gameboy::TcpSerialEndpoint first_endpoint;
    gameboy::TcpSerialEndpoint second_endpoint;
    first_endpoint.set_arbitration_priority(true);
    second_endpoint.set_arbitration_priority(false);
    constexpr std::uint64_t profile = 0x1020304050607080ULL;
    const gameboy::LinkCompatibilityProfile gen1_profile{
        gameboy::LinkCompatibilityProfile::current_version,
        gameboy::LinkGeneration::gen1, gameboy::LinkRegion::western,
        static_cast<std::uint8_t>(gameboy::LinkMode::gen1_cable_club)};
    const gameboy::LinkCompatibilityProfile gen2_profile{
        gameboy::LinkCompatibilityProfile::current_version,
        gameboy::LinkGeneration::gen2, gameboy::LinkRegion::western,
        static_cast<std::uint8_t>(gameboy::LinkMode::gen2_cable_club) |
            static_cast<std::uint8_t>(gameboy::LinkMode::time_capsule)};
    first_endpoint.attach(first.serial_port(), first_channel, profile,
                          gen1_profile);
    second_endpoint.attach(second.serial_port(), second_channel, profile,
                           gen2_profile);
    for (unsigned attempt = 0; attempt < 12; ++attempt) {
        first_endpoint.poll();
        second_endpoint.poll();
    }
    // The host is link-ready as soon as both compatibility handshakes are
    // complete. The join side intentionally remains passive until it sees
    // the host's first serial request; requiring peer_ready_for_link() on
    // both sides here would therefore reject the documented arbitration
    // contract even though the packet channel handshake succeeded.
    check(first_endpoint.peer_ready_for_link() &&
              second_endpoint.peer_hello_seen() &&
              first_endpoint.peer_compatibility_id() == profile &&
              second_endpoint.peer_compatibility_id() == profile,
          "serial endpoint accepts a non-TCP packet channel");
    check(first_endpoint.peer_byte_transfer() &&
              second_endpoint.peer_byte_transfer(),
          "packet-channel peers advertise byte-transfer capability");
    check(first_endpoint.peer_compatibility_profile().generation ==
                  gameboy::LinkGeneration::gen2 &&
              second_endpoint.peer_compatibility_profile().generation ==
                  gameboy::LinkGeneration::gen1,
          "packet handshake exchanges generation and protocol capabilities");
    check(first_endpoint.byte_transfer_allowed() &&
              second_endpoint.byte_transfer_allowed(),
          "mixed-generation links retain the negotiated byte transport");

    first.write8(0xFF01, 0xA5);
    second.write8(0xFF01, 0x3C);
    first.write8(0xFF02, 0x81);  // Player one supplies the clock.
    second.write8(0xFF02, 0x80); // Player two uses the external clock.
    // The packet can be queued before the first emulated serial edge. Pokémon
    // then rewrites SB while probing; that must not mutate the byte already
    // captured by the remote transport.
    first.tick(512);
    first.write8(0xFF01, 0x01);
    check(first.serial_port().read_data() == 0xA5,
          "queued remote serial request freezes SB before its first edge");
    for (unsigned cycle = 0; cycle < 2000; ++cycle) {
        first.tick(4);
        second.tick(4);
        first_endpoint.poll();
        second_endpoint.poll();
        if (!first.serial_port().transfer_active() &&
            !second.serial_port().transfer_active()) {
            break;
        }
    }
    for (unsigned attempt = 0;
         attempt < 8 && first_endpoint.commit_waiting_for_ack(); ++attempt) {
        first_endpoint.poll();
        second_endpoint.poll();
    }
    check(first.read8(0xFF01) == 0x3C && second.read8(0xFF01) == 0xA5 &&
              !first.serial_port().transfer_active() &&
              !second.serial_port().transfer_active() &&
              first_endpoint.byte_packets_sent() != 0 &&
              second_endpoint.byte_packets_received() != 0 &&
              first_endpoint.commits_sent() != 0 &&
              second_endpoint.commits_received() != 0 &&
              !first_endpoint.commit_waiting_for_ack(),
          "mixed-generation packet channel exchanges a complete serial byte");
    first_endpoint.detach();
    second_endpoint.detach();
}

void test_packet_channel_handoff_race() {
    QueuePacketChannel host_channel;
    QueuePacketChannel join_channel;
    host_channel.connect_to(join_channel);
    join_channel.connect_to(host_channel);
    gameboy::MemoryBus host{gameboy::Cartridge{test_rom()}};
    gameboy::MemoryBus join{gameboy::Cartridge{test_rom()}};
    gameboy::TcpSerialEndpoint host_endpoint;
    gameboy::TcpSerialEndpoint join_endpoint;
    host_endpoint.set_arbitration_priority(true);
    join_endpoint.set_arbitration_priority(false);
    constexpr std::uint64_t profile = 0x1020304050607080ULL;
    host_endpoint.attach(host.serial_port(), host_channel, profile);
    join_endpoint.attach(join.serial_port(), join_channel, profile);
    for (unsigned attempt = 0; attempt < 12; ++attempt) {
        host_endpoint.poll();
        join_endpoint.poll();
    }

    // Complete a host-owned byte, but deliberately leave the host's response
    // and clock-release packets queued while the join side arms its next
    // internal transfer. This is the ordering that occurs when Android and
    // Windows advance the Cable Club state machines on different frames.
    host.write8(0xFF01, 0xA5);
    join.write8(0xFF01, 0x5A);
    host.write8(0xFF02, 0x81);
    join.write8(0xFF02, 0x80);
    host.tick(512);
    join_endpoint.poll();
    check(join.serial_port().transfers_completed() == 1 &&
              join_endpoint.peer_clock_busy(),
          "join endpoint observes a host byte before its release marker");

    join.write8(0xFF01, 0x3C);
    join.write8(0xFF02, 0x81);
    check(join.serial_port().internal_clock(),
          "join keeps an early internal-clock arm pending during handoff");

    host_endpoint.poll();
    host.tick(4096);
    join_endpoint.poll();
    check(!join_endpoint.peer_clock_busy(),
          "join consumes the host release after the early arm");

    // The deferred join request must remain usable once the host grants the
    // next edge. Put the host in external-clock mode and let the join clock a
    // second byte through the same packet channel.
    host.write8(0xFF01, 0xC3);
    host.write8(0xFF02, 0x80);
    for (unsigned cycle = 0; cycle < 20000; ++cycle) {
        join.tick(4);
        host_endpoint.poll();
        join_endpoint.poll();
        host.tick(4);
        if (!host.serial_port().transfer_active() &&
            !join.serial_port().transfer_active()) {
            break;
        }
    }
    check(host.read8(0xFF01) == 0x3C && join.read8(0xFF01) == 0xC3 &&
              !host.serial_port().transfer_active() &&
              !join.serial_port().transfer_active(),
          "early join arm completes after the host release");
    host_endpoint.detach();
    join_endpoint.detach();
}

void test_packet_channel_rejects_profile_mismatch() {
    QueuePacketChannel first_channel;
    QueuePacketChannel second_channel;
    first_channel.connect_to(second_channel);
    second_channel.connect_to(first_channel);
    gameboy::MemoryBus first{gameboy::Cartridge{test_rom()}};
    gameboy::MemoryBus second{gameboy::Cartridge{test_rom()}};
    gameboy::TcpSerialEndpoint first_endpoint;
    gameboy::TcpSerialEndpoint second_endpoint;
    first_endpoint.set_arbitration_priority(true);
    second_endpoint.set_arbitration_priority(false);
    const gameboy::LinkCompatibilityProfile western{
        gameboy::LinkCompatibilityProfile::current_version,
        gameboy::LinkGeneration::gen1, gameboy::LinkRegion::western,
        static_cast<std::uint8_t>(gameboy::LinkMode::gen1_cable_club)};
    const gameboy::LinkCompatibilityProfile japanese{
        gameboy::LinkCompatibilityProfile::current_version,
        gameboy::LinkGeneration::gen1, gameboy::LinkRegion::japanese,
        static_cast<std::uint8_t>(gameboy::LinkMode::gen1_cable_club)};
    constexpr std::uint64_t profile_id = 0x8899aabbccddeeffULL;
    first_endpoint.attach(first.serial_port(), first_channel, profile_id,
                          western);
    second_endpoint.attach(second.serial_port(), second_channel, profile_id,
                           japanese);
    for (unsigned attempt = 0; attempt < 12; ++attempt) {
        first_endpoint.poll();
        second_endpoint.poll();
    }
    check(first_endpoint.peer_hello_seen() && second_endpoint.peer_hello_seen() &&
              !first_endpoint.peer_compatible() &&
              !second_endpoint.peer_compatible(),
          "profile negotiation rejects same-ID releases from different regions");
}

void test_tcp_link_channel_pending_connect() {
#if defined(__linux__)
    // Linux retains only backlog+1 completed connections without accept().
    // Fill the channel's backlog of one so another nonblocking connect stays
    // pending with SO_ERROR == 0. Polling must not report it as connected.
    gameboy::TcpLinkChannel server;
    if (!server.listen(0) || server.local_port() == 0) return;
    std::array<gameboy::TcpLinkChannel, 4> clients;
    for (auto& client : clients) {
        check(client.connect("127.0.0.1", server.local_port()),
              "pending-connect fixture starts a loopback connection");
    }
    auto& pending = clients.back();
    check(pending.state() == gameboy::TcpLinkChannel::State::connecting,
          "full accept queue leaves the final TCP connection pending");
    pending.poll();
    check(pending.state() == gameboy::TcpLinkChannel::State::connecting,
          "zero socket error alone does not complete a pending TCP connect");
    check(!pending.send({gameboy::LinkPacketType::bit, 7, 0xA5, 1}),
          "pending TCP connection cannot send packets");
#endif
}

void test_tcp_link_channel_loopback() {
    gameboy::TcpLinkChannel server;
    gameboy::TcpLinkChannel client;
    const auto listening = server.listen(0) && server.local_port() != 0;
    // Some hermetic runners disable AF_INET sockets entirely. Keep the core
    // suite useful there; codec coverage still runs and desktop CI exercises
    // the channel with real sockets.
    if (!listening) return;
    check(server.state() == gameboy::TcpLinkChannel::State::listening,
          "TCP link channel listens on an ephemeral loopback port");
    check(client.connect("127.0.0.1", server.local_port()),
          "TCP link channel starts a non-blocking loopback connect");
    for (unsigned attempt = 0;
         attempt < 100 &&
         (server.state() != gameboy::TcpLinkChannel::State::connected ||
          client.state() != gameboy::TcpLinkChannel::State::connected);
         ++attempt) {
        server.poll();
        client.poll();
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
    check(server.state() == gameboy::TcpLinkChannel::State::connected &&
              client.state() == gameboy::TcpLinkChannel::State::connected,
          "TCP link channel establishes a loopback peer without blocking");
    const gameboy::LinkPacket packet{gameboy::LinkPacketType::bit, 7, 0xA5,
                                     1};
    check(client.send(packet), "TCP link channel queues a framed packet");
    for (unsigned attempt = 0; attempt < 20; ++attempt) {
        client.poll();
        server.poll();
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
    const auto received = server.receive();
    check(received && received->sequence == packet.sequence &&
              received->value == packet.value && received->flags == packet.flags,
          "TCP link channel delivers framed packets over loopback");
}

void test_packet_session_and_request_ordering() {
    QueuePacketChannel host_channel;
    QueuePacketChannel join_channel;
    host_channel.connect_to(join_channel);
    join_channel.connect_to(host_channel);
    gameboy::MemoryBus host{gameboy::Cartridge{test_rom()}};
    gameboy::MemoryBus join{gameboy::Cartridge{test_rom()}};
    gameboy::TcpSerialEndpoint host_endpoint;
    gameboy::TcpSerialEndpoint join_endpoint;
    host_endpoint.set_arbitration_priority(true);
    join_endpoint.set_arbitration_priority(false);
    host_endpoint.attach(host.serial_port(), host_channel, 0xA5);
    join_endpoint.attach(join.serial_port(), join_channel, 0xA5);
    for (unsigned attempt = 0; attempt < 12; ++attempt) {
        host_endpoint.poll();
        join_endpoint.poll();
    }
    check(host_endpoint.session_id() != 0 && join_endpoint.session_id() != 0 &&
              host_endpoint.session_id() != join_endpoint.session_id() &&
              host_endpoint.peer_session_id() == join_endpoint.session_id() &&
              join_endpoint.peer_session_id() == host_endpoint.session_id(),
          "link handshake fences each endpoint with a distinct session ID");
    check(host_endpoint.state_digest_valid() && join_endpoint.state_digest_valid(),
          "serial traffic waits for a matching post-hello state digest");

    const gameboy::LinkPacket stale{gameboy::LinkPacketType::heartbeat, 99, 0,
                                    0, host_endpoint.session_id() + 1};
    static_cast<void>(host_channel.send(stale));
    join_endpoint.poll();
    check(join_endpoint.stale_session_packets() == 1 &&
              join_channel.state() == gameboy::LinkPacketChannel::State::connected,
          "stale-session packets are ignored without changing link state");

    const gameboy::LinkPacket request{gameboy::LinkPacketType::bit, 100, 1,
                                      0x01, host_endpoint.session_id()};
    static_cast<void>(host_channel.send(request));
    join_endpoint.poll();
    static_cast<void>(host_channel.send(request));
    join_endpoint.poll();
    check(join_endpoint.duplicate_requests() == 1 &&
              join_endpoint.requests_received() == 1,
          "duplicate serial requests do not apply a second guest edge");
    host_endpoint.detach();
    join_endpoint.detach();
}

void test_packet_retransmission_after_dropped_frames() {
    QueuePacketChannel host_channel;
    QueuePacketChannel join_channel;
    host_channel.connect_to(join_channel);
    join_channel.connect_to(host_channel);
    gameboy::MemoryBus host{gameboy::Cartridge{test_rom()}};
    gameboy::MemoryBus join{gameboy::Cartridge{test_rom()}};
    gameboy::TcpSerialEndpoint host_endpoint;
    gameboy::TcpSerialEndpoint join_endpoint;
    host_endpoint.set_arbitration_priority(true);
    join_endpoint.set_arbitration_priority(false);
    host_endpoint.attach(host.serial_port(), host_channel, 0xB6);
    join_endpoint.attach(join.serial_port(), join_channel, 0xB6);
    for (unsigned attempt = 0; attempt < 16; ++attempt) {
        host_endpoint.poll();
        join_endpoint.poll();
    }
    // The fixed poll count is normally enough on a fast host, but release
    // runners with a coarse clock can still have the digest acknowledgement
    // in flight when the first guest transfer is armed.  Starting a transfer
    // at that boundary makes the retry assertions depend on scheduler timing
    // instead of the link contract.
    for (unsigned attempt = 0;
         attempt < 100 &&
         (!host_endpoint.peer_ready_for_link() ||
          !join_endpoint.state_digest_valid());
         ++attempt) {
        host_endpoint.poll();
        join_endpoint.poll();
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }

    host.write8(0xFF01, 0xA5);
    join.write8(0xFF01, 0x3C);
    join.write8(0xFF02, 0x80);
    host_channel.drop_next_send();
    host.write8(0xFF02, 0x81);
    for (unsigned cycle = 0; cycle < 3000; ++cycle) {
        host.tick(4);
        join.tick(4);
        host_endpoint.poll();
        join_endpoint.poll();
        if (!host.serial_port().transfer_active() &&
            !join.serial_port().transfer_active()) break;
        std::this_thread::sleep_for(std::chrono::milliseconds(2));
    }
    check(host_endpoint.request_retries() != 0 &&
              host.read8(0xFF01) == 0x3C && join.read8(0xFF01) == 0xA5 &&
              !host.serial_port().transfer_active() &&
              !join.serial_port().transfer_active(),
          "dropped serial requests are retransmitted without losing an edge");

    join_channel.drop_next_send();
    host.serial_port().reset_link();
    for (unsigned attempt = 0; attempt < 40; ++attempt) {
        host_endpoint.poll();
        join_endpoint.poll();
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
    check(host_endpoint.reset_retries() != 0 &&
              host_endpoint.reset_acknowledgements() != 0,
          "dropped reset acknowledgements are retried before resuming");
    host_endpoint.detach();
    join_endpoint.detach();
}

void test_packet_fault_recovery_and_reconnect() {
    QueuePacketChannel host_channel;
    QueuePacketChannel join_channel;
    host_channel.connect_to(join_channel);
    join_channel.connect_to(host_channel);
    gameboy::MemoryBus host{gameboy::Cartridge{test_rom()}};
    gameboy::MemoryBus join{gameboy::Cartridge{test_rom()}};
    gameboy::TcpSerialEndpoint host_endpoint;
    gameboy::TcpSerialEndpoint join_endpoint;
    host_endpoint.set_arbitration_priority(true);
    join_endpoint.set_arbitration_priority(false);
    host_endpoint.attach(host.serial_port(), host_channel, 0xCAFE);
    join_endpoint.attach(join.serial_port(), join_channel, 0xCAFE);
    for (unsigned attempt = 0; attempt < 20; ++attempt) {
        host_endpoint.poll();
        join_endpoint.poll();
    }
    for (unsigned attempt = 0;
         attempt < 100 &&
         (!host_endpoint.peer_ready_for_link() ||
          !join_endpoint.state_digest_valid());
         ++attempt) {
        host_endpoint.poll();
        join_endpoint.poll();
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }

    host_channel.duplicate_next_send();
    host.write8(0xFF01, 0x12);
    join.write8(0xFF01, 0x34);
    join.write8(0xFF02, 0x80);
    host.write8(0xFF02, 0x81);
    for (unsigned cycle = 0; cycle < 2000; ++cycle) {
        host.tick(4);
        join.tick(4);
        host_endpoint.poll();
        join_endpoint.poll();
        if (!host.serial_port().transfer_active() &&
            !join.serial_port().transfer_active()) break;
    }
    check(join_endpoint.duplicate_requests() != 0 &&
              host.read8(0xFF01) == 0x34 && join.read8(0xFF01) == 0x12 &&
              host_channel.state() == gameboy::LinkPacketChannel::State::connected,
          "duplicated serial requests remain at-most-once and recover");

    join_channel.delay_next_send();
    host.write8(0xFF01, 0x56);
    join.write8(0xFF01, 0x78);
    join.write8(0xFF02, 0x80);
    host.write8(0xFF02, 0x81);
    for (unsigned cycle = 0; cycle < 2000; ++cycle) {
        host.tick(4);
        join.tick(4);
        host_endpoint.poll();
        join_endpoint.poll();
        if (!host.serial_port().transfer_active() &&
            !join.serial_port().transfer_active()) break;
        std::this_thread::sleep_for(std::chrono::milliseconds(2));
    }
    join_channel.release_delayed_send();
    host_endpoint.poll();
    check(host_endpoint.request_retries() != 0 &&
              host.read8(0xFF01) == 0x78 && join.read8(0xFF01) == 0x56 &&
              host_channel.state() == gameboy::LinkPacketChannel::State::connected,
          "delayed responses trigger timed retry without desynchronizing");

    const auto old_join_session = join_endpoint.session_id();
    host_channel.inject({gameboy::LinkPacketType::bit, 40, 1, 0x01,
                         old_join_session});
    host_channel.inject({gameboy::LinkPacketType::bit, 42, 1, 0x01,
                         old_join_session});
    host_endpoint.poll();
    check((host_channel.state() == gameboy::LinkPacketChannel::State::failed ||
           host_channel.state() == gameboy::LinkPacketChannel::State::disconnected) &&
              host_endpoint.protocol_errors() != 0,
          "reordered serial requests fail closed instead of drifting state");

    host_endpoint.detach();
    join_endpoint.detach();
    host_channel.clear();
    join_channel.clear();
    host_channel.connect_to(join_channel);
    join_channel.connect_to(host_channel);
    host_endpoint.attach(host.serial_port(), host_channel, 0xCAFE);
    join_endpoint.attach(join.serial_port(), join_channel, 0xCAFE);
    for (unsigned attempt = 0; attempt < 20; ++attempt) {
        host_endpoint.poll();
        join_endpoint.poll();
    }
    check(host_endpoint.session_id() != old_join_session &&
              host_endpoint.peer_ready_for_link() &&
              join_endpoint.state_digest_valid(),
          "reconnect establishes a fresh fenced session after a protocol fault");
    auto previous_host_session = host_endpoint.session_id();
    host_endpoint.detach();
    join_endpoint.detach();
    host_channel.clear();
    join_channel.clear();
    for (unsigned reconnect = 0; reconnect < 8; ++reconnect) {
        host_channel.connect_to(join_channel);
        join_channel.connect_to(host_channel);
        host_endpoint.attach(host.serial_port(), host_channel, 0xCAFE);
        join_endpoint.attach(join.serial_port(), join_channel, 0xCAFE);
        for (unsigned attempt = 0; attempt < 20; ++attempt) {
            host_endpoint.poll();
            join_endpoint.poll();
        }
        check(host_endpoint.session_id() != previous_host_session &&
                  host_endpoint.peer_ready_for_link() &&
                  join_endpoint.state_digest_valid() &&
                  !host_endpoint.failure_during_transfer(),
              "repeated reconnects establish fresh synchronized link epochs");
        previous_host_session = host_endpoint.session_id();
        host_endpoint.detach();
        join_endpoint.detach();
        host_channel.clear();
        join_channel.clear();
    }
}

void test_packet_epoch_commit_and_reset_ordering() {
    QueuePacketChannel host_channel;
    QueuePacketChannel join_channel;
    host_channel.connect_to(join_channel);
    join_channel.connect_to(host_channel);
    gameboy::MemoryBus host{gameboy::Cartridge{test_rom()}};
    gameboy::MemoryBus join{gameboy::Cartridge{test_rom()}};
    gameboy::TcpSerialEndpoint host_endpoint;
    gameboy::TcpSerialEndpoint join_endpoint;
    host_endpoint.set_arbitration_priority(true);
    join_endpoint.set_arbitration_priority(false);
    host_endpoint.attach(host.serial_port(), host_channel, UINT64_C(0xE0C0));
    join_endpoint.attach(join.serial_port(), join_channel, UINT64_C(0xE0C0));
    for (unsigned attempt = 0; attempt < 20; ++attempt) {
        host_endpoint.poll();
        join_endpoint.poll();
    }
    for (unsigned attempt = 0;
         attempt < 100 &&
         (!host_endpoint.peer_ready_for_link() ||
          !join_endpoint.state_digest_valid());
         ++attempt) {
        host_endpoint.poll();
        join_endpoint.poll();
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }

    const auto exchange = [&](const std::uint8_t host_value,
                              const std::uint8_t join_value) {
        host.write8(0xFF01, host_value);
        join.write8(0xFF01, join_value);
        join.write8(0xFF02, 0x80);
        host.write8(0xFF02, 0x81);
        for (unsigned cycle = 0; cycle < 2000; ++cycle) {
            host.tick(4);
            join.tick(4);
            host_endpoint.poll();
            join_endpoint.poll();
            if (!host.serial_port().transfer_active() &&
                !join.serial_port().transfer_active() &&
                !host_endpoint.commit_waiting_for_ack()) break;
            std::this_thread::sleep_for(std::chrono::milliseconds(2));
        }
    };

    exchange(0x4B, 0xB4);
    check(host.read8(0xFF01) == 0xB4 && join.read8(0xFF01) == 0x4B &&
              host_endpoint.commits_sent() != 0 &&
              join_endpoint.commits_received() != 0 &&
              !host_endpoint.commit_waiting_for_ack(),
          "completed packet transfers cross an acknowledged epoch barrier");

    join_channel.drop_next_commit_ack();
    exchange(0x96, 0x69);
    check(host.read8(0xFF01) == 0x69 && join.read8(0xFF01) == 0x96 &&
              host_endpoint.commit_retries() != 0 &&
              !host_endpoint.commit_waiting_for_ack(),
          "lost epoch acknowledgements retry without replaying guest data");

    host_channel.inject({gameboy::LinkPacketType::clock_release, 100, 0,
                         0x80, join_endpoint.session_id()});
    host_endpoint.poll();
    host.write8(0xFF01, 0x9A);
    join.write8(0xFF01, 0xA9);
    join.write8(0xFF02, 0x80);
    host.write8(0xFF02, 0x81);
    host.tick(512);
    host_channel.inject({gameboy::LinkPacketType::clock_release, 99, 0, 0x80,
                         join_endpoint.session_id()});
    for (unsigned cycle = 0; cycle < 2000; ++cycle) {
        host.tick(4);
        join.tick(4);
        host_endpoint.poll();
        join_endpoint.poll();
        if (!host.serial_port().transfer_active() &&
            !join.serial_port().transfer_active()) break;
    }
    check(host.read8(0xFF01) == 0xA9 && join.read8(0xFF01) == 0x9A &&
              host_channel.state() == gameboy::LinkPacketChannel::State::connected,
          "stale reset markers cannot cancel a newer serial transfer");
    host_endpoint.detach();
    join_endpoint.detach();
}

void test_packet_sustained_transfer_soak() {
    QueuePacketChannel host_channel;
    QueuePacketChannel join_channel;
    host_channel.connect_to(join_channel);
    join_channel.connect_to(host_channel);
    gameboy::MemoryBus host{gameboy::Cartridge{test_rom()}};
    gameboy::MemoryBus join{gameboy::Cartridge{test_rom()}};
    gameboy::TcpSerialEndpoint host_endpoint;
    gameboy::TcpSerialEndpoint join_endpoint;
    host_endpoint.set_arbitration_priority(true);
    join_endpoint.set_arbitration_priority(false);
    host_endpoint.attach(host.serial_port(), host_channel, 0x5150);
    join_endpoint.attach(join.serial_port(), join_channel, 0x5150);
    for (unsigned attempt = 0; attempt < 20; ++attempt) {
        host_endpoint.poll();
        join_endpoint.poll();
    }
    for (unsigned attempt = 0;
         attempt < 100 &&
         (!host_endpoint.peer_ready_for_link() ||
          !join_endpoint.state_digest_valid());
         ++attempt) {
        host_endpoint.poll();
        join_endpoint.poll();
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }

    constexpr unsigned transfers = 128;
    for (unsigned transfer = 0; transfer < transfers; ++transfer) {
        const auto host_value = static_cast<std::uint8_t>(transfer ^ 0x5A);
        const auto join_value = static_cast<std::uint8_t>(transfer ^ 0xA5);
        host.write8(0xFF01, host_value);
        join.write8(0xFF01, join_value);
        join.write8(0xFF02, 0x80);
        host.write8(0xFF02, 0x81);
        for (unsigned cycle = 0; cycle < 2000; ++cycle) {
            host.tick(4);
            join.tick(4);
            host_endpoint.poll();
            join_endpoint.poll();
            if (!host.serial_port().transfer_active() &&
                !join.serial_port().transfer_active()) break;
        }
        check(!host.serial_port().transfer_active() &&
                  !join.serial_port().transfer_active() &&
                  host.read8(0xFF01) == join_value &&
                  join.read8(0xFF01) == host_value,
              "sustained serial transfer remains synchronized");
        if (failures != 0) break;
    }
    check(host.serial_port().transfers_completed() == transfers &&
              join.serial_port().transfers_completed() == transfers &&
              host_endpoint.protocol_errors() == 0 &&
              join_endpoint.protocol_errors() == 0,
          "sustained link soak completes without protocol drift");
    host_endpoint.detach();
    join_endpoint.detach();
}

void test_tcp_serial_endpoint_disconnect_mid_transfer() {
    gameboy::TcpLinkChannel server;
    gameboy::TcpLinkChannel client;
    if (!server.listen(0) || server.local_port() == 0) return;
    if (!client.connect("127.0.0.1", server.local_port())) return;
    for (unsigned attempt = 0;
         attempt < 100 &&
         (server.state() != gameboy::TcpLinkChannel::State::connected ||
          client.state() != gameboy::TcpLinkChannel::State::connected);
         ++attempt) {
        server.poll();
        client.poll();
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
    if (server.state() != gameboy::TcpLinkChannel::State::connected ||
        client.state() != gameboy::TcpLinkChannel::State::connected) return;

    gameboy::MemoryBus first{gameboy::Cartridge{test_rom()}};
    gameboy::MemoryBus second{gameboy::Cartridge{test_rom()}};
    gameboy::TcpSerialEndpoint first_endpoint;
    gameboy::TcpSerialEndpoint second_endpoint;
    first_endpoint.set_arbitration_priority(true);
    second_endpoint.set_arbitration_priority(false);
    first_endpoint.attach(first.serial_port(), client, UINT64_C(0xD15C0));
    second_endpoint.attach(second.serial_port(), server, UINT64_C(0xD15C0));
    for (unsigned attempt = 0; attempt < 100; ++attempt) {
        first_endpoint.poll();
        second_endpoint.poll();
        if (first_endpoint.peer_ready_for_link()) break;
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
    first.write8(0xFF01, 0xA5);
    second.write8(0xFF01, 0x5A);
    second.write8(0xFF02, 0x80);
    first.write8(0xFF02, 0x81);
    first.tick(512);
    check(first.serial_port().transfer_active() && first_endpoint.waiting_for_peer(),
          "real TCP transport has an in-flight serial request before failure");
    client.close();
    first_endpoint.poll();
    check(!first.serial_port().transfer_active() &&
              first_endpoint.failure_during_transfer(),
          "real TCP disconnect aborts the active transfer and requires recovery");
    first_endpoint.detach();
    second_endpoint.detach();
}

void test_tcp_serial_endpoint_simultaneous_disconnect_and_reconnect() {
    gameboy::TcpLinkChannel server;
    gameboy::TcpLinkChannel client;
    if (!server.listen(0) || server.local_port() == 0) return;
    if (!client.connect("127.0.0.1", server.local_port())) return;
    const auto wait_for_connection = [&] {
        for (unsigned attempt = 0;
             attempt < 100 &&
             (server.state() != gameboy::TcpLinkChannel::State::connected ||
              client.state() != gameboy::TcpLinkChannel::State::connected);
             ++attempt) {
            server.poll();
            client.poll();
            std::this_thread::sleep_for(std::chrono::milliseconds(1));
        }
        return server.state() == gameboy::TcpLinkChannel::State::connected &&
               client.state() == gameboy::TcpLinkChannel::State::connected;
    };
    if (!wait_for_connection()) return;

    gameboy::MemoryBus first{gameboy::Cartridge{test_rom()}};
    gameboy::MemoryBus second{gameboy::Cartridge{test_rom()}};
    gameboy::TcpSerialEndpoint first_endpoint;
    gameboy::TcpSerialEndpoint second_endpoint;
    first_endpoint.set_arbitration_priority(true);
    second_endpoint.set_arbitration_priority(false);
    constexpr std::uint64_t rom_fingerprint = UINT64_C(0xD15C0);
    first_endpoint.attach(first.serial_port(), client, rom_fingerprint);
    second_endpoint.attach(second.serial_port(), server, rom_fingerprint);
    for (unsigned attempt = 0; attempt < 100; ++attempt) {
        first_endpoint.poll();
        second_endpoint.poll();
        if (first_endpoint.peer_ready_for_link()) break;
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
    check(first_endpoint.peer_ready_for_link() &&
              first_endpoint.state_digest_valid() &&
              second_endpoint.peer_hello_seen() &&
              second_endpoint.state_digest_valid(),
          "both TCP peers complete the initial fenced handshake");

    first.write8(0xFF01, 0xA5);
    second.write8(0xFF01, 0x5A);
    second.write8(0xFF02, 0x80);
    first.write8(0xFF02, 0x81);
    first.tick(512);
    const auto first_session = first_endpoint.session_id();
    const auto second_session = second_endpoint.session_id();
    check(first.serial_port().transfer_active() &&
              second.serial_port().transfer_active(),
          "both TCP peers are active when the shared transport fails");

    // Closing both directions before either endpoint polls models a Wi-Fi
    // route disappearing for both devices in the same frame. Each endpoint
    // must abort its local transfer rather than waiting for a peer response.
    client.close();
    server.close();
    first_endpoint.poll();
    second_endpoint.poll();
    check(!first.serial_port().transfer_active() &&
              !second.serial_port().transfer_active() &&
              first_endpoint.failure_during_transfer() &&
              second_endpoint.failure_during_transfer(),
          "simultaneous TCP loss aborts both active transfers symmetrically");

    first_endpoint.detach();
    second_endpoint.detach();

    // Recreate both socket directions at once. Reattaching the endpoints must
    // fence the old session tokens so an earlier transfer cannot bleed into
    // the new handshake.
    gameboy::TcpLinkChannel reconnected_server;
    gameboy::TcpLinkChannel reconnected_client;
    if (!reconnected_server.listen(0) || reconnected_server.local_port() == 0 ||
        !reconnected_client.connect("127.0.0.1", reconnected_server.local_port()) ||
        ![&] {
            for (unsigned attempt = 0;
                 attempt < 100 &&
                 (reconnected_server.state() !=
                      gameboy::TcpLinkChannel::State::connected ||
                  reconnected_client.state() !=
                      gameboy::TcpLinkChannel::State::connected);
                 ++attempt) {
                reconnected_server.poll();
                reconnected_client.poll();
                std::this_thread::sleep_for(std::chrono::milliseconds(1));
            }
            return reconnected_server.state() ==
                       gameboy::TcpLinkChannel::State::connected &&
                   reconnected_client.state() ==
                       gameboy::TcpLinkChannel::State::connected;
        }()) {
        return;
    }
    first_endpoint.attach(first.serial_port(), reconnected_client,
                          rom_fingerprint);
    second_endpoint.attach(second.serial_port(), reconnected_server,
                           rom_fingerprint);
    for (unsigned attempt = 0; attempt < 100; ++attempt) {
        first_endpoint.poll();
        second_endpoint.poll();
        if (first_endpoint.peer_ready_for_link() &&
            second_endpoint.peer_ready_for_link()) break;
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
    check(first_endpoint.peer_ready_for_link() &&
              first_endpoint.state_digest_valid() &&
              second_endpoint.peer_hello_seen() &&
              second_endpoint.state_digest_valid() &&
              first_endpoint.session_id() != first_session &&
              second_endpoint.session_id() != second_session &&
              first_endpoint.failure_during_transfer() == false &&
              second_endpoint.failure_during_transfer() == false,
          "simultaneous reconnect establishes fresh synchronized sessions");
    first_endpoint.detach();
    second_endpoint.detach();
}

void test_tcp_serial_endpoint_loopback() {
    gameboy::TcpLinkChannel server;
    gameboy::TcpLinkChannel client;
    if (!server.listen(0) || server.local_port() == 0) return;
    if (!client.connect("127.0.0.1", server.local_port())) return;
    for (unsigned attempt = 0;
         attempt < 100 &&
         (server.state() != gameboy::TcpLinkChannel::State::connected ||
          client.state() != gameboy::TcpLinkChannel::State::connected);
         ++attempt) {
        server.poll();
        client.poll();
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
    if (server.state() != gameboy::TcpLinkChannel::State::connected ||
        client.state() != gameboy::TcpLinkChannel::State::connected) {
        return;
    }

    gameboy::MemoryBus first{gameboy::Cartridge{test_rom()}};
    gameboy::MemoryBus second{gameboy::Cartridge{test_rom()}};
    gameboy::TcpSerialEndpoint first_endpoint;
    gameboy::TcpSerialEndpoint second_endpoint;
    // Match the desktop TCP roles: the host (first endpoint) owns the
    // initial clock and the join side starts as the external receiver.
    first_endpoint.set_arbitration_priority(true);
    second_endpoint.set_arbitration_priority(false);
    constexpr std::uint64_t rom_fingerprint = 0x0123456789abcdefULL;
    first_endpoint.attach(first.serial_port(), client, rom_fingerprint);
    second_endpoint.attach(second.serial_port(), server, rom_fingerprint);

    // Exercise the reset path: leave one host bit pending, then have the
    // guest rewrite SC before the response arrives. A normal rewrite keeps
    // the request alive; an explicit link reset must cancel it cleanly.
    for (unsigned attempt = 0;
         attempt < 100 &&
         !first_endpoint.peer_ready_for_link();
         ++attempt) {
        first_endpoint.poll();
        second_endpoint.poll();
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
    check(first_endpoint.peer_compatible() && second_endpoint.peer_compatible() &&
              first_endpoint.peer_compatibility_id() == rom_fingerprint &&
              second_endpoint.peer_compatibility_id() == rom_fingerprint,
          "TCP endpoint exchanges and validates the link compatibility handshake");
    check(first_endpoint.peer_byte_transfer() &&
              second_endpoint.peer_byte_transfer(),
          "TCP endpoints negotiate the byte-level serial fast path");
    first.write8(0xFF01, 0xA5);
    second.write8(0xFF01, 0x5A);
    first.write8(0xFF02, 0x81);
    second.write8(0xFF02, 0x80);
    first.tick(512);
    check(first_endpoint.waiting_for_peer(),
          "TCP endpoint records an outstanding bit before serial reset");
    first.write8(0xFF02, 0x81);
    check(first_endpoint.waiting_for_peer(),
          "a normal SC rewrite preserves an in-flight TCP bit request");
    first.serial_port().reset_link();
    check(!first_endpoint.waiting_for_peer(),
          "explicit link reset cancels an obsolete TCP bit request");
    second.serial_port().reset_link();
    check(!first.serial_port().transfer_active(),
          "peer serial reset discards a partial external byte");
    // Let both channels consume the abandoned response and ordered reset
    // markers before the next guest arms SC. This is the same idle polling
    // cadence used by the desktop frontend between retries.
    for (unsigned attempt = 0; attempt < 20; ++attempt) {
        first_endpoint.poll();
        second_endpoint.poll();
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
    check(first_endpoint.reset_acknowledgements() != 0 &&
              second_endpoint.reset_acknowledgements() != 0,
          "serial reset waits for both endpoints to acknowledge an idle link");

    first.write8(0xFF01, 0xA5);
    second.write8(0xFF01, 0x5A);
    first.write8(0xFF02, 0x81);
    second.write8(0xFF02, 0x81);
    for (unsigned cycle = 0; cycle < 20000; ++cycle) {
        first.tick(4);
        second.tick(4);
        // Match the desktop remote-link cadence (one network poll roughly
        // every 64 CPU cycles) instead of accidentally masking timing races
        // with a poll on every four-cycle tick.
        if ((cycle & 15U) == 0) {
            first_endpoint.poll();
            second_endpoint.poll();
        }
        if (!first.serial_port().transfer_active() &&
            !second.serial_port().transfer_active()) {
            break;
        }
    }
    check(first.read8(0xFF01) == 0x5A && second.read8(0xFF01) == 0xA5 &&
              !first.serial_port().transfer_active() &&
              !second.serial_port().transfer_active(),
          "TCP serial endpoint bridges a non-blocking loopback transfer");

    // A completed byte releases clock ownership. The join side must be able
    // to clock the following byte after receiving that release, which is the
    // sequence used by Pokémon when it re-enters the Cable Club after a
    // reset. Keep the host external for this transfer so the direction is
    // unambiguous.
    first.write8(0xFF01, 0x3C);
    second.write8(0xFF01, 0xC3);
    second.write8(0xFF02, 0x80);
    first.write8(0xFF02, 0x81);
    for (unsigned cycle = 0; cycle < 20000; ++cycle) {
        first.tick(4);
        second.tick(4);
        if ((cycle & 15U) == 0) {
            first_endpoint.poll();
            second_endpoint.poll();
        }
        if (!first.serial_port().transfer_active() &&
            !second.serial_port().transfer_active()) {
            break;
        }
    }
    check(first.read8(0xFF01) == 0xC3 && second.read8(0xFF01) == 0x3C &&
              !first.serial_port().transfer_active() &&
              !second.serial_port().transfer_active(),
          "TCP serial endpoint alternates clock ownership after release");

    // A Pokémon probe can rewrite SC while the first TCP response is still
    // in flight. Keep the transport cadence deliberately coarse here; the
    // re-armed transfer must consume that response instead of spinning on an
    // unmatched packet.
    first.write8(0xFF01, 0x96);
    second.write8(0xFF01, 0x69);
    second.write8(0xFF02, 0x80);
    first.write8(0xFF02, 0x81);
    first.tick(512);
    first.write8(0xFF02, 0x81);
    for (unsigned cycle = 0; cycle < 20000; ++cycle) {
        first.tick(4);
        second.tick(4);
        if ((cycle & 15U) == 0) {
            first_endpoint.poll();
            second_endpoint.poll();
        }
        if (!first.serial_port().transfer_active() &&
            !second.serial_port().transfer_active()) {
            break;
        }
    }
    check(first.read8(0xFF01) == 0x69 && second.read8(0xFF01) == 0x96 &&
              !first.serial_port().transfer_active() &&
              !second.serial_port().transfer_active(),
          "TCP endpoint recovers when SC is rewritten before a response");

    // Exercise a sustained alternating payload, which is the pattern used by
    // Pokémon's trade/battle data exchange after the initial probe. A longer
    // run catches ownership drift that only appears after many battle bytes;
    // the owner changes every byte and the network is still polled only once
    // per 64 CPU cycles.
    for (unsigned byte = 0; byte < 256; ++byte) {
        // The previous owner's completion callback queues clock_release on
        // its TCP channel. Give both endpoints a normal idle polling window
        // before arming the next byte. The join side now safely keeps an
        // early internal arm pending, but this cadence still models the
        // normal frame boundary used by the frontends.
        for (unsigned attempt = 0; attempt < 4; ++attempt) {
            first_endpoint.poll();
            second_endpoint.poll();
            std::this_thread::sleep_for(std::chrono::milliseconds(1));
        }
        const auto host_owns_clock = (byte & 1U) == 0;
        const auto first_value = static_cast<std::uint8_t>(0x30U + byte);
        const auto second_value = static_cast<std::uint8_t>(0xC0U + byte);
        first.write8(0xFF01, first_value);
        second.write8(0xFF01, second_value);
        if (host_owns_clock) {
            second.write8(0xFF02, 0x80);
            first.write8(0xFF02, 0x81);
        } else {
            first.write8(0xFF02, 0x80);
            second.write8(0xFF02, 0x81);
        }
        for (unsigned cycle = 0; cycle < 20000; ++cycle) {
            first.tick(4);
            second.tick(4);
            if ((cycle & 15U) == 0) {
                first_endpoint.poll();
                second_endpoint.poll();
            }
            if (!first.serial_port().transfer_active() &&
                !second.serial_port().transfer_active()) {
                break;
            }
        }
        check(first.read8(0xFF01) == second_value &&
                  second.read8(0xFF01) == first_value &&
                  !first.serial_port().transfer_active() &&
                  !second.serial_port().transfer_active(),
              "TCP endpoint preserves alternating link payload bytes");
    }
    first_endpoint.detach();
    second_endpoint.detach();
}

void test_packet_channel_deferred_request_timeout() {
    QueuePacketChannel host_channel;
    QueuePacketChannel join_channel;
    host_channel.connect_to(join_channel);
    join_channel.connect_to(host_channel);
    gameboy::MemoryBus host{gameboy::Cartridge{test_rom()}};
    gameboy::MemoryBus join{gameboy::Cartridge{test_rom()}};
    gameboy::TcpSerialEndpoint host_endpoint;
    gameboy::TcpSerialEndpoint join_endpoint;
    host_endpoint.set_arbitration_priority(true);
    join_endpoint.set_arbitration_priority(false);
    host_endpoint.attach(host.serial_port(), host_channel,
                         UINT64_C(0x1111111111111111));
    join_endpoint.attach(join.serial_port(), join_channel,
                         UINT64_C(0x1111111111111111));
    for (unsigned attempt = 0; attempt < 12; ++attempt) {
        host_endpoint.poll();
        join_endpoint.poll();
    }

    // The host starts a byte while the peer has not armed SC. The request is
    // deferred briefly to cover normal frame skew, then must be completed as
    // a retryable not-ready response rather than leaving the host blocked
    // forever behind one pending packet.
    host.write8(0xFF01, 0xA5);
    host.write8(0xFF02, 0x81);
    host.tick(512);
    join_endpoint.poll();
    check(host_endpoint.waiting_for_peer() &&
              join_endpoint.deferred_request_polls() != 0,
          "inactive peer request is deferred at the cable boundary");
    for (unsigned attempt = 0; attempt < 260; ++attempt) {
        join_endpoint.poll();
        host_endpoint.poll();
        if (!host_endpoint.waiting_for_peer()) break;
    }
    check(!host_endpoint.waiting_for_peer() &&
              join_endpoint.responses_sent() != 0,
          "deferred request timeout releases a stalled serial sender");
    host_endpoint.detach();
    join_endpoint.detach();
}

void test_packet_endpoint_disconnect_resets_serial() {
    QueuePacketChannel channel;
    QueuePacketChannel peer;
    channel.connect_to(peer);
    peer.connect_to(channel);
    gameboy::MemoryBus bus{gameboy::Cartridge{test_rom()}};
    gameboy::TcpSerialEndpoint endpoint;
    endpoint.set_arbitration_priority(true);
    endpoint.attach(bus.serial_port(), channel, UINT64_C(0x1234));
    bus.write8(0xFF01, 0xA5);
    bus.write8(0xFF02, 0x81);
    check(bus.serial_port().transfer_active(),
          "remote serial endpoint can have an active transfer before disconnect");
    endpoint.detach();
    check(!bus.serial_port().transfer_active() &&
              !bus.serial_port().internal_clock() &&
              !bus.serial_port().has_endpoint(),
          "detaching a remote endpoint resets the emulated serial port");

    QueuePacketChannel failed_channel;
    QueuePacketChannel failed_peer;
    failed_channel.connect_to(failed_peer);
    failed_peer.connect_to(failed_channel);
    gameboy::MemoryBus failed_bus{gameboy::Cartridge{test_rom()}};
    gameboy::TcpSerialEndpoint failed_endpoint;
    failed_endpoint.set_arbitration_priority(true);
    failed_endpoint.attach(failed_bus.serial_port(), failed_channel,
                           UINT64_C(0x5678));
    failed_bus.write8(0xFF01, 0x5A);
    failed_bus.write8(0xFF02, 0x81);
    failed_channel.fail();
    failed_endpoint.poll();
    check(!failed_bus.serial_port().transfer_active() &&
              !failed_endpoint.waiting_for_peer(),
          "a failed transport aborts an in-flight serial transfer");
    failed_endpoint.detach();
}

void test_tcp_serial_endpoint_rejects_mismatched_rom() {
    gameboy::TcpLinkChannel server;
    gameboy::TcpLinkChannel client;
    if (!server.listen(0) || server.local_port() == 0) return;
    if (!client.connect("127.0.0.1", server.local_port())) return;
    for (unsigned attempt = 0;
         attempt < 100 &&
         (server.state() != gameboy::TcpLinkChannel::State::connected ||
          client.state() != gameboy::TcpLinkChannel::State::connected);
         ++attempt) {
        server.poll();
        client.poll();
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
    if (server.state() != gameboy::TcpLinkChannel::State::connected ||
        client.state() != gameboy::TcpLinkChannel::State::connected) {
        return;
    }
    gameboy::MemoryBus first{gameboy::Cartridge{test_rom()}};
    gameboy::MemoryBus second{gameboy::Cartridge{test_rom()}};
    gameboy::TcpSerialEndpoint first_endpoint;
    gameboy::TcpSerialEndpoint second_endpoint;
    first_endpoint.set_arbitration_priority(true);
    second_endpoint.set_arbitration_priority(false);
    first_endpoint.attach(first.serial_port(), client, 0x1111111111111111ULL);
    second_endpoint.attach(second.serial_port(), server, 0x2222222222222222ULL);
    for (unsigned attempt = 0; attempt < 100; ++attempt) {
        first_endpoint.poll();
        second_endpoint.poll();
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
    check(first_endpoint.peer_hello_seen() &&
              second_endpoint.peer_hello_seen() &&
              !first_endpoint.peer_compatible() &&
              !second_endpoint.peer_compatible() &&
              !first_endpoint.peer_ready_for_link() &&
              !second_endpoint.peer_ready_for_link(),
          "TCP endpoint rejects a mismatched ROM fingerprint");
}


} // namespace

int main() {
    test_serial_transfer();
    test_link_compatibility_profiles();
    test_serial_link_cable();
    test_cgb_fast_serial_starts_on_divider_subperiod();
    test_serial_save_state_round_trip();
    test_external_serial_save_state_after_peer_edge();
    test_sgb2_local_cable_save_state();
    test_serial_link_interrupt_handshake();
    test_serial_link_interrupt_rearm();
    test_serial_link_asymmetric_scheduling();
    test_link_session_lifecycle();
    test_link_session_timeout_and_retry();
    test_link_session_core_neutral_endpoint();
    test_link_transport_framing();
    test_packet_channel_endpoint_contract();
    test_packet_channel_handoff_race();
    test_packet_channel_deferred_request_timeout();
    test_packet_endpoint_disconnect_resets_serial();
    test_packet_session_and_request_ordering();
    test_packet_retransmission_after_dropped_frames();
    test_packet_fault_recovery_and_reconnect();
    test_packet_epoch_commit_and_reset_ordering();
    test_packet_sustained_transfer_soak();
    test_packet_channel_rejects_profile_mismatch();
    test_tcp_link_channel_loopback();
    test_tcp_link_channel_pending_connect();
    test_tcp_serial_endpoint_disconnect_mid_transfer();
    test_tcp_serial_endpoint_simultaneous_disconnect_and_reconnect();
    test_tcp_serial_endpoint_loopback();
    test_tcp_serial_endpoint_rejects_mismatched_rom();
    return failures == 0 ? 0 : 1;
}
