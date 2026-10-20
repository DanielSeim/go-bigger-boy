#pragma once

#include "gameboy/dmg_palette.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <memory>

namespace gameboy {

class SaveStateCodec;
class SaveStatePpuCodec;
class SaveStateBusCodec;
enum class HardwareModel;

class Ppu {
public:
    static constexpr std::size_t screen_width = 160;
    static constexpr std::size_t screen_height = 144;
    using Framebuffer = std::array<std::uint32_t, screen_width * screen_height>;
    static constexpr std::size_t sgb_border_width = 256;
    static constexpr std::size_t sgb_border_height = 224;
    using SgbFramebuffer =
        std::array<std::uint32_t, sgb_border_width * sgb_border_height>;
    using SgbViewportMask =
        std::array<std::uint8_t, screen_width * screen_height>;

    Ppu();

    void set_cgb_mode(bool enabled) noexcept;
    void set_cgb_hardware(bool enabled) noexcept;
    // CPU GBC D and later only sample SCY during the tile-name (B) phase;
    // earlier CGB revisions also re-sample it for both bitplanes.
    void set_cgb_late_revision(bool enabled) noexcept;
    void set_sgb_mode(bool enabled) noexcept;
    // Physical LCD output only, before SNES palettes/masking. x=160 marks a
    // physical line boundary; x=161 marks LCD enable/disable (value=1/0).
    // Clock base is supplied by the bus; callback bindings are never saved.
    using SgbLcdSink = void (*)(void*, std::uint64_t, unsigned, unsigned, std::uint8_t) noexcept;
    void set_sgb_lcd_sink(SgbLcdSink sink, void* context) noexcept {
        sgb_lcd_sink_ = sink; sgb_lcd_context_ = context;
    }
    void debug_set_sgb_palette_cache_enabled(bool enabled) noexcept { sgb_palette_cache_enabled_ = enabled; }
    [[nodiscard]] bool cgb_mode() const noexcept;
    [[nodiscard]] unsigned debug_dot() const noexcept { return dot_; }
    // Physical scanline for pixel-side consumers (ICD), not CPU-visible LY.
    [[nodiscard]] std::uint8_t debug_scanline() const noexcept { return ly_; }
    [[nodiscard]] unsigned debug_mode3_end_dot() const noexcept {
        return mode3_end_dot_;
    }
    [[nodiscard]] std::uint8_t debug_mode() const noexcept { return mode_; }
    // Internal scanline 153 remains in VBlank after the CPU-visible LY wraps.
    [[nodiscard]] std::uint8_t visible_ly() const noexcept {
        return visible_ly(false);
    }
    [[nodiscard]] std::uint8_t visible_ly(bool double_speed) const noexcept {
        // Hardware-derived CGB-C normal-speed reads expose zero one dot
        // before CGB-E. Double-speed controls retain the later bus phase.
        // Neither bus boundary advances physical LY or its STAT comparator.
        const unsigned native_boundary = cgb_c_revision_ && !double_speed ? 4 : 5;
        return ly_ == 153 && ((!cgb_hardware_ && dot_ >= 4) ||
                             (cgb_mode_ && dot_ >= native_boundary)) ? 0 : ly_;
    }
    // HBlank DMA may begin immediately only while the LCD is off or the
    // visible PPU is already in mode 0. LCD startup is deliberately excluded.
    [[nodiscard]] bool hblank_dma_available() const noexcept;
    // IF-read sampling at the first post-VBlank mode edge is separate from
    // interrupt arbitration; querying this does not consume the request.
    [[nodiscard]] bool first_line_stat_read_race() const noexcept;
    void set_dmg_palette(const DmgPalette& palette) noexcept;
    [[nodiscard]] const DmgPalette& dmg_palette() const noexcept { return dmg_palette_; }
    void initialize_post_boot_phase(HardwareModel model,
                                    const std::array<std::uint8_t, 48>& header_logo) noexcept;
    void apply_sgb_command(
        const std::array<std::uint8_t, 16 * 7>& packet,
        std::size_t size) noexcept;

    // Read-only hooks for diagnostics/tests and frontend presentation. The
    // SGB framebuffer is a deterministic 256x224 composite of the retained
    // SNES border and the native 160x144 Game Boy viewport.
    [[nodiscard]] std::uint8_t debug_read_sgb_border_tile(
        std::uint16_t offset) const noexcept;
    [[nodiscard]] std::uint8_t debug_read_sgb_border_pct(
        std::uint16_t offset) const noexcept;
    [[nodiscard]] std::uint8_t debug_read_sgb_sound_data(
        std::uint16_t offset) const noexcept;
    [[nodiscard]] std::uint8_t debug_sgb_source_pixel(
        unsigned x, unsigned y) const noexcept {
        return x < screen_width && y < screen_height
            ? (*sgb_screen_buffer_)[y * screen_width + x] : 0;
    }
    [[nodiscard]] std::uint64_t debug_sgb_sound_transfer_revision() const noexcept;
    [[nodiscard]] std::array<std::uint8_t, 4> debug_sgb_sound_request() const noexcept {
        return sgb_sound_request_;
    }
    [[nodiscard]] std::uint64_t debug_sgb_sound_request_revision() const noexcept {
        return sgb_sound_request_revision_;
    }
    [[nodiscard]] std::uint16_t debug_read_sgb_palette(
        std::uint16_t index) const noexcept;
    [[nodiscard]] std::uint16_t debug_read_sgb_active_palette(
        std::uint8_t index) const noexcept;
    [[nodiscard]] std::uint8_t debug_read_sgb_attribute(
        std::uint8_t x, std::uint8_t y) const noexcept;
    [[nodiscard]] std::uint8_t sgb_mask_mode() const noexcept;

    [[nodiscard]] std::uint8_t read_vram(std::uint16_t address) const noexcept;
    void write_vram(std::uint16_t address, std::uint8_t value) noexcept;
    [[nodiscard]] std::uint8_t cpu_read_vram(std::uint16_t address,
                                              bool double_speed) const noexcept;
    [[nodiscard]] std::uint8_t cpu_read_palette(std::uint16_t address,
                                               bool double_speed) const noexcept;
    [[nodiscard]] bool cpu_write_palette(std::uint16_t address, std::uint8_t value,
                                         bool double_speed, std::uint64_t clock) noexcept;
    void cpu_write_vram(std::uint16_t address, std::uint8_t value,
                        bool double_speed) noexcept;
    void dma_write_vram(std::uint16_t address, std::uint8_t value) noexcept;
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
    [[nodiscard]] std::uint8_t read_oam(std::uint16_t address) const noexcept;
    void write_oam(std::uint16_t address, std::uint8_t value) noexcept;
    void dma_write_oam(unsigned offset, std::uint8_t value) noexcept;

    [[nodiscard]] static bool handles_register(std::uint16_t address) noexcept;
    [[nodiscard]] std::uint8_t read_register(std::uint16_t address) const noexcept;
    // Returns true when the write raises the STAT interrupt line.
    [[nodiscard]] bool write_register(std::uint16_t address,
                                      std::uint8_t value, std::uint64_t clock = 0) noexcept;

    // Returns IF-compatible request bits: bit 0 VBlank, bit 1 STAT.
    [[nodiscard]] std::uint8_t tick(unsigned cycles, std::uint64_t clock_base = 0) noexcept;

    [[nodiscard]] const Framebuffer& framebuffer() const noexcept;
    [[nodiscard]] const SgbFramebuffer& sgb_framebuffer() const noexcept;
    [[nodiscard]] const SgbViewportMask& sgb_border_opaque_mask() const noexcept;
    [[nodiscard]] std::uint64_t debug_sgb_border_revision() const noexcept;
    [[nodiscard]] bool frame_ready() const noexcept;
    void consume_frame() noexcept;

private:
    friend class MemoryBus;
    friend class SaveStateCodec;
    friend class SaveStatePpuCodec;
    friend class SaveStateBusCodec;
    friend class SgbHostStateCodec;

    struct BackgroundPixel {
        std::uint8_t color{};
        std::uint8_t palette{};
        bool priority{};
    };

    struct ObjectPixel {
        std::uint8_t color{};
        std::uint8_t attributes{};
        std::uint8_t oam_index{0xFF};
        bool valid{};
    };

    [[nodiscard]] bool lcd_enabled() const noexcept;
    [[nodiscard]] bool stat_condition() const noexcept;
    [[nodiscard]] bool update_stat_line() noexcept;
    [[nodiscard]] bool window_active_on_line() const noexcept;
    void begin_visible_line() noexcept;
    void begin_mode3() noexcept;
    void tick_mode3(std::uint64_t clock) noexcept;
    void tick_background_fetcher() noexcept;
    void begin_window_fetch() noexcept;
    void resume_background_fetch() noexcept;
    void trace_window_state(const char* event) const noexcept;
    void select_line_sprites() noexcept;
    [[nodiscard]] unsigned trigger_sprites(unsigned x) noexcept;
    void fetch_object(unsigned index) noexcept;
    void activate_object_pixel(unsigned x) noexcept;
    void deactivate_object_pixel(unsigned x) noexcept;
    void rebuild_object_pixel_deadline_index() noexcept;
    void emit_pixel(std::uint64_t clock) noexcept;
    SgbLcdSink sgb_lcd_sink_{};
    void* sgb_lcd_context_{};
    [[nodiscard]] BackgroundPixel pop_background_pixel() noexcept;
    [[nodiscard]] BackgroundPixel background_pixel_at_screen(
        unsigned x) const noexcept;
    [[nodiscard]] std::uint32_t compose_pixel(
        unsigned x, BackgroundPixel background) const noexcept;
    [[nodiscard]] std::uint8_t sgb_source_pixel(
        unsigned x, BackgroundPixel background) const noexcept;
    [[nodiscard]] std::uint32_t compose_sgb_pixel(
        unsigned x, BackgroundPixel background, std::uint8_t& source) const noexcept;
    [[nodiscard]] std::uint32_t palette_color(
        std::uint8_t palette, std::uint8_t color,
        const std::array<std::uint32_t, 4>& colors) const noexcept;
    [[nodiscard]] std::uint32_t cgb_palette_color(
        const std::array<std::uint8_t, 0x40>& palette, std::uint8_t number,
        std::uint8_t color) const noexcept;
    [[nodiscard]] std::uint32_t sgb_palette_color(std::uint8_t palette,
                                                  std::uint8_t color) const noexcept;
    [[nodiscard]] std::uint8_t sgb_attribute_for_pixel(unsigned x) const noexcept;
    void load_sgb_attribute_file(std::size_t index) noexcept;
    void complete_sgb_transfer() noexcept;

    enum class SgbTransfer : std::uint8_t {
        none,
        palettes,
        attributes,
        chr_low,
        chr_high,
        border,
        sound,
    };
    // SGB screen-data transfers begin on the frame after the command and
    // complete at the end of the fifth subsequent frame.
    static constexpr std::uint8_t sgb_transfer_delay_frames = 5;

    std::array<std::uint8_t, 0x2000> vram_{};
    std::unique_ptr<std::array<std::uint8_t, 0x2000>> cgb_vram_;
    std::array<std::uint8_t, 0xA0> oam_{};
    std::unique_ptr<Framebuffer> framebuffer_;

    std::uint8_t lcdc_{};
    std::uint8_t stat_select_{};
    std::uint8_t scy_{};
    std::uint8_t scy_pending_{};
    std::uint8_t scy_pending_delay_{};
    std::uint8_t scx_{};
    std::uint8_t ly_{};
    std::uint8_t lyc_{};
    std::uint8_t bg_palette_{};
    std::uint8_t object_palette_0_{};
    std::uint8_t object_palette_1_{};
    DmgPalette dmg_palette_{grayscale_dmg_palette};
    std::uint8_t window_y_{};
    std::uint8_t window_x_{};
    std::array<std::uint8_t, 0x40> cgb_bg_palette_{};
    std::array<std::uint8_t, 0x40> cgb_object_palette_{};
    std::uint8_t vram_bank_{};
    std::uint8_t bg_palette_index_{};
    std::uint8_t object_palette_index_{};
    unsigned dot_{};
    unsigned mode3_end_dot_{252};
    // STAT interrupt sources switch one dot before CPU-visible mode bits.
    std::uint8_t mode_{};
    std::uint8_t stat_mode_{};
    std::uint8_t window_line_{};
    bool window_y_triggered_{};
    bool window_rendered_this_line_{};
    bool cgb_mode_{};
    bool cgb_hardware_{};
    bool cgb_late_revision_{};
    // Derived from the owning hardware profile, not saved machine state.
    // Do not extrapolate these qualified bus phases to CGB0 or AGB.
    bool cgb_c_revision_{};
    bool cgb_e_revision_{};
    bool scy_pending_valid_{};
    bool sgb_mode_{};
    bool coincidence_{};
    bool lcd_startup_{};
    bool lcd_restart_pending_{};
    bool stat_line_{};
    std::uint8_t scx_mode3_delay_{};
    bool scx_hblank_request_early_{};
    bool scx_if_read_race_{};
    bool startup_scx_if_read_race_{};
    bool frame_ready_{};

    // SGB supplies four 4-color RGB555 palettes and a 20x18 tile attribute
    // map through commands sent over JOYP. Keep this state separate from CGB
    // palettes so monochrome rendering remains unchanged on ordinary models.
    std::array<std::uint16_t, 16> sgb_palettes_{};
    void refresh_sgb_palette_cache() noexcept;
    std::array<std::uint32_t, 16> sgb_palette_rgb_{};
    bool sgb_palette_default_{true};
    bool sgb_palette_cache_enabled_{true}; // Derived, not serialized.
    std::array<std::uint8_t, 20 * 18> sgb_attributes_{};
    // PAL_TRN stores 2048 RGB555 entries; ATTR_TRN stores 45 packed 20x18
    // attribute maps consumed by PAL_SET and ATTR_SET.
    std::unique_ptr<std::array<std::uint16_t, 0x800>> sgb_ram_palettes_;
    std::unique_ptr<std::array<std::uint8_t, 0x2D * 90>> sgb_attribute_files_;
    // CHR_TRN latches two 4 KiB tile-data banks. PCT_TRN retains the packed
    // SNES map/attribute/palette payload generated from the indexed screen.
    std::unique_ptr<std::array<std::uint8_t, 0x2000>> sgb_border_tiles_;
    std::unique_ptr<std::array<std::uint8_t, 0x1000>> sgb_border_pct_;
    // SOU_TRN captures a separate 4 KiB indexed-screen payload for the
    // external SNES sound engine; it must not overwrite border data.
    std::unique_ptr<std::array<std::uint8_t, 0x1000>> sgb_sound_data_;
    std::uint64_t sgb_sound_transfer_revision_{};
    // SOUND is a request to the external SNES audio engine, not GB APU input.
    // Retain its four fields without inventing audio playback semantics.
    std::array<std::uint8_t, 4> sgb_sound_request_{};
    std::uint64_t sgb_sound_request_revision_{};
    mutable std::unique_ptr<SgbFramebuffer> sgb_framebuffer_;
    // The SGB host retains the last *complete* Game Boy picture while LCDC
    // is off and until a complete post-restart picture has reached it.
    std::unique_ptr<Framebuffer> sgb_last_complete_viewport_;
    bool sgb_lcd_frozen_{};
    std::uint8_t sgb_lcd_restart_frames_{};
    // The border is static between SGB transfers. Keep the expensive
    // tilemap/bitplane composition out of the per-frame video path.
    mutable bool sgb_border_cache_valid_{};
    // Nonzero border pixels can cover the GB window. Cache which of its
    // pixels belong to the border so only transparent pixels receive the
    // changing GB image on subsequent frames.
    mutable std::unique_ptr<SgbViewportMask> sgb_border_opaque_;
    mutable std::array<bool, screen_height> sgb_border_opaque_rows_{};
    std::uint64_t sgb_border_revision_{};
    // The SGB VRAM transfer commands sample the live, indexed Game Boy image
    // rather than the host-rendered RGB framebuffer. Keep the 2-bit source
    // pixels so transfers can be encoded into SNES bitplanes deterministically.
    std::unique_ptr<std::array<std::uint8_t, screen_width * screen_height>>
        sgb_screen_buffer_;
    bool sgb_border_transferred_{};
    bool sgb_border_loading_{};
    SgbTransfer sgb_transfer_{SgbTransfer::none};
    std::uint8_t sgb_transfer_countdown_{};
    // MASK_EN: 0=disabled, 1=freeze, 2=black, 3=color-zero fill.
    std::uint8_t sgb_mask_mode_{};

    std::array<BackgroundPixel, 16> background_fifo_{};
    // Background samples that have already reached the output pipeline. A
    // mid-scanline OBJ disable can invalidate an emitted object pixel, and
    // must restore the exact background sample that was underneath it rather
    // than re-reading VRAM with the current register values.
    std::array<BackgroundPixel, screen_width> emitted_background_{};
    std::array<ObjectPixel, screen_width> object_pixels_{};
    // Remaining cancellation window for each object pixel. The hardware
    // drains the object FIFO over several dots, so cancellation can affect a
    // suffix of a sprite rather than all eight pixels equally.
    std::array<std::uint8_t, screen_width> object_pixel_deadlines_{};
    // Only pixels with a non-zero deadline need to be decremented. Keeping a
    // compact index avoids scanning the full 160-pixel line on every Mode 3
    // dot while preserving the deadline array used by save states.
    std::array<std::uint8_t, screen_width> active_object_pixels_{};
    std::array<std::uint8_t, screen_width> object_pixel_active_index_{};
    std::uint8_t active_object_pixel_count_{};
    std::array<std::uint8_t, 10> line_sprites_{};
    std::uint8_t background_fifo_size_{};
    std::uint8_t fetcher_phase_{};
    std::uint8_t fetcher_phase_ticks_{};
    std::uint8_t fetcher_tile_index_{};
    std::uint8_t fetched_tile_{};
    std::uint8_t fetched_attributes_{};
    std::uint8_t fetched_low_{};
    std::uint8_t fetched_high_{};
    std::uint8_t fetched_row_{};
    std::uint8_t fetched_source_y_{};
    std::uint8_t line_sprite_height_{8};
    std::uint8_t line_sprite_count_{};
    std::uint8_t next_line_sprite_{};
    std::uint8_t output_x_{};
    std::uint8_t startup_delay_{};
    std::uint8_t scroll_discard_{};
    std::uint8_t window_delay_{};
    std::uint8_t sprite_delay_{};
    std::uint64_t pending_sprite_mask_{};
    // Object data that has reached the FIFO; pending_sprite_mask_ may still
    // keep that data cancellable until the hardware's later fetch boundary.
    std::uint64_t rendered_sprite_mask_{};
    // Remaining dot offset for each sprite's individual fetch completion.
    // Keeping these separate is important when several sprites are queued in
    // one fetcher tick: a mid-fetch OBJ disable must preserve completed
    // sprites while cancelling only the unfinished tail.
    std::array<std::uint8_t, 40> pending_sprite_deadlines_{};
    std::array<std::uint8_t, 40> render_sprite_deadlines_{};
    std::uint8_t window_glitch_x_{};
    std::uint8_t window_glitch_applied_x_{};
    std::uint8_t window_activation_count_{};
    std::uint8_t window_fetch_line_{};
    std::uint8_t window_fetch_start_x_{};
    std::uint8_t window_trigger_x_{};
    std::int16_t fetched_source_x_{};
    std::int16_t previous_sprite_tile_{};
    std::uint16_t window_source_x_{};
    std::uint16_t window_disable_source_x_{};
    std::uint32_t window_glitch_restore_color_{};
    bool fetched_window_{};
    bool discard_first_fetch_{};
    bool using_window_{};
    bool previous_sprite_was_window_{};
    bool have_previous_sprite_tile_{};
    bool window_glitch_pending_{};
    bool window_glitch_applied_{};
    bool window_retrigger_armed_{};
    bool window_disable_pending_{};
    bool window_trigger_pending_{};
};

} // namespace gameboy
