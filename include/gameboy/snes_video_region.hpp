#pragma once

#include <cstdint>

namespace gameboy {

enum class SnesVideoRegion : std::uint8_t { ntsc, pal };

constexpr std::uint64_t snes_master_hz(SnesVideoRegion region) noexcept {
    return region == SnesVideoRegion::pal ? 21'281'370 : 21'477'273;
}

constexpr unsigned snes_field_lines(SnesVideoRegion region) noexcept {
    return region == SnesVideoRegion::pal ? 312 : 262;
}

// Region codes used by the SGB program images and the portable builder.
constexpr SnesVideoRegion sgb_program_region(std::uint8_t code) noexcept {
    return code == 0x02 ? SnesVideoRegion::pal : SnesVideoRegion::ntsc;
}

} // namespace gameboy
