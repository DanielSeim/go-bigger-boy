; SPDX-License-Identifier: GPL-3.0-or-later
; Portable SGB program ROM. Video and input use hardware registers.
.setcpu "65816"

INIDISP = $2100
BGMODE  = $2105
MOSAIC  = $2106
BG1SC   = $2107
BG2SC   = $2108
BG3SC   = $2109
BG12NBA = $210B
BG34NBA = $210C
BG1HOFS = $210D
BG1VOFS = $210E
BG2HOFS = $210F
BG2VOFS = $2110
BG3HOFS = $2111
BG3VOFS = $2112
VMAIN   = $2115
VMADD   = $2116
VMDATA  = $2118
CGADD   = $2121
CGDATA  = $2122
SLHV    = $2137
OPHCT   = $213C
OPVCT   = $213D
STAT78  = $213F
WMDATA  = $2180
WMADD   = $2181
WMADDH  = $2183
TM      = $212C
TS      = $212D
TMW     = $212E
TSW     = $212F
CGWSEL  = $2130
CGADSUB = $2131
SETINI  = $2133
APU0    = $2140
APU1    = $2141
APU2    = $2142
APU3    = $2143
JOYSER0 = $4016
JOYSER1 = $4017
NMITIMEN = $4200
WRIO     = $4201
MDMAEN  = $420B
HDMAEN  = $420C
MEMSEL  = $420D
HVBJOY  = $4212
JOY1    = $4218
JOY2    = $421A
JOY4    = $421E
DMAP    = $4300
BBAD    = $4301
A1T     = $4302
A1B     = $4304
DAS     = $4305

LCD_ROW = $6000
ROW_SELECT = $6001
PACKET_READY = $6002
ICD_RUN = $6003
PAD1    = $6004
PACKET_DATA = $7000
LCD_DATA = $7800

ROWS       = 18
COLS       = 20
ROW_BYTES  = COLS * 16
FRAME      = $2000             ; Bank $7E work RAM
CARTRIDGE_HEADER = $0300        ; Six boot packet payloads in low WRAM
CUSTOM_PALETTE = $0360          ; Four little-endian RGB555 words
palette_editor = $0368
editor_color = $0369
editor_component = $036A
editor_dirty = $036B
editor_step = $036C             ; Word
editor_color_offset = $036E     ; Word
editor_cursor_dirty = $0370
user_border = $0371
user_border_dirty = $0372
border_idle = $0374             ; Word, count of SNES VBlanks without input
border_phase_clock = $0376     ; Word, VBlanks elapsed in attraction mode
attract_disabled = $0378
attract_running = $0379
attract_combo = $037A
game_border_base = $037B
legacy_transfer_budget = $037C ; Word
legacy_capture_active = $037E
editor_undo_index = $037F
editor_undo_color = $0380       ; Word
editor_still = $0382
palette_code_open = $03CF       ; Temporary import panel state
palette_code_digit = $03D0
palette_code_words = $03D1      ; Four little-endian RGB555 words
palette_code_dirty = $03D9
palette_code_render = $03DA
palette_code_cursor_byte = $03DB ; Word
palette_code_mask = $03DD
palette_code_shift = $03DE
palette_code_value = $03DF
mouse_buttons = $0383
mouse_edges = $0384
mouse_motion = $0385           ; Menu direction bits, in JOY1 high-byte order
mouse_connected = $0386
mouse_remainder = $0387        ; Signed remainders for Y and X
mouse_serial = $0389
paint_active = $038A
paint_visible = $038B
paint_x = $038C                ; Cursor coordinates in screen pixels.
paint_y = $038D
paint_color = $038E
paint_whole_screen = $038F
paint_undo_pending = $0390
paint_undo_first = $0391        ; Word, first bitmap byte or $FFFF
paint_clear_pending = $0393
paint_cursor_cell = $0394       ; Word, most recently displayed cursor
paint_position = $0396         ; Word
paint_dirty_cell = $0398        ; Word
paint_palette_active = $039A
paint_full_upload = $039B
vendor_bank_end = $039C        ; Word. Admitted score extent, zero after cold boot.
vendor_sample_end = $039E      ; Word. Admitted sample extent, zero when absent.
vendor_score_cursor = $03A0    ; Word. Next allowed address in this transfer.
vendor_sample_cursor = $03A2   ; Word.
vendor_asset_flags = $03A4
vendor_loading = $03A5
vendor_cache_cutoff = $03A6   ; Word. Page-aligned prefix overwritten by packed samples.
vendor_install_end = $03A8    ; Word. Main driver bytes to send through the IPL.
vendor_cache_pristine = $03AA ; The copier has never moved or cleared a cache page.
vendor_retain_samples = $03AB ; This list extends the previous packed sample map.
palette_export_first = $03C2   ; Four first matching shade offsets.
palette_export_override = $03CA ; Word. Next exact mapping to compare.
palette_export_positions = $0400 ; Four current shade offsets.
palette_export_previous = $0408 ; Six BCD bytes preserved on failure.
vendor_instrument_mask = $03EB ; Eight-byte mask. Admitted instrument descriptors.
vendor_source_mask = $03F3    ; Four bytes. Admitted sample-directory entries.
commander_speed_progress = $03F7
commander_speed_deadline = $03F8
commander_boot_pad = $03F9
commander_fast_allowed = $03FA
commander_mute = $0412         ; Amplifier bit, separate from the catalog.
commander_mute_sequence = $0413
editor_undo_palette = $0414    ; Eight bytes for a single clear/undo action.
recover_retries = $041C
vendor_yield_requested = $041D ; The copier has received a request to return to IPL.
vendor_launch_page = $041E     ; Entry page after transferring the score descriptor.
vendor_boot_extension = $041F  ; The extension installed during boot is intact.
vendor_descriptor = $0420     ; Twenty-two common bytes transferred to SPC RAM at $0510.
vendor_sample_start = $0436   ; Word. First original sample address.
vendor_new_sample_start = $0438
resident_image_valid = $043A   ; Original replacement code loaded at reset.
vendor_prefetch = $043B        ; 0 idle, 1 uploading early, 2 installed and waiting.
vendor_score_changed = $043C  ; Word. This list uploads score data.
vendor_install_phase = $043E ; Zero, program, or extension.
vendor_install_offset = $043F ; Word. IPL offset in the current driver block.
vendor_install_slice = $0441
vendor_sample_staged = $0442  ; Sample bytes present, with no bound catalog.
vendor_deferred_install = $0443 ; Score bytes loaded, with no installed vendor driver yet.
vendor_staged_catalog = $0444  ; Directory and instrument tables received for the staged samples.
vendor_cache_valid = $0445    ; The boot-time SPC cache is available to start or resume.
vendor_cache_active = $0446   ; The promoted player is installed and awaiting descriptor data.
vendor_promoting = $0447      ; Remaining fields to return from the SPC cache copy.
vendor_sample_regions = $0448 ; Word. Saved count of packed sample spans.
vendor_new_regions = $044A    ; Word. Spans admitted by this transaction.
vendor_region_bytes = $044C   ; Word. Bytes stored across the current spans.
vendor_saved_bytes = $044E    ; Word. Bytes stored across the previous spans.
vendor_block_end = $0450      ; Word. Exclusive end of the current original block.
vendor_index_temp = $0452     ; Word. Temporary value for multiplying an index by six.
vendor_upload_region = $0454  ; Word. Current record offset during the IPL upload.
vendor_list_end = $0456       ; Exclusive record offset during preflight.
vendor_merge_left = $0458     ; Neighboring record offset or $FFFF.
vendor_pack_cursor = $045A    ; Next free byte in the SPC sample band.
vendor_unpacked_base = $045C  ; Bytes already installed before this upload.
vendor_unpacked_offset = $045E ; First record without an SPC address.
vendor_merge_right = $0460    ; Neighboring record offset or $FFFF.
vendor_shift_read = $0462     ; Byte cursor within the active SPC move.
sound_deferred_packet = $0464 ; A packet accepted while an SPC move owns the first screen.
sound_queued_screen = $0465    ; Completed SOU_TRN screens waiting in order.
vendor_gap_size = $0466
vendor_shift_args = $0468     ; Source end, destination end, and source start.
vendor_shift_needed = $046E   ; Number of moves in a prepared SOU_TRN.
vendor_gap_left = $0470
vendor_gap_right = $0472
vendor_shift_progress = $0474 ; Last SPC progress count seen by the move watchdog.
vendor_shift_end = $0476      ; Offset of the lowest queued record.
VENDOR_SHIFT_MAX = 64
VENDOR_SHIFT_SIZE = 8
vendor_bridge_left = $0478
vendor_bridge_right = $047A
vendor_bridge_end = $047C
vendor_bridge_source = $047E
vendor_bridge_length = $0480
vendor_bridge_packed = $0482
sound_queue_end = $0484       ; End of length-prefixed lists in the first viewport.
sound_queue_head = $0486      ; Offset of the oldest waiting list.
sound_queue_length = $0488    ; Byte count while copying a list.
sound_queue_full_screens = $048A ; Bits 7, 2, 1, 0 for first, high, low and alternate stages.
vendor_overlap_start = $0490 ; Original start of the current list block.
vendor_overlap_end = $0492   ; Original exclusive end of the current list block.
vendor_overlap_limit = $0494 ; Next boundary while qualifying a fragmented overwrite.
vendor_overlap_pending = $0496 ; An IPL block continues in another packed range.
vendor_scatter_active = $0497 ; Use the direct relocation plan for this upload.
vendor_scatter_base = $0498   ; Start of the temporary SPC sample copy.
vendor_scatter_end = $049A    ; Exclusive end of that copy.
vendor_scatter_source = $049C ; Start of the next retained piece in the copy.
vendor_scatter_dest_end = $049E
vendor_scatter_piece_end = $04A0 ; Exclusive original address of this piece.
vendor_scatter_records = $04A2 ; Bytes in the candidate relocation records.
vendor_scatter_old_offset = $04A4
vendor_scatter_old_end = $04A6
vendor_scatter_map_end = $04A8
vendor_scatter_cursor = $04AA
vendor_scatter_limit = $04AC
vendor_move_source_floor = $04AE ; Exclusive end of the last retained source.
vendor_move_dest_floor = $04B0   ; Exclusive end of the last relocated destination.
startup_gain_fields = $04B2      ; SGB1 fields until the startup master fade.
resident_gain_saved = $04B3      ; The owned resident stored its fade before IPL.
paint_mouse_steps = $0516     ; Signed Y and X movement in cells.
paint_mouse_magnitude = $0518  ; Absolute Y and X movement.
paint_mouse_direction = $051A  ; Direction bits for each mouse axis.
paint_mouse_delta = $051C      ; Word used during decoded movement.
paint_stroke_steps = $051E
paint_stroke_major = $051F
paint_stroke_minor = $0520
paint_stroke_primary = $0521
paint_stroke_secondary = $0522
paint_stroke_error = $0523
paint_dirty_last = $0524       ; Word, last dirty bitmap byte.
paint_dirty_budget = $0526
paint_dirty_bits = $0527      ; 128 bytes, one bit per visible or offscreen map tile.
palette_chart_open = $05A7
palette_chart_x = $05A8
palette_chart_y = $05A9
palette_chart_cursor = $05AA  ; Word, previous cursor tile address.
palette_chart_dirty = $05AC
paint_undo_stroke = $05AD      ; The current press has written to the journal.
paint_undo_last = $05AE        ; Word, last bitmap byte.
paint_undo_budget = $05B0
paint_restore_scan = $05B1     ; Word, next journal cell when recovering a clear.
paint_cleared = $05B3          ; Canvas bytes cleared with a full-canvas journal.
startup_visible = $05B4
paint_cell_pixels = $05B5      ; Word. Four independently colored quadrants.
paint_cell_keep = $05B7        ; Word. Nibbles retained by an edit.
paint_cell_value = $05B9       ; Word. Color positioned in one or four nibbles.
paint_cell_address = $05BB     ; Word. PPU tilemap address before character update.
paint_render_planes = $05BD    ; Eight bytes for two rows of SNES plane pairs.
paint_render_color = $05C5
paint_render_mask = $05C6      ; High or low pixel half, during conversion.
paint_erase_mask = $05C9       ; A tile's preview bits before packing.
paint_tile_entry = $05CA       ; Word. Map tile and palette bits.
paint_cell_occupied = $05CE    ; Low four bits, occupied quadrants.
paint_cell_uniform = $05CF     ; Zero if all occupied quadrants share a color.
paint_cell_first_color = $05D0
paint_mixed_waiting = $05D2    ; At least one tile could not obtain a slot.
paint_mixed_scan = $05D3       ; Word. Cursor revisiting deferred colors.
paint_mixed_free = $05D1       ; First available character, $FF if full.
paint_scan_budget = $05D5      ; Candidate cells remaining in this field.
paint_detail = $05D9          ; Two-pixel brush selected.
paint_detail_used = $05DA     ; 32 live character slots, one bit per slot.
paint_detail_saved = $05DE    ; Same bitmap for the current undo journal.
paint_detail_slot = $05E2     ; Character selected for this edit.
paint_detail_quad = $05E3     ; Quadrant mask when editing a detailed tile.
paint_detail_pixels = $05E4   ; Eight bytes, two packed samples per byte.
paint_detail_low = $05EC      ; Eight bytes of low PPU plane pairs.
paint_detail_high = $05F4     ; Eight bytes of high PPU plane pairs.
paint_detail_mask = $05FC     ; Selected nibble within the packed byte.
paint_detail_offset = $05FD   ; Byte offset of the selected sample.
default_border_theme = $05FE  ; SGB2 byte offset of the selected three-color frame.
VENDOR_PREFLIGHT_REGIONS = 160 ; Temporary disjoint pieces before coalescing.
VENDOR_MAX_REGIONS = 64       ; Independent start and loop ranges for 32 sources.
VENDOR_REGION_SIZE = 6
VENDOR_REGION_BYTES = VENDOR_MAX_REGIONS * VENDOR_REGION_SIZE
VENDOR_REGION_RAM = $5B80     ; Temporary map validated before score history reuses it.
VENDOR_SAMPLE_LEGACY = $3B00
VENDOR_MOVER_RAM = VENDOR_REGION_RAM
VENDOR_MOVE_HEADER = VENDOR_MOVER_RAM + $A0
VENDOR_MOVE_ARGUMENTS = VENDOR_MOVE_HEADER + 4
VENDOR_SCATTER_HEADER_BYTES = 4 ; Additional snapshot bounds before the record table.
VENDOR_SCATTER_MIN_MOVES = 16  ; Avoid a second planning pass for short queues.
VENDOR_MOVE_RECORD = 6       ; The SPC can distinguish moves by their address order.
VENDOR_SCORE_BASE = $2B00
VENDOR_SCORE_END = $4B00
VENDOR_SAMPLE_DOCUMENTED = $4DB0
VENDOR_SAMPLE_DOCUMENTED_END = $EF00
VENDOR_SAMPLE_STORAGE = $5DB0
VENDOR_SAMPLE_STORAGE_END = $FF00 ; Keep packed samples below the DSP directory.
VENDOR_CACHE_START = VENDOR_CACHE_PAGE * $100
VENDOR_CACHE_END = VENDOR_CACHE_START + vendor_spc_end - vendor_spc
VENDOR_CACHE_CLEANUP = $4F00
VENDOR_CACHE_CURSOR = $4F3F   ; Persistent byte in the boot-time page copier.
.assert vendor_promote_end - vendor_promote = VENDOR_CACHE_CURSOR - VENDOR_CACHE_CLEANUP + 1, error, "invalid SPC copier upload size"
.assert VENDOR_CACHE_START >= VENDOR_SAMPLE_STORAGE, error, "SPC cache overlaps installed code"
.assert VENDOR_CACHE_END <= VENDOR_SAMPLE_STORAGE_END, error, "SPC cache overlaps reserved high RAM"
.assert VENDOR_MOVER_RAM + vendor_sample_shift_end - vendor_sample_shift <= VENDOR_MOVE_HEADER, error, "SPC mover overlaps its arguments"
.assert VENDOR_MOVE_ARGUMENTS + VENDOR_SHIFT_MAX * VENDOR_MOVE_RECORD <= VENDOR_SAMPLE_STORAGE, error, "SPC move arguments overlap samples"
.assert VENDOR_MOVE_ARGUMENTS + VENDOR_SCATTER_HEADER_BYTES + VENDOR_SHIFT_MAX * VENDOR_MOVE_RECORD <= VENDOR_SAMPLE_STORAGE, error, "SPC scatter arguments overlap samples"
.assert VENDOR_MOVER_RAM + vendor_sample_scatter_end - vendor_sample_scatter <= VENDOR_MOVE_HEADER, error, "SPC scatter overlaps its arguments"
.assert VENDOR_REGION_RAM >= $5B80, error, "SPC region table overlaps installed extension"
.assert VENDOR_REGION_RAM + VENDOR_REGION_BYTES <= VENDOR_SAMPLE_STORAGE, error, "SPC region table overlaps samples"
VENDOR_ASSET_SAMPLES = 1
VENDOR_ASSET_DIRECTORY = 2
VENDOR_ASSET_INSTRUMENTS = 4
VENDOR_ASSET_CATALOG = VENDOR_ASSET_DIRECTORY | VENDOR_ASSET_INSTRUMENTS
capture_stage = $03FB          ; Stage being filled by the ICD receiver.
capture_complete = $03FC       ; Both stages have a complete image.
viewport_dma_mask = $03FD      ; Local to a single VBlank.
viewport_pad_due = $03FE       ; Full DMA may finish just after SNES VBlank.
viewport_prepared = $03FF      ; Channels 6 and 7 hold the next ready upload.
vendor_metadata_end = $03CD   ; Word. Exclusive index of a metadata span.
vendor_new_end = $03B4         ; Word.
paint_pad_buttons = $03B6      ; Word. Held buttons from the panel owner.
paint_motion = $03B8           ; Pad or mouse directions in drawing mode.
paint_direction = $03B9        ; Current held pad directions.
paint_repeat = $03BA           ; Byte. VBlanks until the next pad step.
paint_erase_mode = $03BB     ; 0 draw, 1 mark, 2 discard marks, 3 erase marks.
paint_erase_first = $03BC    ; Words. Inclusive bounds of marked cells.
paint_erase_last = $03BE
paint_erase_count = $03C0
paint_erase_phase = $03C1
paint_fine = $03E0           ; Four-pixel rather than eight-pixel brush.
paint_target_color = $03E1
paint_quadrant = $03E2
mouse_step_size = $03E3
credits_progress = $03E4
credits_active = $03E5
credits_ticks = $03E6        ; Word. VBlanks since opening the credits.
credits_map_pending = $03E8
classic_border_set = $03E9
viewport_recover = $03EA       ; Try to recover early rows after publishing a frame.
USER_BORDER_THEMES = 8
PLAIN_BORDER = USER_BORDER_THEMES + 1
menu_secondary_edges = $03AE  ; Word. Newly pressed SNES port-2 buttons.
menu_last_secondary = $03B0   ; Word. Latest port-2 latch.
pending_sound = $03B2         ; One ordered SOUND packet waiting for our SPC boot.
vendor_ready_budget = $03B3   ; SNES VBlanks remaining for the SPC handshake.
USER_PALETTE_COUNT = 32
CUSTOM_PALETTE_ID = USER_PALETTE_COUNT + 1
MAP_COPY   = $1000             ; Mirror only tilemap rows occupied by the viewport.
MAP_VIEWPORT_OFFSET = 5 * 32
MAP_VIEWPORT_BYTES = ROWS * 32 * 2
CARTRIDGE_HOOK = $0800
CARTRIDGE_HOOK_END = $0B00     ; Includes the legacy SOU_TRN initialization workspace.
CARTRIDGE_WRAM = $1700         ; Start of the upper cartridge work RAM window.
CARTRIDGE_WRAM_END = $2000
LEGACY_COMMAND = $02C2
LEGACY_ROW_DATA = $0284        ; Word. DATA_TRN intermediate area in bank $7E.
VISIBLE_GAME_PALETTES = $02A0  ; Four RGB555 palettes held while the display is masked.
mask_fill_color = $02C0       ; Word. Color zero sampled by the latest fill command.
LEGACY_PACKET = $0600
paint_pixel = $0610            ; One-pixel brush selected.
paint_pixel_used = $0611       ; One bit per character.
paint_pixel_saved = $0616      ; Live slots at the start of Undo.
paint_pixel_slot = $061B
paint_pixel_span = $061C
paint_pixel_mask = $061D
paint_pixel_changed = $061E
paint_pixel_planes = $0620     ; Scratch character in SNES 4bpp format.
PAINT_DETAIL_CELLS = $7E0640
PAINT_PIXEL_UNDO_LOW = $7E0C00 ; Between the high Undo plane and saved audio regions.
PAINT_PIXEL_UNDO_HIGH = $7E0B00
PAINT_PIXEL_UNDO_LOW_MIDDLE = $7ED860  ; Immediately after the first border palette.
PAINT_PIXEL_UNDO_HIGH_MIDDLE = $7EE860 ; Immediately after the alternate palette.
PAINT_PIXEL_UNDO_LOW_END = $7E0740    ; Between the live detail tiles and the hook.
PAINT_PIXEL_UNDO_HIGH_END = $7E07A0
HOST_STACK_TOP = $0FFF
HOST_STACK_FLOOR = $0E80
vendor_saved_regions = $0D00  ; Previous transaction's records, below the native stack.
vendor_region_table = $7EFB40 ; Admitted relocation map, outside row staging.
vendor_preflight_table = $7E0000 + QUEUED_SOUND_DATA + TRANSFER_SIZE
vendor_scatter_candidates = vendor_preflight_table ; Admission is finished before relocation.
VENDOR_WORK_BYTES = $10000 - .loword(vendor_region_table)
MAP_SIZE   = 32 * 32 * 2
FRAME_SIZE = ROWS * ROW_BYTES
HALF_FRAME = FRAME_SIZE / 2
PAL_TAIL_DEADLINE = 292        ; Leave at least 19 complete PAL blank lines.
PAL_FIRST_DEADLINE = PAL_TAIL_DEADLINE - 19
TRANSFER_SIZE = $1000
QUEUED_SOUND_DATA = FRAME     ; Packed waiting lists in the first viewport.
TRANSFER_ROWS = (TRANSFER_SIZE + ROW_BYTES - 1) / ROW_BYTES
SYSTEM_PALETTES = $4000        ; Bank $7E, 512 palettes of four RGB555 words
ATTRIBUTE_FILES = $5000        ; Bank $7E, 45 packed attribute maps
ATTRIBUTE_FILE_COUNT = 45
ATTRIBUTE_ROW_BYTES = COLS / 4
ATTRIBUTE_FILE_SIZE = ROWS * ATTRIBUTE_ROW_BYTES
BORDER_LOW_DATA = $6000        ; Paired 4 KiB banks for completed and incoming data
BORDER_HIGH_DATA = $8000
SOUND_DATA = $C000            ; Fully captured list of SPC700 upload blocks
BORDER_PCT_DATA = $D000
BORDER_PCT_SECOND = $E000      ; Alternate map staging bank.
BORDER_PCT_MAP_BYTES = $0740
BORDER_PCT_PALETTE_OFFSET = $0800
BORDER_PCT_PALETTE_BYTES = 96
BORDER_PCT_USED_BYTES = BORDER_PCT_PALETTE_OFFSET + BORDER_PCT_PALETTE_BYTES
WRAM_TRANSFER = $F000          ; Staging bank for DATA_TRN
ALTERNATE_FRAME = $A000        ; First half of the second viewport stage
ALTERNATE_TAIL = WRAM_TRANSFER ; Second half, only while no screen transfer owns it
QUEUED_SOUND_CAPTURE = ALTERNATE_FRAME ; New screen, split across the alternate stage.
SECOND_TILES = $1000           ; VRAM word address for the inactive tile set
SECOND_BASE  = SECOND_TILES / $1000
MAP        = $7C00             ; SNES VRAM word address
MASK_MAP   = $7800
BORDER_MAP = $7400
BORDER_TILES = $2000           ; 256 4bpp tiles in each of two VRAM sets
BORDER_SECOND_TILES = $3000
MENU_TILES = $4000
MENU_MAP = $7000
USER_BORDER_TILES = $5000
FINE_PAINT_TILES = $5200
FINE_PAINT_SHAPES = 5          ; Nonempty, partial shapes modulo H/V reflection.
PAINT_MIXED_VRAM = FINE_PAINT_TILES + (12 * FINE_PAINT_SHAPES + 4 + 16) * 16
CREDITS_MAP = $6400
STARTUP_MAP = CREDITS_MAP      ; Credits can only open after startup.
PAINT_MIXED_COUNT = (CREDITS_MAP - PAINT_MIXED_VRAM) / 16
USER_BORDER_MAP = $6C00
PAINT_MAP = $6800
PAINT_CELLS = $7E3900          ; Two bytes per visible tile, one nibble per quadrant.
PAINT_ERASE = $7EAE00          ; Packed preview masks, one nibble per tile.
PAINT_UNDO_BITS = $7EAB40      ; One bit per recorded tile.
PAINT_UNDO = $7ED900           ; Four saved nibbles per tile, before the current edit.
PAINT_MIXED_TILES = $7EE900    ; Per-screen tile slot, one byte, $FF if unallocated.
PAINT_MIXED_NEXT = $7EAC00     ; Next free character index, $FF ends the list.
PAINT_MIXED_KEYS = PAINT_MIXED_TILES + 32 * 28     ; Words containing packed quadrant colors.
PAINT_MIXED_REFS = PAINT_MIXED_KEYS + 2 * PAINT_MIXED_COUNT ; Word counts for map cells.
PAINT_CACHE_COUNT = 64
PAINT_MIXED_CACHE = PAINT_MIXED_REFS + 2 * PAINT_MIXED_COUNT
PAINT_MIXED_PREVIOUS = PAINT_ERASE + 32 * 28 / 2 ; Second candidate for each bucket.
PAINT_DETAIL_SLOTS = 32
PAINT_DETAIL_BYTES = PAINT_DETAIL_SLOTS * 8
PAINT_DETAIL_BASE = $4400      ; Character data for detailed tiles and one cursor.
PAINT_DETAIL_UNDO = $7EAD00
PAINT_DETAIL_MARKER = $F000    ; Distinct from all four-quadrant color words.
PAINT_PIXEL_MARKER = $F100
PAINT_PIXEL_SLOTS = 40
PAINT_PIXEL_HALF = 16 * PAINT_PIXEL_SLOTS
PAINT_PIXEL_UNDO_HEAD = $100
PAINT_PIXEL_UNDO_MIDDLE = $A0
PAINT_PIXEL_UNDO_TAIL = $80
PAINT_PIXEL_UNDO_LAST = PAINT_PIXEL_HALF - PAINT_PIXEL_UNDO_HEAD - PAINT_PIXEL_UNDO_MIDDLE - PAINT_PIXEL_UNDO_TAIL
PAINT_PIXEL_HIGH = $7E0000 + FRAME + FRAME_SIZE
PAINT_PIXEL_LOW = $7E0000 + MAP_COPY + MAP_VIEWPORT_BYTES
PAINT_PIXEL_UNDO_LOW_TAIL = $7E0100 ; Private page below the legacy row pointer.
PAINT_PIXEL_UNDO_HIGH_TAIL = PAINT_PIXEL_UNDO_LOW_TAIL + PAINT_PIXEL_UNDO_TAIL
PAINT_PIXEL_BASE = PAINT_DETAIL_BASE + (PAINT_DETAIL_SLOTS + 1) * 16
EMPTY_TILE = ROWS * COLS
MASK_TILE = EMPTY_TILE + 1
MASK_PALETTE = 4
MASK_COLOR = MASK_PALETTE * 4 + 1 ; BG3 shade 1, independent of CGRAM zero.

old_status   = $00
new_status   = $01
next_row     = $02
pending_packets = $03
frame_ready  = $04             ; 0 collecting, 1 complete, 2 first half published
in_vblank    = $05
pad          = $06
tile_base    = $07             ; BG12NBA value of the next tile set
mask_mode    = $08             ; Live tiles, frozen tiles, black fill or color-zero fill.
palette_dirty = $09
palette_colors_left = $0A
palette_pair = $0B
recover_origin = $0C           ; Previous ICD position at recovery entry
command_bytes = $0D            ; Word. Assembled command size, including header.
attributes_dirty = $0F
packet       = $20             ; Up to seven 16-byte ICD2 packets
palettes     = $A0             ; Four little-endian RGB555 palettes
transfer_dest = $C0            ; Word. Zero when no screen transfer is armed.
system_palettes_valid = $C2
attribute_files_valid = $C3
border_low_data = $C4          ; Three word pointers to completed transfers
border_high_data = $C6
border_pct_data = $C8
border_active = $CA
border_phase = $CB             ; Four tile uploads, then one map/palette upload
border_tile_base = $CC         ; BG12NBA value of the next tile set
border_chr_dirty = $CD
controller_mode = $CE          ; ICD2 mode bits, with run and divider separate
controller_divider = $CF
fourth_pad = $D0               ; Word assembled from the multitap serial line
pad_buttons = $D2              ; Raw SNES buttons with B in bit 15
multitap_present = $D4
audio_state = $D5              ; 0 external/offline, 1 owned, 2 starting our driver
audio_token = $D6
audio_version = $D7
sound_transfer_ready = $D8
sound_capture_budget = $D9    ; VBlanks left to acquire an armed SOU_TRN image.
sound_block_length = $DA      ; Word
sound_block_target = $DC      ; Word
sound_upload_token = $DE
sound_block_end = $E0         ; Exclusive WRAM offset for the current data block.
menu_open = $E2                ; Zero, port 1 pad, port 2 pad, or port 2 mouse.
MENU_PORT1 = 1
MENU_PORT2 = 2
MENU_MOUSE = 3
menu_dirty = $E3
menu_row = $E4
menu_pad_edges = $E5           ; Word
menu_last_pad = $E7            ; Word
menu_palette = $E9
menu_last_palette = $EA
menu_hide_border = $EB
menu_mapping = $EC
icon_disable = $ED
palette_priority = $EE
masked_game_palette_pending = $EF
data_target = $F0             ; Three-byte SNES address
jump_target = $F3
cartridge_mode = $F6           ; 0 awaiting header, 1 DMG, 2 enhanced, $80 invalid
data_capture_budget = $F7      ; Host VBlanks left to complete a DATA_TRN.
CAPTURE_BUDGET = 8             ; Abandon incomplete RAM or sound capture.
header_bytes = $F8             ; Word, count of stored payload bytes
data_wait_row_zero = $FA       ; Ignore the row-zero alias of the previous frame.
data_poll_serviced = $FB       ; The field's DATA_TRN slot has passed.
    .if REGION = 2
pal_early_ready = $FA          ; DATA_TRN was staged before the early slot closed.
pal_release_field = $FC        ; Host fields since launching the guest.
pal_poll_line = $FD            ; PAL scanline minus 128.
    .else
data_poll_dot = $FC            ; Word scratch for the beam comparison.
    .endif
data_packet_pending = $FE      ; packet contains an accepted DATA_TRN.
legacy_explicit_poll = $FF     ; The cartridge ABI consumes the ICD packet directly.
nmi_target = $BB              ; Cartridge program ABI NMI pointer

attr_x       = $10
attr_y       = $11
attr_source  = $12              ; Next ATTR_BLK record offset.
attr_count   = $14              ; Word. Count or end offset, depending on command.
attr_flags   = $16
attr_colors  = $17
attr_left    = $18
attr_top     = $19
attr_right   = $1A
attr_bottom  = $1B
attr_bits    = $1C
attr_groups  = $1D
attr_value   = $1E              ; Palette bits in the high byte of a BG1 map entry.
attribute_pending = $1F

.assert FRAME + FRAME_SIZE <= SYSTEM_PALETTES, error, "viewport staging overlaps screen transfer"
.assert HALF_FRAME < TRANSFER_SIZE .and TRANSFER_SIZE <= FRAME_SIZE, error, "queued sound exceeds viewport staging"
.assert BORDER_HIGH_DATA + 2 * TRANSFER_SIZE <= ALTERNATE_FRAME, error, "alternate viewport overlaps border staging"
.assert ALTERNATE_FRAME + HALF_FRAME <= .loword(PAINT_UNDO_BITS), error, "alternate viewport overlaps the drawing journal"
.assert PAINT_UNDO_BITS + MAP_SIZE / 16 <= PAINT_UNDO, error, "drawing journal bitmap overlaps the saved values"
.assert PAINT_UNDO_BITS + MAP_SIZE / 16 <= $7EB000, error, "drawing journal overlaps cartridge WRAM"
.assert ALTERNATE_TAIL + HALF_FRAME <= WRAM_TRANSFER + TRANSFER_SIZE, error, "alternate viewport exceeds transfer staging"
.assert ROWS .mod 2 = 0, error, "each viewport chunk must contain complete rows"
.assert SYSTEM_PALETTES + TRANSFER_SIZE <= ATTRIBUTE_FILES, error, "screen transfer banks overlap"
.assert ATTRIBUTE_FILES + TRANSFER_SIZE <= BORDER_LOW_DATA, error, "screen transfer banks overlap"
.assert SOUND_DATA + TRANSFER_SIZE <= BORDER_PCT_DATA, error, "screen transfer banks overlap"
.assert BORDER_PCT_DATA + BORDER_PCT_USED_BYTES <= BORDER_PCT_SECOND, error, "border map transfers overlap"
.assert BORDER_PCT_SECOND + BORDER_PCT_USED_BYTES <= WRAM_TRANSFER, error, "screen transfer banks overlap"
.assert WRAM_TRANSFER + TRANSFER_SIZE <= $10000, error, "screen transfer exceeds bank $7E"
.assert COLS .mod 4 = 0, error, "packed attributes require whole bytes per row"
.assert ATTRIBUTE_FILE_COUNT * ATTRIBUTE_FILE_SIZE <= TRANSFER_SIZE, error, "attribute files exceed transfer size"
.assert PAINT_PIXEL_LOW + PAINT_PIXEL_HALF <= $7E0000 + CARTRIDGE_WRAM, error, "pixel canvas overlaps cartridge space"
.assert .loword(PAINT_PIXEL_UNDO_LOW_TAIL) >= $0100, error, "pixel Undo overlaps direct page"
.assert .loword(PAINT_PIXEL_UNDO_HIGH_TAIL) + PAINT_PIXEL_UNDO_TAIL <= LEGACY_ROW_DATA, error, "pixel Undo overlaps cartridge ABI"
.assert $7E0000 + ALTERNATE_TAIL + HALF_FRAME <= vendor_region_table, error, "active sample regions overlap alternate viewport"
.assert VENDOR_PREFLIGHT_REGIONS * VENDOR_REGION_SIZE <= HALF_FRAME, error, "temporary sample regions exceed the inactive viewport"
.assert vendor_preflight_table + VENDOR_PREFLIGHT_REGIONS * VENDOR_REGION_SIZE <= $7E0000 + FRAME + FRAME_SIZE, error, "sample preflight overlaps other work RAM"
.assert sound_queue_full_screens < vendor_overlap_start, error, "sound queue overlaps sample upload state"
.assert vendor_move_dest_floor + 2 <= paint_mouse_steps, error, "sample move state overlaps drawing state"
.assert vendor_move_dest_floor + 2 <= startup_gain_fields, error, "startup gain overlaps sample move state"
.assert startup_gain_fields + 1 <= paint_mouse_steps, error, "startup gain overlaps drawing state"
.assert startup_gain_fields + 1 <= resident_gain_saved, error, "saved resident gain overlaps startup gain"
.assert resident_gain_saved + 1 <= paint_mouse_steps, error, "saved resident gain overlaps drawing state"
.assert VENDOR_SHIFT_MAX * VENDOR_SHIFT_SIZE <= VENDOR_PREFLIGHT_REGIONS * VENDOR_REGION_SIZE, error, "sample move candidates exceed preflight scratch"
.assert VENDOR_REGION_BYTES + VENDOR_SHIFT_MAX * VENDOR_SHIFT_SIZE <= VENDOR_WORK_BYTES, error, "sample moves overlap retained regions"
.assert $7F0000 <= $7E0000 + WRAM_TRANSFER + TRANSFER_SIZE, error, "SPC sample moves exceed transfer scratch"
.assert vendor_saved_regions + VENDOR_REGION_BYTES <= HOST_STACK_FLOOR, error, "saved sample regions overlap stack"
.assert HOST_STACK_TOP - HOST_STACK_FLOOR + 1 >= $100, error, "native stack must retain at least one page"
.assert .loword(PAINT_PIXEL_UNDO_LOW) + PAINT_PIXEL_UNDO_HEAD <= vendor_saved_regions, error, "saved sample regions overlap pixel Undo"
.assert paint_dirty_bits + MAP_SIZE / 16 <= palette_chart_open, error, "drawing state overlaps palette chart"
.assert paint_mixed_scan + 2 <= LEGACY_PACKET, error, "drawing journal overlaps packet storage"
.assert paint_erase_phase + 1 <= palette_export_first, error, "palette search overlaps drawing state"
.assert palette_export_first + 8 = palette_export_override, error, "palette search storage overlaps"
.assert palette_export_override + 2 <= vendor_metadata_end, error, "palette search overlaps sound state"
.assert viewport_prepared + 1 <= palette_export_positions, error, "palette search overlaps viewport state"
.assert palette_export_positions + 8 = palette_export_previous, error, "palette search storage overlaps"
.assert palette_export_previous + 6 <= commander_mute, error, "palette search overlaps commander state"
.assert .loword(PAINT_CELLS) >= FRAME + FRAME_SIZE, error, "drawing cells overlap frame staging"
.assert PAINT_CELLS + 32 * 28 * 2 <= $7E0000 + SYSTEM_PALETTES, error, "drawing cells overlap palette storage"
.assert BORDER_PCT_DATA + BORDER_PCT_USED_BYTES <= .loword(PAINT_UNDO), error, "border map overlaps drawing journal"
.assert PAINT_UNDO + 32 * 28 * 2 <= $7EE000, error, "drawing journal overlaps alternate border map"
.assert BORDER_PCT_SECOND + BORDER_PCT_USED_BYTES <= .loword(PAINT_MIXED_TILES), error, "alternate border map overlaps drawing tiles"
.assert PAINT_MIXED_TILES + 32 * 28 <= $7EF000, error, "drawing tiles overlap data transfer"
.assert PAINT_MIXED_CACHE + PAINT_CACHE_COUNT <= $7EF000, error, "drawing character cache overlaps data transfer"
.assert PAINT_MIXED_PREVIOUS + PAINT_CACHE_COUNT <= $7EB000, error, "second drawing cache overlaps cartridge WRAM"
.assert PAINT_MIXED_NEXT + PAINT_MIXED_COUNT <= PAINT_ERASE, error, "drawing free list overlaps erase marks"
.assert PAINT_MIXED_NEXT + PAINT_MIXED_COUNT <= PAINT_DETAIL_UNDO, error, "detail undo overlaps the free list"
.assert PAINT_DETAIL_UNDO + PAINT_DETAIL_BYTES <= PAINT_ERASE, error, "detail undo overlaps erase marks"
.assert PAINT_PIXEL_BASE + (PAINT_PIXEL_SLOTS + 1) * 16 <= USER_BORDER_TILES, error, "detail characters overlap user borders"
.assert LEGACY_PACKET + 16 <= paint_pixel, error, "pixel brush overlaps packet"
.assert paint_pixel_planes + 32 <= .loword(PAINT_DETAIL_CELLS), error, "pixel scratch overlaps detail tiles"
.assert .loword(PAINT_DETAIL_CELLS) + PAINT_DETAIL_BYTES <= CARTRIDGE_HOOK, error, "detail tiles overlap cartridge code"
.assert PAINT_DETAIL_CELLS + PAINT_DETAIL_BYTES <= PAINT_PIXEL_UNDO_LOW_END, error, "detail tiles overlap pixel Undo"
.assert PAINT_PIXEL_UNDO_LOW_END + PAINT_PIXEL_UNDO_LAST <= PAINT_PIXEL_UNDO_HIGH_END, error, "pixel Undo plane ends overlap"
.assert .loword(PAINT_PIXEL_UNDO_HIGH_END) + PAINT_PIXEL_UNDO_LAST <= CARTRIDGE_HOOK, error, "pixel Undo overlaps cartridge code"
.assert .loword(PAINT_PIXEL_UNDO_HIGH) >= CARTRIDGE_HOOK_END, error, "pixel Undo overlaps cartridge code"
.assert .loword(PAINT_PIXEL_UNDO_HIGH) + PAINT_PIXEL_UNDO_HEAD <= .loword(PAINT_PIXEL_UNDO_LOW), error, "pixel Undo planes overlap"
.assert BORDER_PCT_DATA + BORDER_PCT_USED_BYTES <= .loword(PAINT_PIXEL_UNDO_LOW_MIDDLE), error, "pixel Undo overlaps border map"
.assert .loword(PAINT_PIXEL_UNDO_LOW_MIDDLE) + PAINT_PIXEL_UNDO_MIDDLE <= .loword(PAINT_UNDO), error, "pixel Undo overlaps journal"
.assert BORDER_PCT_SECOND + BORDER_PCT_USED_BYTES <= .loword(PAINT_PIXEL_UNDO_HIGH_MIDDLE), error, "pixel Undo overlaps alternate border map"
.assert .loword(PAINT_PIXEL_UNDO_HIGH_MIDDLE) + PAINT_PIXEL_UNDO_MIDDLE <= .loword(PAINT_MIXED_TILES), error, "pixel Undo overlaps drawing tiles"
.assert PAINT_PIXEL_UNDO_HEAD .mod 16 = 0, error, "pixel Undo head splits a tile"
.assert PAINT_PIXEL_UNDO_MIDDLE .mod 16 = 0, error, "pixel Undo middle splits a tile"
.assert PAINT_PIXEL_UNDO_TAIL .mod 16 = 0, error, "pixel Undo tail splits a tile"
.assert PAINT_PIXEL_UNDO_LAST > 0, error, "final pixel Undo section is empty"
.assert PAINT_PIXEL_SLOTS .mod 8 = 0, error, "pixel slots require complete bitmap bytes"
.assert paint_pixel_used + PAINT_PIXEL_SLOTS / 8 <= paint_pixel_saved, error, "live and saved pixel bitmaps overlap"
.assert paint_pixel_saved + PAINT_PIXEL_SLOTS / 8 <= paint_pixel_slot, error, "pixel Undo bitmap overlaps edit state"
.assert paint_pixel_changed < paint_pixel_planes, error, "pixel edit state overlaps scratch planes"
.assert HOST_STACK_TOP < MAP_COPY, error, "host stack overlaps tilemap"
.assert PAINT_PIXEL_HIGH + PAINT_PIXEL_HALF <= PAINT_CELLS, error, "pixel canvas overlaps drawing cells"
.assert paint_detail_offset < LEGACY_PACKET, error, "detail scratch overlaps cartridge packets"
.assert paint_detail_offset < default_border_theme, error, "default border overlaps drawing scratch"
.assert default_border_theme + 2 <= LEGACY_PACKET, error, "default border overlaps the cartridge packet"
.assert PAINT_MIXED_COUNT < $FF, error, "drawing tile slots exceed their byte field"
.assert PAINT_ERASE + 32 * 28 / 2 <= $7EB000, error, "erase marks overlap cartridge WRAM"
.assert PAINT_MAP + MAP_SIZE / 2 <= USER_BORDER_MAP, error, "drawing map overlaps border"
.assert packet + 7 * 16 <= palettes, error, "command buffer overlaps palettes"
.assert VISIBLE_GAME_PALETTES >= LEGACY_ROW_DATA + 2, error, "held colors overlap capture ABI"
.assert VISIBLE_GAME_PALETTES + 32 <= mask_fill_color, error, "held colors overlap mask fill"
.assert mask_fill_color + 2 <= LEGACY_COMMAND, error, "mask fill overlaps command ABI"
.assert SECOND_TILES + (MASK_TILE + 1) * 8 <= BORDER_TILES, error, "viewport and border tiles overlap"
.assert BORDER_SECOND_TILES + $1000 <= MENU_TILES, error, "border tiles overlap menu"
.assert MENU_TILES + $1000 <= USER_BORDER_TILES, error, "menu overlaps user border tiles"
.assert USER_BORDER_MAP + MAP_SIZE / 2 <= MENU_MAP, error, "user border and menu maps overlap"
.assert MENU_TILES + $1000 <= MENU_MAP, error, "menu tiles overlap map"
.assert MENU_MAP + $0400 <= BORDER_MAP, error, "menu and border maps overlap"

.segment "CODE"
.a8
.i16
reset:
    sei
    cld
    clc
    xce
    rep #$38
.a16
    ldx #HOST_STACK_TOP
    txs
    lda #$0000
    tcd
    phk
    plb
    sep #$20
.a8
    stz NMITIMEN
    stz HDMAEN
    stz ICD_RUN
    ldx #0
    stx nmi_target
    stz nmi_target+2
    jsr reset_controllers
    jsr reset_commander
    jsr restart_capture
    stz viewport_recover
    stz viewport_pad_due
    stz viewport_prepared
    stz in_vblank
    stz mask_mode
    ldx #0
    stx mask_fill_color
    stz masked_game_palette_pending
    stz pending_packets
    stz cartridge_mode
    stz startup_visible
    stz header_bytes
    stz header_bytes+1
    stz legacy_capture_active
    lda #$60
    sta CARTRIDGE_HOOK
    ldx #WRAM_TRANSFER
    stx LEGACY_ROW_DATA
    stz attributes_dirty
    stz attribute_pending
    stz transfer_dest
    stz transfer_dest+1
    stz data_capture_budget
    stz system_palettes_valid
    stz attribute_files_valid
    lda #SECOND_BASE
    sta tile_base

    lda #$80
    sta INIDISP
    sta VMAIN                 ; Increment on the high VRAM data port
    lda #1
    sta BGMODE                ; Mode 1 gives BG1 4bpp and BG3 2bpp
    stz MOSAIC
    lda #>MAP
    sta BG3SC
    stz BG12NBA
    stz BG34NBA
    stz BG1HOFS
    stz BG1HOFS
    stz BG3HOFS
    stz BG3HOFS
    lda #$FF
    sta BG3VOFS               ; Keep the viewport aligned to its tilemap.
    sta BG3VOFS
    lda #4
    sta TM
    stz TS
    stz TMW
    stz TSW
    stz CGWSEL
    stz CGADSUB
    stz SETINI

    ldx #0
    stx VMADD
clear_tiles:
    stz VMDATA
    stz VMDATA+1
    inx
    cpx #(EMPTY_TILE + 1) * 8
    bne clear_tiles
    ; Keep a solid mask tile in each viewport tile set.
    jsr write_mask_tile
    ldx #SECOND_TILES + EMPTY_TILE * 8
    stx VMADD
    ldx #8
clear_second_empty:
    stz VMDATA
    stz VMDATA+1
    dex
    bne clear_second_empty
    jsr write_mask_tile

    ldx #0
copy_initial_map:
    lda tilemap + 2 * MAP_VIEWPORT_OFFSET,x
    sta MAP_COPY,x
    inx
    cpx #MAP_VIEWPORT_BYTES
    bne copy_initial_map
    ldx #MAP
    stx VMADD
    ldx #tilemap
    stx A1T
    ldx #MAP_SIZE
    stx DAS
    stz A1B
    jsr copy_vram
    ldx #MASK_MAP
    stx VMADD
    ldx #mask_tilemap
    stx A1T
    ldx #MAP_SIZE
    stx DAS
    jsr copy_boot_mask_map
    jsr reset_border
    jsr reset_user_border
    jsr reset_menu
    jsr reset_credits
    jsr default_palettes
    jsr apply_palettes
    lda #MASK_COLOR
    sta CGADD
    stz CGDATA
    stz CGDATA
    jsr prepare_cartridge_startup
    lda #$0F
    sta INIDISP
    jsr boot_audio

    lda #1
    sta NMITIMEN              ; Standard SNES automatic controller reads
    .if REGION = 0
    stz data_poll_serviced
    stz data_packet_pending
    stz legacy_explicit_poll
    .if !SGB2
    jsr wait_sgb1_guest_release
    .endif
    .else
    jsr prepare_pal_packet_service
    .endif
    jsr apply_controller_mode  ; Release the GB with the board's normal divider
    lda #1
    sta MEMSEL
    ; Run ordinary host polling through the FastROM mirror. The data
    ; bank and the cartridge-callable low-bank ABI keep their addresses.
    jml $800000 + poll

poll:
    jsr check_audio_owner
    .if REGION = 0
    jsr poll_ntsc_commands
    .else
    jsr poll_pal_commands
    .endif
    rep #$10
.i16
    lda cartridge_mode
    bpl poll_game
    jmp show_cartridge_error
poll_game:
    .if REGION = 0
    jsr try_ntsc_viewport
    bcc :+
    jmp viewport_accept
:
    .endif
    lda HVBJOY
    bmi vblank
    stz in_vblank
poll_active:
    ldx transfer_dest
    bne poll_capture
    lda sound_queued_screen
    bne poll_next
    lda mask_mode
    ora editor_still
    bne poll_next
poll_capture:
    jsr capture_row
poll_next:
    lda vendor_promoting
    beq poll_vendor_install_ready
    jsr service_vendor_promotion
    ; A pending screen requested this yield. Upload it as soon as the
    ; IPL is ready, without waiting for the next controller read.
    lda sound_transfer_ready
    beq :+
    jsr service_sound_transfer
:
    bra poll_next_packet
poll_vendor_install_ready:
    lda vendor_install_phase
    bne poll_vendor_install
    lda vendor_deferred_install
    beq poll_next_packet
    lda pending_sound
    .if !SGB2
    ; A completed cache copy can run the idle mixer during the SGB1
    ; startup ramp before the cartridge requests playback.
    ora vendor_cache_active
    .endif
    beq poll_next_packet
    ldx vendor_bank_end
    beq poll_next_packet
    jsr begin_deferred_vendor_install
    bra poll_next_packet
poll_vendor_install:
    jsr service_vendor_install
poll_next_packet:
    bra poll
vblank:
    lda in_vblank
    beq begin_vblank
    bra poll_active
begin_vblank:
    .if REGION = 0
    stz data_poll_serviced
    .else
    jsr begin_pal_packet_field
    .endif
    inc in_vblank
    jsr check_capture_budgets
    lda vendor_promoting
    beq check_driver_signature
    jsr watch_vendor_move
    dec vendor_promoting
    bne check_driver_signature
    jsr audio_offline
check_driver_signature:
    lda vendor_ready_budget
    beq check_palette_dirty
    dec vendor_ready_budget
    bne check_palette_dirty
    jsr audio_offline
check_palette_dirty:
    .if !SGB2
    jsr service_startup_gain
    .endif
    lda startup_visible
    beq startup_display_ready
    lda cartridge_mode
    bne finish_cartridge_startup
    jsr update_cartridge_startup
    jmp controller
finish_cartridge_startup:
    stz startup_visible
    lda #>MENU_MAP
    sta BG2SC
startup_display_ready:
    ; A plain viewport can start DMA before the menu and border work.
    ; Changes to those layers still use their regular ordered path.
    lda viewport_prepared
    .if REGION = 2
    bne prepared_viewport_layers
    jmp update_display_layers
prepared_viewport_layers:
    .else
    beq update_display_layers
    .endif
    lda palette_dirty
    ora attributes_dirty
    ora border_phase
    ora credits_active
    ora menu_open
    ora user_border
    ora user_border_dirty
    ora paint_visible
    ora paint_active
    ora paint_palette_active
    ora mask_mode
    ora editor_still
    ora menu_hide_border
    .if REGION = 2
    beq :+
    jmp update_display_layers
:
    .else
    bne update_display_layers
    .endif
    lda #5
    sta TM
    lda #>MAP
    sta BG3SC
    ; The sources and counts were set as soon as the image completed.
    ; This path only consumes the DMA window and the destination register.
    ldx #0
    lda tile_base
    beq begin_prepared_viewport
    ldx #SECOND_TILES
begin_prepared_viewport:
    lda mouse_connected
    ora commander_speed_progress
    ora credits_progress
    ora attract_combo
    bne prepared_first_half
    .if REGION = 2
    ; PAL can drain retained rows between halves after the NTSC deadline.
    ; Reserve the first half's DMA budget before the existing tail check.
    lda STAT78
    and #$10
    beq ntsc_prepared_window
    jsr latch_scanline
    bcc publish_pal_interleaved
    cmp #PAL_FIRST_DEADLINE - 256
    bcc publish_pal_interleaved
    bra prepared_first_half
ntsc_prepared_window:
    .endif
    jsr latch_scanline
    bcs prepared_first_half
    cmp #227
    bcs prepared_first_half
    stx VMADD
    lda viewport_prepared
    inc viewport_pad_due
    sta MDMAEN
    jmp viewport_commit
    .if REGION = 2
publish_pal_interleaved:
    stx VMADD
    ldx #FRAME
    lda capture_stage
    bne pal_first_source_ready
    ldx #ALTERNATE_FRAME
pal_first_source_ready:
    ldy #HALF_FRAME
    jsr prepare_display_chunk
    lda #1
    sta MDMAEN
    inc frame_ready
    stz viewport_prepared
    jsr recover_viewport_rows
    .if SGB2 = 0
    jsr sample_pal_early_slot
    .endif
    ; Tail payload plus setup needs fewer than 19 complete PAL lines.
    jsr latch_scanline
    bcc pal_tail_fits
    cmp #PAL_TAIL_DEADLINE - 256
    bcs pal_defer_tail
pal_tail_fits:
    ldx #0
    lda tile_base
    beq pal_publish_tail
    ldx #SECOND_TILES
pal_publish_tail:
    jmp viewport_second_half
pal_defer_tail:
    jmp viewport_dma_done
    .endif
prepared_first_half:
    jmp viewport_first_half
update_display_layers:
    lda palette_dirty
    beq palette_ready
    jsr apply_palettes
palette_ready:
    jsr update_user_border
    lda credits_active
    beq normal_display
    jsr publish_credits
    lda credits_active
    bne credits_display
    jsr apply_palettes
    bra normal_display
credits_display:
    jmp controller
normal_display:
    jsr set_mask_display
    ldx transfer_dest
    bne credits_display       ; Keep the ICD row receiver ahead of VRAM DMA.
    jsr publish_paint
    bcs credits_display       ; A map clear takes this frame's DMA budget.
    lda editor_dirty
    beq editor_ready
    jsr draw_palette_editor
    bra credits_display
editor_ready:
    jsr draw_palette_code
    jsr draw_editor_selection
    lda menu_dirty
    beq menu_ready
    lda palette_editor
    bne menu_ready
    jsr draw_menu_cursor
menu_ready:
    lda attributes_dirty
    beq attributes_ready
    jsr publish_attributes     ; Reserve this VBlank for the complete map upload.
    jmp controller
attributes_ready:
    lda border_phase
    beq viewport_ready
    jsr publish_border
    jmp controller
viewport_ready:
    lda mask_mode
    ora editor_still
    bne viewport_unavailable
    lda frame_ready
    bne viewport_target
    .if REGION = 2
    jsr await_pal_final_row
    bcc viewport_unavailable
    ldx #0
    lda tile_base
    beq viewport_late_pal_commit
    ldx #SECOND_TILES
viewport_late_pal_commit:
    jmp publish_pal_interleaved
    .endif
viewport_unavailable:
    jmp controller
    ; Upload the complete image when the full VBlank budget is available.
    ; Later starts keep the two-half path and the previous visible tile set.
viewport_target:
    ldx #0
    lda tile_base
    beq target_ready
    ldx #SECOND_TILES
target_ready:
    lda frame_ready
    cmp #2
    bne check_viewport_budget
    jmp viewport_second_half
check_viewport_budget:
    ; Poll the mouse after the shorter transfer. A full upload can carry
    ; its manual serial reads across the end of the SNES input frame.
    lda mouse_connected
    bne viewport_first_half
    ; A split leaves enough of this VBlank to sample each pending
    ; shoulder-sequence edge even when a frame is ready at blank entry.
    lda commander_speed_progress
    ora credits_progress
    ora attract_combo
    bne viewport_first_half
    stx VMADD
    ldx #FRAME
    lda capture_stage
    bne prepare_first_stage
    ldx #ALTERNATE_FRAME
    ldy #1 | (<VMDATA << 8)
    sty DMAP + $10
    ldy #ALTERNATE_TAIL
    sty A1T + $10
    ldy #HALF_FRAME
    sty DAS + $10
    lda #$7E
    sta A1B + $10
    lda #3
    bra prepare_viewport
prepare_first_stage:
    ldy #FRAME_SIZE
    lda #1
prepare_viewport:
    sta viewport_dma_mask
    jsr prepare_display_chunk
    jsr latch_scanline
    bcs shorten_prepared_viewport
    cmp #227
    bcs shorten_prepared_viewport
    ; NTSC has at least 35 full blank lines left. That allows 46,336
    ; active master clocks even with refresh, against 46,080 for the data.
    lda viewport_dma_mask
    inc viewport_pad_due
    sta MDMAEN
    bra viewport_commit
viewport_first_half:
    stx VMADD
    ldx #FRAME
    lda capture_stage
    bne first_half_source_ready
    ldx #ALTERNATE_FRAME
first_half_source_ready:
    ldy #HALF_FRAME
    jsr prepare_display_chunk
shorten_prepared_viewport:
    ; A split transfer must finish through viewport_second_half. Keeping
    ; the full-image channels armed sends the next field down the fast path.
    stz viewport_prepared
    ldy #HALF_FRAME
    sty DAS
    lda #1
    sta MDMAEN
    inc frame_ready
    bra viewport_dma_done
viewport_second_half:
    rep #$20
.a16
    txa
    clc
    adc #HALF_FRAME / 2
    sta VMADD
    sep #$20
.a8
    ldx #FRAME + HALF_FRAME
    lda capture_stage
    bne second_half_source_ready
    ldx #ALTERNATE_TAIL
second_half_source_ready:
    ldy #HALF_FRAME
    jsr prepare_display_chunk
    lda #1
    sta MDMAEN
viewport_commit:
    stz viewport_prepared
    lda tile_base
    sta BG34NBA
    eor #SECOND_BASE
    sta tile_base
viewport_accept:
    stz frame_ready
    lda capture_complete
    beq viewport_dma_done
    jsr queue_captured_frame
viewport_dma_done:
    inc viewport_recover
controller:
    lda viewport_pad_due
    beq wait_for_controller
    stz viewport_pad_due
    ; A full viewport DMA starts before line 227 and takes at least
    ; 33 lines. JOY1–4 already hold this frame's completed auto-read
    ; even if the late CPU access is just outside VBlank.
    jsr service_viewport_recovery
    bra sample_controller
wait_for_controller:
    jsr wait_pad_read
    bcs sample_controller
    ; A late full DMA can reach the next field. Recover the bounded
    ; ICD rows even if the controller window was missed.
    jsr service_viewport_recovery
    jmp poll
sample_controller:
    jsr read_menu_pad
    lda credits_active
    bne credits_gamepad
    jsr forward_pads
    bra process_pending_commands
credits_gamepad:
    lda #$FF
    sta PAD1
process_pending_commands:
    jsr service_viewport_recovery
check_sound_pending:
    lda sound_transfer_ready
    beq check_attribute_pending
    jsr service_sound_transfer
check_attribute_pending:
    lda attribute_pending
    beq continue_poll
    stz attribute_pending
    jsr receive_attributes      ; Run long map updates after this frame's pad read.
continue_poll:
    jmp poll

    .if REGION = 0
    .include "viewport_ntsc.asm"
    .endif

    .if REGION = 2
    .pushseg
    .segment "LATE_CODE"

; The final guest row can become available shortly after SNES VBlank
; entry. Wait only when it is the one row still needed for a frame.
await_pal_final_row:
    lda next_row
    cmp #ROWS - 1
    bne pal_wait_unavailable
    lda mouse_connected
    ora commander_speed_progress
    ora credits_progress
    ora attract_combo
    bne pal_wait_unavailable
    lda STAT78
    and #$10
    beq pal_wait_unavailable
pal_wait_final_row:
    ; Preserve time for both halves, including capture of the final row.
    jsr latch_scanline
    bcc pal_capture_final_row
    cmp #PAL_FIRST_DEADLINE - 256 - 4
    bcs pal_wait_unavailable
pal_capture_final_row:
    jsr capture_row
    lda frame_ready
    bne pal_frame_became_ready
    lda next_row
    cmp #ROWS - 1
    beq pal_wait_final_row
pal_wait_unavailable:
    clc
    rts
pal_frame_became_ready:
    sec
    rts
    .popseg
    .endif

service_viewport_recovery:
    lda viewport_recover
    beq viewport_recovery_done
    stz viewport_recover
    ldx transfer_dest
    bne viewport_recovery_done
    lda mask_mode
    ora editor_still
    bne viewport_recovery_done
    jmp recover_viewport_rows
viewport_recovery_done:
    rts

; Watch the ICD write buffer. A change to the following row releases the
; previous row for reading. If polling fell behind, discard the partial
; image rather than reading a buffer that may already have been reused.
; The final LCD row can saturate at 17 during GB VBlank.
capture_row:
    lda LCD_ROW
    and #$FB
    sta new_status
compare_row_status:
    lda new_status
    cmp old_status
    bne row_changed
    rts
row_changed:
    lda old_status
    and #3
    eor new_status
    and #3
    bne row_bank_changed
    jmp row_advance
row_bank_changed:
    lda old_status
    lsr a
    lsr a
    lsr a
    cmp next_row
    bne skip_row_capture
    lda capture_complete
    beq check_row_successor
skip_row_capture:
    jmp row_advance
check_row_successor:
    ldy transfer_dest
    bne check_row_number
    lda frame_ready
    beq check_row_number
    lda in_vblank
    bne check_row_number
    ; An ICD read during the last two visible lines can leave too
    ; little VBlank for the ready image. Keep the row for recovery.
    jsr latch_scanline
    bcs check_row_number
    cmp #223
    bcc check_row_number
    cmp #227
    bcc row_deferred
check_row_number:
    lda next_row
    cmp #ROWS - 1
    beq row_capture
    lda new_status
    lsr a
    lsr a
    lsr a
    dec a
    cmp next_row
    beq row_capture
    jmp row_advance
row_deferred:
    rts
row_capture:
    ; The ICD can advance outside the 18 display rows. The invalid
    ; next_row sentinel must never index either row address table.
    lda next_row
    cmp #ROWS
    bcc valid_capture_row
    jmp row_advance
valid_capture_row:
    ; Select the completed ring bank just before DMA. A status transition
    ; can occur between the first read and programming the DMA registers.
    rep #$20
.a16
    lda next_row
    and #$00FF
    asl a
    tax
    ldy transfer_dest
    bne transfer_row_address
    sep #$20
    .a8
    lda capture_stage
    rep #$20
    .a16
    bne alternate_row_address
    lda row_offsets,x
    clc
    adc #FRAME
    bra row_address_ready
alternate_row_address:
    lda alternate_row_offsets,x
    bra row_address_ready
transfer_row_address:
    lda row_offsets,x
    ; A waiting sound screen follows the alternate viewport row layout.
    cpy #QUEUED_SOUND_CAPTURE
    bne ordinary_transfer_row
    cmp #HALF_FRAME
    bcc ordinary_transfer_row
    clc
    adc #ALTERNATE_TAIL - HALF_FRAME
    bra row_address_ready
ordinary_transfer_row:
    clc
    adc transfer_dest
row_address_ready:
    sta WMADD
    sep #$20
.a8
    stz WMADDH
    ldx #LCD_DATA
    stx A1T
    ldx #ROW_BYTES
    cpy #0
    beq row_size_ready
    cpy #BORDER_PCT_DATA
    beq row_border_size
    cpy #BORDER_PCT_SECOND
    beq row_border_size
    lda next_row
    cmp #TRANSFER_ROWS - 1
    bne row_size_ready
    ldx #(TRANSFER_SIZE - (TRANSFER_ROWS - 1) * ROW_BYTES)
    bra row_size_ready
row_border_size:
    ; PCT_TRN still follows the complete transfer cadence. Retain the
    ; map and CGRAM data, which end partway through its seventh row.
    lda next_row
    cmp #(BORDER_PCT_USED_BYTES / ROW_BYTES)
    bcc row_size_ready
    beq row_final_border_bytes
    jmp row_copy_verified
row_final_border_bytes:
    ldx #(BORDER_PCT_USED_BYTES .mod ROW_BYTES)
row_size_ready:
    stx DAS
    stz A1B
    lda #$08                  ; Fixed A-bus source, one B-bus register
    sta DMAP
    lda #<WMDATA
    sta BBAD
    lda LCD_ROW
    eor new_status
    and #$FB
    bne row_status_changed
select_completed_row:
    lda old_status
    and #3
    sta ROW_SELECT
    lda #1
    sta MDMAEN
    ; Reject a row if its bank became the write head during the copy.
    lda LCD_ROW
    eor old_status
    and #3
    beq row_advance
row_copy_verified:
    inc next_row
    cpy #0
    bne transfer_row_done
    lda next_row
    cmp #ROWS
    beq viewport_rows_complete
    ; A successful recovery uses the zero alias only while finishing
    ; the previous frame. Keep the row cursor through the alias.
    lda new_status
    and #$F8
    bne row_advance
    ; In the recovery loop a zero status can reach DMA only through
    ; the qualified same-bank alias path. Leave the cursor there.
    lda new_status
    sta old_status
    rts
viewport_rows_complete:
    lda frame_ready
    beq first_capture_ready
    inc capture_complete
    bra row_advance
first_capture_ready:
    jsr queue_captured_frame
    bra row_advance
transfer_row_done:
    lda next_row
    cmp #TRANSFER_ROWS
    bne row_advance
    jsr finish_screen_transfer
    jmp restart_capture
row_advance:
    .if REGION = 0 .and SGB2
    jmp advance_capture_status
    .else
    lda new_status
    sta old_status
    and #$F8
    bne row_return
    lda capture_complete
    bne row_return
    stz next_row
    .endif
row_return:
    rts

row_status_changed:
    ; A host may expose the scanout sentinel as row 18 before resetting
    ; the row number to zero for VBlank. Both statuses name the same
    ; write bank. A retained viewport row stays safe across the alias.
    ; Screen transfers retain the existing row-17-only exception.
    cmp #(ROWS << 3)
    bne row_advance
    lda new_status
    and #$F8
    cmp #(ROWS << 3)
    bne row_advance
    cpy #0
    bne check_transfer_final_row
    lda new_status
    sta recover_origin
    .if REGION = 0 .and SGB2
    jmp select_completed_row
    .else
    bra select_completed_row
    .endif
check_transfer_final_row:
    lda next_row
    cmp #ROWS - 1
    bne row_advance
    .if REGION = 0 .and SGB2
    jmp select_completed_row
    .else
    bra select_completed_row
    .endif

; A bounded viewport DMA can leave up to three complete rows in the ring.
; Use the current write head to find a retained row, then recheck the head
; during setup. On line 17 the status can saturate as GB VBlank begins.
recover_viewport_rows:
    lda capture_complete
    bne row_return
    lda #2
    sta recover_retries
    lda old_status
    sta recover_origin
recover_viewport_next:
    lda LCD_ROW
    and #$FB
    sta new_status
    lsr a
    lsr a
    lsr a
    cmp #ROWS - 1
    bcc recover_visible_row
    jmp recover_last_visible_row
recover_visible_row:
    cmp next_row
    bcc :+
    jmp recover_row_distance
:
    cmp #4
    bcc :+
    jmp invalidate_capture_position
:
    ; A wrap can be inferred only from the last visible tile rows.
    ; The invalidated $FF status does not establish a frame boundary.
    pha
    lda recover_origin
    cmp #$FF
    bne :+
    jmp invalidate_wrapped_capture
:
    .if REGION = 0
    ; Four rows can elapse from an explicit row-14 origin to the
    ; VBlank alias. The bank check below resolves this transition.
    cmp #((ROWS - 4) << 3)
    .else
    cmp #((ROWS - 3) << 3)
    .endif
    bcs :+
    jmp invalidate_wrapped_capture
:
    ; A zero row with the same write bank as explicit row 18 still
    ; names that completed guest image. A later write bank starts
    ; the next image and uses the ordinary wrap path.
    lda new_status
    and #$F8
    bne recover_start_at_zero
    lda recover_origin
    .if REGION = 0
    lsr a
    lsr a
    lsr a
    cmp #ROWS
    beq recover_zero_alias_known
    ; A viewport DMA can hide the explicit row-18 status. For the
    ; last three rows, advancing to the VBlank head has the same bank
    ; progression as the intervening row boundaries.
    eor #$FF
    clc
    adc #ROWS + 1
    clc
    adc recover_origin
    bra recover_verify_zero_alias
recover_zero_alias_known:
    lda recover_origin
recover_verify_zero_alias:
    .else
    and #$F8
    cmp #(ROWS << 3)
    bne recover_start_at_zero
    lda recover_origin
    .endif
    eor new_status
    and #3
    bne recover_start_at_zero
    .if REGION = 0
    lda new_status
    ora #(ROWS << 3)
    sta recover_origin
    .endif
    pla
    lda #ROWS
    bra recover_row_distance
recover_start_at_zero:
    ; A completed row 17 leaves next_row at 18. An unfinished old
    ; frame is discarded here before any rows from the new frame copy.
    stz next_row
    pla
    bra recover_row_distance
recover_last_visible_row:
    ; Some ICD hosts explicitly report row 18 before the VBlank alias.
    ; Its bank can equal that of the recovery origin four rows earlier.
    cmp #ROWS
    bne :+
    lda new_status
    sta recover_origin
    lda #ROWS
    bra recover_row_distance
:
    ; The high row bits are saturated through GB VBlank. In the final
    ; visible rows, use the write-bank progression from the last
    ; unsaturated row to distinguish row 17 from the end of that row.
    lda recover_origin
    lsr a
    lsr a
    lsr a
    .if REGION = 0
    cmp #ROWS - 5
    .else
    cmp #ROWS - 4
    .endif
    bcc recover_last_row_ordinary
    cmp #17
    bcs recover_last_row_ordinary
    lda new_status
    sec
    sbc recover_origin
    and #3
    sta old_status
    lda recover_origin
    lsr a
    lsr a
    lsr a
    clc
    adc old_status
    cmp #17
    .if REGION = 0
    bcs :+
    ; Row 17 in the high bits rules out an earlier head. If the
    ; bank delta places it before row 17, the ring made a full turn.
    ; The following distance check still limits reads to three banks.
    adc #4
:
    .else
    bcc invalidate_capture_position
    .endif
    cmp #19
    bcc :+
    jmp invalidate_capture_position
:
    bra recover_row_distance
recover_last_row_ordinary:
    jmp compare_row_status
recover_row_distance:
    sec
    sbc next_row
    beq recover_position
    cmp #4
    bcc :+
    jmp invalidate_capture_position
:
    sta old_status
    lda new_status
    sec
    sbc old_status
    and #3
    sta old_status
    lda next_row
    pha
    jsr row_capture
    pla
    cmp next_row
    bne recover_row_copied
    ; A late write-head change blocks this read, but the wanted bank may
    ; still be complete. Recompute its distance before abandoning it.
    dec recover_retries
    beq invalidate_capture_position
    jmp recover_viewport_next
recover_row_copied:
    lda capture_complete
    bne recover_row_return
    .if REGION = 0
    lda old_status
    and #$F8
    beq :+
    cmp #((ROWS - 1) << 3)
    bcs :+
    ; A verified copy under an unsaturated head establishes a new
    ; origin for a subsequent ambiguous row-17 observation.
    lda old_status
    sta recover_origin
:
    .endif
    jmp recover_viewport_next
recover_row_return:
    rts
recover_position:
    jmp row_advance
invalidate_wrapped_capture:
    pla
invalidate_capture_position:
    lda #ROWS
    sta next_row
    lda #$FF
    sta old_status
    rts

queue_captured_frame:
    stz capture_complete
    lda capture_stage
    eor #1
    sta capture_stage
    lda #1
    sta frame_ready
    ; Reserve the upper DMA channels for the complete ready image.
    ; Channel zero remains available to capture ICD rows and update
    ; other display layers. Reset and screen transfers invalidate this.
    ldx #1 | (<VMDATA << 8)
    stx DMAP + $60
    lda #$7E
    sta A1B + $60
    lda capture_stage
    beq prepare_alternate_viewport
    ldx #FRAME
    stx A1T + $60
    ldx #FRAME_SIZE
    stx DAS + $60
    lda #$40
    sta viewport_prepared
    rts
prepare_alternate_viewport:
    stx DMAP + $70
    lda #$7E
    sta A1B + $70
    ldx #ALTERNATE_FRAME
    stx A1T + $60
    ldx #ALTERNATE_TAIL
    stx A1T + $70
    ldx #HALF_FRAME
    stx DAS + $60
    stx DAS + $70
    lda #$C0
    sta viewport_prepared
    rts

restart_capture:
    .if REGION = 0 .and SGB2
    stz data_wait_row_zero
    .endif
    stz viewport_prepared
    stz frame_ready
    stz capture_stage
    stz capture_complete
    bra invalidate_capture_position

copy_vram:
    lda #1                   ; Incrementing source, alternating $2118/$2119
    sta DMAP
    lda #<VMDATA
    sta BBAD
    lda #1
    sta MDMAEN
    rts

prepare_display_chunk:
    stx A1T
    lda #$7E
    sta A1B
    sty DAS
    lda #1
    sta DMAP
    lda #<VMDATA
    sta BBAD
    rts

; A = low eight bits and C = ninth bit of the same latched scanline.
latch_scanline:
    lda SLHV
    lda STAT78
    lda OPVCT
    pha
    lda OPVCT
    lsr a
    pla
    rts

.if REGION = 0 .and SGB2 = 0
.pushseg
.segment "LATE_CODE"
; The original SGB1 host releases the guest late on line 239. Keeping
; this phase aligns its LCD restart with the early-field DATA_TRN slot.
wait_sgb1_guest_release:
    jsr latch_scanline
    bcs wait_sgb1_guest_release
    cmp #239
    bne wait_sgb1_guest_release
    lda OPHCT
    cmp #117
    bcc wait_sgb1_guest_release
    lda OPHCT
    lsr a
    bcs wait_sgb1_guest_release
    rts
.popseg
.endif

.if REGION = 0
.pushseg
.segment "LATE_CODE"

; Keep track of the first ordinary polling opportunity even when no
; transfer is staged. This prevents a just-arrived packet from taking
; the same field's window after a low poll.
poll_ntsc_commands:
    lda cartridge_mode
    cmp #2
    bne read_ntsc_packet
    jsr latch_scanline
    bcs read_ntsc_packet
    cmp #220
    bcs read_ntsc_packet
    .if SGB2
    ; Its independent guest clock keeps the existing launch. Translate
    ; the original line-21/22 slot by the observed 88-line LCD offset.
    cmp #109
    bcc read_ntsc_packet
    ldy #336
    .else
    cmp #25
    bcc read_ntsc_packet
    ldy #264
    .endif
    bne data_poll_slot_open
    lda OPHCT
    pha
    lda OPHCT
    and #1
    xba
    pla
    rep #$20
    .a16
    sty data_poll_dot
    cmp data_poll_dot
    sep #$20
    .a8
    bcc read_ntsc_packet
data_poll_slot_open:
    lda data_poll_serviced
    bne read_ntsc_packet
    inc data_poll_serviced
    lda data_packet_pending
    beq read_data_poll_slot
dispatch_staged_data_packet:
    stz data_packet_pending
    jsr dispatch_received_packet
    rep #$10
.i16
    rts
read_data_poll_slot:
    jsr receive_packet
    rep #$10
.i16
    lda data_packet_pending
    bne dispatch_staged_data_packet
    rts
read_ntsc_packet:
    lda data_packet_pending
    bne data_poll_done
    jmp receive_packet
data_poll_done:
    rts
.popseg
.endif

    .if REGION = 2
    .include "commands_pal.asm"
    .endif

write_mask_tile:
    ldx #8
    lda #$FF                  ; Plane 0 set, plane 1 clear, for every row
mask_tile_line:
    sta VMDATA
    stz VMDATA+1
    dex
    bne mask_tile_line
    rts

interrupt:
    rti

.include "commands.asm"
.include "attributes.asm"
.include "transfers.asm"
.include "border.asm"
.include "controllers.asm"
.include "commander.asm"
.include "mouse.asm"
.include "audio.asm"
.include "menu.asm"
.include "palette_editor.asm"
.include "palette_chart.asm"
.include "palette_code.asm"
.include "paint.asm"
.include "paint_detail.asm"
.include "paint_pixel.asm"
.include "user_border.asm"
.include "credits.asm"
.include "wram_commands.asm"
.include "cartridge_abi.asm"
.include "cartridge.asm"

.segment "RODATA"
palette:
    .word $7FFF, $56B5, $294A, $0842
.ifdef CUSTOM_INITIAL_PALETTE
initial_custom_palette:
    .incbin "custom-palette.bin"
    .assert * - initial_custom_palette = 8, error, "Custom palette must have four RGB555 words"
.else
initial_custom_palette = palette
.endif

row_offsets:
    .repeat ROWS, row
        .word row * ROW_BYTES
    .endrepeat
    .if REGION = 0
ntsc_row_addresses:
    .repeat ROWS, row
        .word FRAME + row * ROW_BYTES
    .endrepeat
    .endif
alternate_row_offsets:
    .repeat ROWS / 2, row
        .word ALTERNATE_FRAME + row * ROW_BYTES
    .endrepeat
    .repeat ROWS / 2, row
        .word ALTERNATE_TAIL + row * ROW_BYTES
    .endrepeat

tilemap:
    .repeat 32, row
        .repeat 32, column
            .if (row >= 5) .and (row < 5 + ROWS) .and (column >= 6) .and (column < 6 + COLS)
                .word (row - 5) * COLS + column - 6
            .else
                .word EMPTY_TILE
            .endif
        .endrepeat
    .endrepeat

.segment "LATE_CODE"
copy_boot_mask_map:
    lda #3
    sta A1B
    jsr copy_vram
    stz A1B
    rts

.segment "BOOT_MAPS"
mask_tilemap:
    .repeat 32, row
        .repeat 32, column
            .if (row >= 5) .and (row < 5 + ROWS) .and (column >= 6) .and (column < 6 + COLS)
                .word MASK_TILE | (MASK_PALETTE << 10)
            .else
                .word EMPTY_TILE
            .endif
        .endrepeat
    .endrepeat

.segment "HEADER"
    .byte "00"                 ; Extended header, no publisher identity
.if SGB2
    .byte "042J"               ; SGB2 board selector in header-based emulators
.else
    .byte "GBB1"
.endif
    .res 10
.if SGB2
    .byte "Super GAMEBOY2       "   ; Board identifier for name-based emulators
.else
    .byte "Super GAMEBOY        "
.endif
.if SGB2
    .byte $30,$E3,9,0,REGION,$33,0 ; Fast-capable LoROM, SGB hardware, 512 KiB
.else
    .byte $20,$E3,8,0,REGION,$33,0 ; LoROM, SGB hardware, 256 KiB
.endif
    .word 0,0                 ; Patched by the reproducible builder
    .word 0,0,interrupt,interrupt,interrupt,cartridge_nmi,0,interrupt
    .word 0,0,interrupt,0,interrupt,cartridge_nmi,reset,interrupt
