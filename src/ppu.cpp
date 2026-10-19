#include "gameboy/ppu.hpp"

#include "gameboy/hardware_model.hpp"

#include <algorithm>
#include <array>

namespace gameboy {
namespace {
constexpr std::array<std::uint32_t, 4> dmg_colors{
    0xFFFFFFFF, 0xFFAAAAAA, 0xFF555555, 0xFF000000,
};
constexpr std::array<std::uint16_t, 16> default_sgb_palettes{
    0x7FFF, 0x5294, 0x294A, 0x0000,
    0x7FFF, 0x5294, 0x294A, 0x0000,
    0x7FFF, 0x5294, 0x294A, 0x0000,
    0x7FFF, 0x5294, 0x294A, 0x0000,
};
} // namespace

Ppu::Ppu()
    : cgb_vram_(std::make_unique<std::array<std::uint8_t, 0x2000>>()),
      framebuffer_(std::make_unique<Framebuffer>()),
      sgb_ram_palettes_(std::make_unique<std::array<std::uint16_t, 0x800>>()),
      sgb_attribute_files_(
          std::make_unique<std::array<std::uint8_t, 0x2D * 90>>()),
      sgb_border_tiles_(std::make_unique<std::array<std::uint8_t, 0x2000>>()),
      sgb_border_pct_(std::make_unique<std::array<std::uint8_t, 0x1000>>()),
      sgb_sound_data_(std::make_unique<std::array<std::uint8_t, 0x1000>>()),
      sgb_framebuffer_(std::make_unique<SgbFramebuffer>()),
      sgb_last_complete_viewport_(std::make_unique<Framebuffer>()),
      sgb_border_opaque_(std::make_unique<SgbViewportMask>()),
      sgb_screen_buffer_(
          std::make_unique<std::array<std::uint8_t, screen_width * screen_height>>()) {
    framebuffer_->fill(dmg_colors[0]);
    *sgb_last_complete_viewport_ = *framebuffer_;
    cgb_bg_palette_.fill(0xFF);
    cgb_object_palette_.fill(0xFF);
    object_pixel_active_index_.fill(0xFF);
    refresh_sgb_palette_cache();
    trace_window_state("construct");
}

void Ppu::set_cgb_mode(const bool enabled) noexcept {
    cgb_mode_ = enabled;
    if (enabled) cgb_hardware_ = true;
}

void Ppu::set_cgb_hardware(const bool enabled) noexcept {
    cgb_hardware_ = enabled;
    scy_pending_ = 0;
    scy_pending_delay_ = 0;
    scy_pending_valid_ = false;
}

void Ppu::set_cgb_late_revision(const bool enabled) noexcept {
    cgb_late_revision_ = enabled;
}

void Ppu::set_sgb_mode(const bool enabled) noexcept {
    sgb_mode_ = enabled;
    sgb_lcd_frozen_ = false;
    sgb_lcd_restart_frames_ = 0;
    *sgb_last_complete_viewport_ = *framebuffer_;
    sgb_border_cache_valid_ = false;
    ++sgb_border_revision_;
    sgb_sound_data_->fill(0);
    sgb_sound_transfer_revision_ = 0;
    sgb_sound_request_.fill(0);
    sgb_sound_request_revision_ = 0;
    if (!enabled) {
        // A transfer command cannot complete after the SGB adapter is
        // detached. Do not let a stale countdown leak into a later state.
        sgb_transfer_ = SgbTransfer::none;
        sgb_transfer_countdown_ = 0;
        sgb_border_loading_ = false;
        return;
    }
    // SGB starts with the same four neutral colors as a DMG until the game
    // sends its first PAL command.
    sgb_palettes_ = default_sgb_palettes;
    refresh_sgb_palette_cache();
    sgb_attributes_.fill(0);
    sgb_ram_palettes_->fill(0);
    sgb_attribute_files_->fill(0);
    sgb_border_tiles_->fill(0);
    sgb_border_pct_->fill(0);
    sgb_border_transferred_ = false;
    sgb_border_loading_ = false;
    sgb_screen_buffer_->fill(0);
    sgb_transfer_ = SgbTransfer::none;
    sgb_transfer_countdown_ = 0;
    sgb_mask_mode_ = 0;
}

std::uint64_t Ppu::debug_sgb_border_revision() const noexcept {
    return sgb_border_revision_;
}

std::uint8_t Ppu::debug_read_sgb_sound_data(
    const std::uint16_t offset) const noexcept {
    return offset < sgb_sound_data_->size() ? (*sgb_sound_data_)[offset] : 0xFF;
}

std::uint64_t Ppu::debug_sgb_sound_transfer_revision() const noexcept {
    return sgb_sound_transfer_revision_;
}

bool Ppu::cgb_mode() const noexcept { return cgb_mode_; }

void Ppu::set_dmg_palette(const DmgPalette& palette) noexcept {
    dmg_palette_ = palette;
}

void Ppu::initialize_post_boot_phase(const HardwareModel model,
                                    const std::array<std::uint8_t, 48>& header_logo) noexcept {
    // The post-boot register image writes SCX while the LCD is still off,
    // but that initialization write must not look like a cartridge's
    // deliberate pre-startup SCX timing probe.
    scx_hblank_request_early_ = false;
    startup_scx_if_read_race_ = false;
    set_sgb_mode(model == HardwareModel::sgb || model == HardwareModel::sgb2);
    if (model == HardwareModel::dmg || model == HardwareModel::mgb ||
        model == HardwareModel::sgb || model == HardwareModel::sgb2) {
        if (model == HardwareModel::dmg || model == HardwareModel::mgb) {
            // Expand the loaded cartridge's logo into 2x monochrome pixels.
            // Derive the image from its header; no fixed cartridge artwork is
            // stored in the emulator. Each nibble supplies two identical rows.
            unsigned target = 0x10;
            for (const auto byte : header_logo) {
                for (const unsigned shift : {4U, 0U}) {
                    unsigned pixels = 0;
                    for (int bit = 3; bit >= 0; --bit)
                        pixels = (pixels << 2) | (((byte >> (shift + bit)) & 1U) ? 3U : 0U);
                    for (unsigned row = 0; row < 2; ++row) {
                        vram_[target++] = static_cast<std::uint8_t>(pixels);
                        vram_[target++] = 0;
                    }
                }
            }
            for (unsigned tile = 0; tile < 12; ++tile) {
                vram_[0x1904 + tile] = static_cast<std::uint8_t>(tile + 1);
                vram_[0x1924 + tile] = static_cast<std::uint8_t>(tile + 13);
            }
            vram_[0x1910] = 25;
        }
        // Later monochrome boot ROMs leave the registered-trademark tile at
        // $8190. The emulator skips the boot ROM, so reproduce that observable
        // post-boot VRAM state explicitly.
        constexpr std::array<std::uint8_t, 16> trademark_tile{
            0x3C, 0x00, 0x42, 0x00, 0xB9, 0x00, 0xA5, 0x00,
            0xB9, 0x00, 0xA5, 0x00, 0x42, 0x00, 0x3C, 0x00,
        };
        std::copy(trademark_tile.begin(), trademark_tile.end(),
                  vram_.begin() + 0x190);
    }
    if (is_cgb_hardware(model)) {
        bg_palette_index_ = 0x88;
        object_palette_index_ = 0x90;
        // Original color boots hand off during VBlank. Native CGB mode and
        // monochrome compatibility take different final boot paths.
        ly_ = cgb_mode_ ? 144 : 148;
        dot_ = (cgb_mode_ ? 168U : 356U) + (is_agb_hardware(model) ? 4U : 0U);
        mode_ = stat_mode_ = 1;
        coincidence_ = false;
        lcd_startup_ = false;
        static_cast<void>(update_stat_line());
        return;
    }
    if (model != HardwareModel::dmg0) return;

    // The original DMG boot ROM hands control to the cartridge near the end
    // of a frame, unlike later DMG/MGB boot ROM revisions.
    ly_ = 145;
    dot_ = 200;
    mode_ = 1;
    stat_mode_ = 1;
    coincidence_ = ly_ == lyc_;
    lcd_startup_ = false;
    static_cast<void>(update_stat_line());
}

std::uint8_t Ppu::debug_read_sgb_border_tile(
    const std::uint16_t offset) const noexcept {
    return offset < sgb_border_tiles_->size() ? (*sgb_border_tiles_)[offset]
                                              : 0xFF;
}

std::uint8_t Ppu::debug_read_sgb_border_pct(
    const std::uint16_t offset) const noexcept {
    return offset < sgb_border_pct_->size() ? (*sgb_border_pct_)[offset] : 0xFF;
}

std::uint16_t Ppu::debug_read_sgb_palette(
    const std::uint16_t index) const noexcept {
    return index < sgb_ram_palettes_->size() ? (*sgb_ram_palettes_)[index] : 0;
}

std::uint16_t Ppu::debug_read_sgb_active_palette(
    const std::uint8_t index) const noexcept {
    return index < sgb_palettes_.size() ? sgb_palettes_[index] : 0;
}

std::uint8_t Ppu::debug_read_sgb_attribute(const std::uint8_t x,
                                           const std::uint8_t y) const noexcept {
    return x < 20 && y < 18 ? sgb_attributes_[x + y * 20] : 0xFF;
}

std::uint8_t Ppu::sgb_mask_mode() const noexcept { return sgb_mask_mode_; }

std::uint8_t Ppu::read_vram(const std::uint16_t address) const noexcept {
    if (lcd_enabled() && (stat_mode_ == 3 || mode_ == 3)) {
        return 0xFF;
    }
    const auto& bank = cgb_mode_ && vram_bank_ != 0 ? *cgb_vram_ : vram_;
    return bank[address - 0x8000];
}

void Ppu::write_vram(const std::uint16_t address,
                     const std::uint8_t value) noexcept {
    // VRAM arbitration follows the internal pixel-transfer state.  On the
    // one-dot handoff where STAT still reports mode 2, the fetcher has already
    // claimed VRAM and a CPU write is ignored.
    if (!lcd_enabled() || (mode_ != 3 && stat_mode_ != 3)) {
        auto& bank = cgb_mode_ && vram_bank_ != 0 ? *cgb_vram_ : vram_;
        bank[address - 0x8000] = value;
    }
}

std::uint8_t Ppu::cpu_read_vram(const std::uint16_t address,
                                 const bool double_speed) const noexcept {
    // Native CPU access still reaches VRAM at the ordinary dot-80 handoff.
    // On the shortened startup line this window exists only at normal speed.
    // Direct/debug accesses keep the established internal arbitration rule.
    if (cgb_mode_ && dot_ == 80 && stat_mode_ == 3 &&
        ((!lcd_startup_ && mode_ == 2) ||
         (lcd_startup_ && !double_speed && mode_ == 3))) {
        const auto& bank = vram_bank_ != 0 ? *cgb_vram_ : vram_;
        return bank[address - 0x8000];
    }
    return read_vram(address);
}

void Ppu::cpu_write_vram(const std::uint16_t address,
                         const std::uint8_t value,
                         const bool double_speed) noexcept {
    // A CPU write that completes on the mode-2-to-mode-3 handoff still
    // reaches VRAM on DMG-family and native CGB hardware. Direct writes follow
    // the internal mode-3 arbitration boundary used by diagnostics.
    const auto mode_transition_write = (!cgb_hardware_ || cgb_mode_) && !lcd_startup_ &&
                                       dot_ == 80 &&
                                       mode_ == 2 && stat_mode_ == 3;
    const auto startup_write = cgb_mode_ && lcd_startup_ && !double_speed &&
                               dot_ == 80 && mode_ == 3 && stat_mode_ == 3;
    if (!lcd_enabled() || (mode_ != 3 && stat_mode_ != 3) ||
        mode_transition_write || startup_write) {
        auto& bank = cgb_mode_ && vram_bank_ != 0 ? *cgb_vram_ : vram_;
        bank[address - 0x8000] = value;
    }
}

void Ppu::dma_write_vram(const std::uint16_t address,
                         const std::uint8_t value) noexcept {
    auto& bank = cgb_mode_ && vram_bank_ != 0 ? *cgb_vram_ : vram_;
    bank[address - 0x8000] = value;
}

std::uint8_t Ppu::debug_read_vram(const std::uint8_t bank,
                                  const std::uint16_t offset) const noexcept {
    if (offset >= 0x2000) return 0xFF;
    return bank != 0 && cgb_mode_ ? (*cgb_vram_)[offset] : vram_[offset];
}

std::uint8_t Ppu::debug_read_oam(const std::uint8_t offset) const noexcept {
    return offset < oam_.size() ? oam_[offset] : 0xFF;
}

void Ppu::debug_write_oam(const std::uint8_t offset,
                          const std::uint8_t value) noexcept {
    if (offset < oam_.size()) oam_[offset] = value;
}

std::uint8_t Ppu::debug_read_cgb_bg_palette(
    const std::uint8_t index) const noexcept {
    return index < cgb_bg_palette_.size() ? cgb_bg_palette_[index] : 0xFF;
}

std::uint8_t Ppu::debug_read_cgb_object_palette(
    const std::uint8_t index) const noexcept {
    return index < cgb_object_palette_.size() ? cgb_object_palette_[index] : 0xFF;
}

void Ppu::debug_write_vram(const std::uint8_t bank,
                           const std::uint16_t offset,
                           const std::uint8_t value) noexcept {
    if (offset >= 0x2000) return;
    auto& memory = bank != 0 && cgb_mode_ ? *cgb_vram_ : vram_;
    memory[offset] = value;
}

std::uint8_t Ppu::read_oam(const std::uint16_t address) const noexcept {
    if (lcd_enabled() &&
        (stat_mode_ == 2 || mode_ == 2 || mode_ == 3)) {
        return 0xFF;
    }
    return oam_[address - 0xFE00];
}

void Ppu::write_oam(const std::uint16_t address,
                    const std::uint8_t value) noexcept {
    // DMG hardware accepts a write on the internal mode 2-to-3 handoff dot,
    // even though reads remain blocked throughout the transition.
    const auto mode_transition_write = !lcd_startup_ && dot_ == 80;
    if (!lcd_enabled() || (mode_ != 2 && mode_ != 3) ||
        mode_transition_write) {
        oam_[address - 0xFE00] = value;
    }
}

void Ppu::dma_write_oam(const unsigned offset, const std::uint8_t value) noexcept {
    if (offset < oam_.size()) {
        oam_[offset] = value;
    }
}

bool Ppu::handles_register(const std::uint16_t address) noexcept {
    return (address >= 0xFF40 && address <= 0xFF45) ||
           (address >= 0xFF47 && address <= 0xFF4B) || address == 0xFF4F ||
           (address >= 0xFF68 && address <= 0xFF6B);
}

std::uint8_t Ppu::read_register(const std::uint16_t address) const noexcept {
    switch (address) {
    case 0xFF40: return lcdc_;
    case 0xFF41:
        return static_cast<std::uint8_t>(
            0x80 | stat_select_ | (coincidence_ ? 0x04 : 0) |
            (lcd_enabled() ? mode_ : 0));
    case 0xFF42: return scy_;
    case 0xFF43: return scx_;
    case 0xFF44: return visible_ly();
    case 0xFF45: return lyc_;
    case 0xFF47: return bg_palette_;
    case 0xFF48: return object_palette_0_;
    case 0xFF49: return object_palette_1_;
    case 0xFF4A: return window_y_;
    case 0xFF4B: return window_x_;
    case 0xFF4F:
        return cgb_hardware_ ? static_cast<std::uint8_t>(0xFE | vram_bank_)
                             : 0xFF;
    case 0xFF68:
        return cgb_hardware_
                   ? static_cast<std::uint8_t>(0x40 | bg_palette_index_)
                   : 0xFF;
    case 0xFF69:
        return cgb_mode_ && mode_ != 3
                   ? cgb_bg_palette_[bg_palette_index_ & 0x3F]
                   : 0xFF;
    case 0xFF6A:
        return cgb_hardware_
                   ? static_cast<std::uint8_t>(0x40 | object_palette_index_)
                   : 0xFF;
    case 0xFF6B:
        return cgb_mode_ && mode_ != 3
                   ? cgb_object_palette_[object_palette_index_ & 0x3F]
                   : 0xFF;
    default: return 0xFF;
    }
}

bool Ppu::write_register(const std::uint16_t address,
                         const std::uint8_t value, const std::uint64_t clock) noexcept {
    switch (address) {
    case 0xFF40: {
        if (sgb_lcd_sink_ && sgb_mode_ && ((lcdc_ ^ value) & 0x80))
            sgb_lcd_sink_(sgb_lcd_context_, clock, 161, 0, (value >> 7) & 1U);
        const auto was_enabled = lcd_enabled();
        if (sgb_mode_ && was_enabled && (value & 0x80U) == 0) {
            sgb_lcd_frozen_ = true;
            sgb_lcd_restart_frames_ = 0;
        }
        const auto window_was_enabled = (lcdc_ & 0x20) != 0;
        const auto object_was_enabled = (lcdc_ & 0x02) != 0;
        if (window_was_enabled && (value & 0x20) == 0) {
            if (using_window_) {
                if (window_source_x_ != 0 && window_source_x_ <= 2) {
                    // The first window tile can still be queued before its
                    // hidden left-side pixels have been emitted. Clamp the
                    // rewind point instead of allowing unsigned underflow.
                    const auto activation_x = output_x_ > window_source_x_
                                                  ? output_x_ - window_source_x_
                                                  : 0U;
                    for (auto x = activation_x; x < output_x_; ++x) {
                        const auto offset = static_cast<std::size_t>(ly_) *
                                                screen_width + x;
                        (*framebuffer_)[offset] =
                            compose_pixel(x, background_pixel_at_screen(x));
                    }
                    resume_background_fetch();
                    const auto source_offset =
                        static_cast<unsigned>(scx_ & 7U) + output_x_;
                    fetcher_tile_index_ = static_cast<std::uint8_t>(
                        source_offset / 8U);
                    scroll_discard_ = static_cast<std::uint8_t>(
                        source_offset & 7U);
                } else if (window_source_x_ == 0 &&
                           (output_x_ & 7U) == 0) {
                    resume_background_fetch();
                    window_glitch_x_ = output_x_;
                    window_glitch_pending_ = true;
                } else {
                    window_disable_pending_ = true;
                    window_disable_source_x_ = static_cast<std::uint16_t>(
                        (window_source_x_ + 7U) & ~7U);
                    if (output_x_ == 0 && window_source_x_ != 0) {
                        window_disable_source_x_ = static_cast<std::uint16_t>(
                            window_disable_source_x_ + 8U);
                    }
                }
            } else if (stat_mode_ == 3 && window_y_triggered_ &&
                       window_x_ <= 166 && window_activation_count_ == 0) {
                const auto window_start = std::max(0, static_cast<int>(window_x_) - 7);
                if (window_start <= static_cast<int>(output_x_) + 7) {
                    window_trigger_x_ = static_cast<std::uint8_t>(
                        std::max(window_start,
                                 static_cast<int>(output_x_) + 1));
                    window_trigger_pending_ = true;
                }
            }
        }
        lcdc_ = value;
        trace_window_state("lcdc_write");
        if (object_was_enabled && (value & 0x02) == 0) {
            // A fetch can have populated the object FIFO before the PPU has
            // reached its cancellation boundary. Remove only those sprites;
            // already-emitted pixels are restored to the background.
            const auto cancelled = pending_sprite_mask_;
            for (unsigned x = 0; x < screen_width; ++x) {
                const auto source = object_pixels_[x].oam_index;
                if (!object_pixels_[x].valid || source >= 40 ||
                    (cancelled & (std::uint64_t{1} << source)) == 0 ||
                    object_pixel_deadlines_[x] == 0) {
                    continue;
                }
                // Invalidate the queued object before recomposing the pixel.
                // compose_pixel() consults object_pixels_, so doing this in
                // the opposite order would redraw the very OBJ pixel that
                // the LCDC write is meant to cancel.
                object_pixels_[x].valid = false;
                object_pixel_deadlines_[x] = 0;
                deactivate_object_pixel(x);
                if (x < output_x_) {
                    (*framebuffer_)[static_cast<std::size_t>(ly_) * screen_width +
                                     x] = compose_pixel(
                        x, emitted_background_[x]);
                }
            }
            pending_sprite_mask_ = 0;
            rendered_sprite_mask_ &= ~cancelled;
            pending_sprite_deadlines_.fill(0);
            render_sprite_deadlines_.fill(0);
            // Disabling OBJ leaves the fetcher in its bus handoff phase for
            // eight dots before background output can resume.
            sprite_delay_ = static_cast<std::uint8_t>(sprite_delay_ + 8);
        }
        if (was_enabled && !lcd_enabled()) {
            dot_ = 0;
            ly_ = 0;
            mode_ = 0;
            stat_mode_ = 0;
            lcd_restart_pending_ = true;
            mode3_end_dot_ = 252;
            window_line_ = 0;
            window_y_triggered_ = false;
            window_rendered_this_line_ = false;
            background_fifo_size_ = 0;
            line_sprite_count_ = 0;
            output_x_ = 0;
            using_window_ = false;
            window_disable_pending_ = false;
            window_disable_source_x_ = 0;
            window_trigger_pending_ = false;
            window_trigger_x_ = 0;
            lcd_startup_ = false;
            startup_scx_if_read_race_ = false;
            frame_ready_ = false;
            framebuffer_->fill(dmg_colors[0]);
            return false;
        }
        if (!was_enabled && lcd_enabled()) {
            const auto restarting_lcd = lcd_restart_pending_;
            if (sgb_lcd_frozen_) sgb_lcd_restart_frames_ = 0;
            dot_ = 0;
            ly_ = 0;
            mode_ = 0;
            stat_mode_ = 0;
            lcd_restart_pending_ = false;
            window_line_ = 0;
            window_rendered_this_line_ = false;
            coincidence_ = ly_ == lyc_;
            lcd_startup_ = true;
            begin_visible_line();
            // LCD startup reports mode 0 through the CPU-visible STAT bits,
            // but that state is not a real HBlank period. A HBlank-only
            // source must wait for the startup transfer to finish; other
            // STAT sources retain the normal edge behavior.
            if (restarting_lcd && (stat_select_ & 0x78) == 0x08) {
                stat_line_ = false;
                return false;
            }
        }
        break;
    }
    case 0xFF41: stat_select_ = static_cast<std::uint8_t>(value & 0x78); break;
    case 0xFF42:
        if (cgb_hardware_) {
            // CGB/AGB expose SCY two T-cycles after the CPU write. Coalesce
            // writes in the same delay window, as the hardware's latch does.
            scy_pending_ = value;
            scy_pending_delay_ = 2;
            scy_pending_valid_ = true;
        } else {
            scy_ = value;
        }
        break;
    case 0xFF43:
        scx_ = value;
        if (!lcd_enabled()) scx_hblank_request_early_ = true;
        if (!cgb_hardware_ && lcd_startup_ && (value & 7U) == 3U) {
            startup_scx_if_read_race_ = true;
        }
        // A DMG SCX write during the last few dots of OAM scan delays the
        // following pixel-transfer pipeline. This is observable at the
        // mode-0 STAT edge; writes earlier in mode 2 and writes during mode 3
        // do not use this late-start path.
        if (!cgb_hardware_ && lcd_enabled() && !lcd_startup_ &&
            ((stat_mode_ == 2 && dot_ >= 72 && dot_ < 80) ||
             (mode_ == 2 && stat_mode_ == 3 && dot_ == 80))) {
            const auto fine_scroll = static_cast<unsigned>(value & 7U);
            const auto late_phase_delay =
                fine_scroll == 7
                    ? 8U
                    : (fine_scroll >= 3 && fine_scroll <= 6 ? 4U : 0U);
            const auto delay = static_cast<std::uint8_t>(
                64U + late_phase_delay);
            scx_if_read_race_ = true;
            if (mode_ == 2 && stat_mode_ == 3 && dot_ == 80) {
                startup_delay_ = static_cast<std::uint8_t>(startup_delay_ + delay);
            } else {
                scx_mode3_delay_ = delay;
            }
        }
        // DMG's early mode-2 SCX phase groups (1/2 and 5/6) expose their
        // HBlank request before the final visible pixel is completed.
        if (!cgb_hardware_ && lcd_enabled() && !lcd_startup_ &&
            stat_mode_ == 2 && dot_ < 80 &&
            ((value & 7U) == 1U || (value & 7U) == 2U ||
             (value & 7U) == 5U || (value & 7U) == 6U)) {
            scx_hblank_request_early_ = true;
        }
        break;
    case 0xFF44: break; // LY is read-only.
    case 0xFF45:
        lyc_ = value;
        if (lcd_enabled()) {
            if (!cgb_hardware_ && ly_ == 153) {
                coincidence_ = dot_ >= 12 ? lyc_ == 0
                    : (dot_ >= 4 && dot_ < 8 && lyc_ == 153);
            } else if (cgb_mode_ && ly_ == 153 && dot_ >= 9) {
                coincidence_ = lyc_ == 0;
            } else coincidence_ = ly_ == lyc_;
        }
        break;
    case 0xFF47: bg_palette_ = value; break;
    case 0xFF48: object_palette_0_ = value; break;
    case 0xFF49: object_palette_1_ = value; break;
    case 0xFF4A: window_y_ = value; break;
    case 0xFF4B: {
        const auto new_window_start = static_cast<int>(value) - 7;
        auto cancelled_early_window_handoff = false;
        const auto wx6_edge_phase_update = using_window_ && output_x_ < 8 &&
                                           window_x_ == 6 && value >= 7;
        const auto wx6_retarget = wx6_edge_phase_update && value >= 15;
        if (window_glitch_applied_ &&
            output_x_ <= static_cast<unsigned>(window_glitch_applied_x_) + 3) {
            const auto applied_x =
                static_cast<unsigned>(window_glitch_applied_x_);
            const auto affected_pixels = output_x_ - applied_x;
            if (affected_pixels <= 2) {
                const auto offset = static_cast<std::size_t>(ly_) *
                                        screen_width + applied_x;
                (*framebuffer_)[offset] = window_glitch_restore_color_;
                if (background_fifo_size_ != 0) {
                    const auto last_x = static_cast<unsigned>(output_x_ - 1);
                    if (last_x != applied_x) {
                        (*framebuffer_)[static_cast<std::size_t>(ly_) *
                                            screen_width + last_x] =
                            compose_pixel(last_x, pop_background_pixel());
                    } else {
                        static_cast<void>(pop_background_pixel());
                    }
                    ++window_source_x_;
                }
            } else {
                for (auto x = applied_x;
                     x < output_x_ && background_fifo_size_ != 0; ++x) {
                    const auto background = pop_background_pixel();
                    const auto offset = static_cast<std::size_t>(ly_) *
                                            screen_width + x;
                    (*framebuffer_)[offset] = compose_pixel(x, background);
                    ++window_source_x_;
                }
            }
        }
        window_glitch_applied_ = false;
        window_glitch_pending_ = false;
        if (using_window_ && new_window_start >= output_x_ &&
            new_window_start < static_cast<int>(screen_width)) {
            const auto pixels_until_target = static_cast<unsigned>(
                new_window_start - static_cast<int>(output_x_));
            // A WX write during the WX=6 edge-phase handoff is a comparator
            // retime, not the ordinary one-pixel window glitch; applying the
            // generic color-zero insertion would replace a real queued pixel.
            if (!wx6_edge_phase_update &&
                ((window_source_x_ + pixels_until_target) & 7U) == 0) {
                window_glitch_x_ = static_cast<std::uint8_t>(new_window_start);
                window_glitch_pending_ = true;
            }
        } else if (using_window_ && new_window_start <
                   static_cast<int>(output_x_) &&
                   output_x_ < 8 && window_x_ == 6 && value < 6) {
            // A WX write that moves the comparator behind the first few
            // visible pixels cancels the in-flight window handoff. The
            // already-emitted prefix remains window data; subsequent pixels
            // resume the background fetch pipeline.
            // At WX=6 the window fetch is a special one-dot handoff at the
            // left edge.  A write to another off-screen-left WX during that
            // handoff cancels the window before its first visible pixel;
            // waiting for the queued tile boundary would leak a prefix of
            // window data and leave the background fetcher one pixel late.
            window_disable_pending_ = true;
            window_disable_source_x_ = 8;
            resume_background_fetch();
            cancelled_early_window_handoff = true;
        } else if (!using_window_ && window_trigger_pending_ &&
                   new_window_start < static_cast<int>(output_x_) &&
                   window_trigger_x_ >=
                       static_cast<unsigned>(output_x_) + 4U) {
            // The comparator can be moved behind the current pixel while a
            // retargeted window trigger is still queued.  If the compare
            // point is already within the handoff latency, the hardware
            // misses that activation for this line rather than starting the
            // window late.
            window_trigger_pending_ = false;
            window_retrigger_armed_ = false;
            // Keep the comparator inactive for the remainder of this line.
            // Line-end accounting ignores this sentinel when no window pixel
            // was rendered, so it does not consume a window row.
            window_activation_count_ = 1;
        }
        const auto comparator_start = std::max(0, new_window_start);
        if (wx6_retarget) {
            // Once the rewritten comparator is eight or more pixels into the
            // line, cancel the provisional x=0 handoff and arm a normal
            // trigger at the new comparator position. The current window row
            // is preserved; the cancelled attempt must not consume one.
            resume_background_fetch();
            window_activation_count_ = window_rendered_this_line_ ? 1 : 0;
            window_retrigger_armed_ = true;
            window_trigger_pending_ = true;
            window_trigger_x_ = static_cast<std::uint8_t>(new_window_start);
            if (new_window_start >= 0 && new_window_start <= 6) {
                // The provisional WX=6 handoff has already primed the
                // window FIFO.  On these near-edge retargets the first
                // comparator pixels remain background while the FIFO still
                // advances; retain the prefix length in the existing
                // disable-source scratch field.
                window_disable_source_x_ = static_cast<std::uint16_t>(
                    0x100U + static_cast<unsigned>(new_window_start));
            }
        } else if (wx6_edge_phase_update) {
            // During the WX=6 left-edge handoff the in-flight tile has
            // already been selected, but its source column is still mutable.
            // Retiming every part of that queued fetch keeps the first
            // visible pixel and subsequent tile boundary aligned with
            // hardware (WX=7.. values select columns 0, 7, 6, ...).
            const auto source = static_cast<std::uint8_t>((7U - value) & 7U);
            window_source_x_ = source;
            window_fetch_start_x_ = source;
            if (fetched_window_) fetched_source_x_ = source;
            if (new_window_start >= 0 && new_window_start <= 6) {
                window_disable_source_x_ = static_cast<std::uint16_t>(
                    0x100U + static_cast<unsigned>(new_window_start));
            }
        }
        if (!cancelled_early_window_handoff &&
            window_activation_count_ != 0 &&
            comparator_start >= static_cast<int>(output_x_) &&
            comparator_start < static_cast<int>(screen_width)) {
            window_retrigger_armed_ = true;
        }
        window_x_ = value;
        trace_window_state("wx_write");
        break;
    }
    case 0xFF4F:
        if (cgb_hardware_) vram_bank_ = static_cast<std::uint8_t>(value & 0x01);
        break;
    case 0xFF68:
        if (cgb_hardware_) {
            bg_palette_index_ = static_cast<std::uint8_t>(value & 0xBF);
        }
        break;
    case 0xFF69:
        if (cgb_mode_) {
            if (mode_ != 3) cgb_bg_palette_[bg_palette_index_ & 0x3F] = value;
            if ((bg_palette_index_ & 0x80) != 0) {
                bg_palette_index_ = static_cast<std::uint8_t>(
                    0x80 | ((bg_palette_index_ + 1) & 0x3F));
            }
        }
        break;
    case 0xFF6A:
        if (cgb_hardware_) {
            object_palette_index_ = static_cast<std::uint8_t>(value & 0xBF);
        }
        break;
    case 0xFF6B:
        if (cgb_mode_) {
            if (mode_ != 3) {
                cgb_object_palette_[object_palette_index_ & 0x3F] = value;
            }
            if ((object_palette_index_ & 0x80) != 0) {
                object_palette_index_ = static_cast<std::uint8_t>(
                    0x80 | ((object_palette_index_ + 1) & 0x3F));
            }
        }
        break;
    default: break;
    }
    if (!lcd_enabled()) return false;
    return update_stat_line();
}

std::uint8_t Ppu::cpu_read_palette(const std::uint16_t address,
                                  const bool double_speed) const noexcept {
    // Normal-speed palette arbitration follows the internal transfer edge;
    // double speed retains the CPU-visible mode gate at this sampling phase.
    if (cgb_mode_ && !double_speed && stat_mode_ == 3) return 0xFF;
    return read_register(address);
}

bool Ppu::cpu_write_palette(const std::uint16_t address, const std::uint8_t value,
                            const bool double_speed, const std::uint64_t clock) noexcept {
    if (cgb_mode_ && !double_speed && stat_mode_ == 3 && mode_ != 3) {
        // A blocked data write still increments and wraps the palette index.
        auto& index = address == 0xFF69 ? bg_palette_index_ : object_palette_index_;
        if (index & 0x80) index = static_cast<std::uint8_t>(0x80 | ((index + 1) & 0x3F));
        return false;
    }
    return write_register(address, value, clock);
}
} // namespace gameboy
