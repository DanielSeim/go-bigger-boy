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
paint_x = $038C
paint_y = $038D
paint_color = $038E
paint_whole_screen = $038F
paint_undo_value = $0390
paint_undo_cell = $0391         ; Word, $FFFF until a tile changes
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
vendor_instrument_mask = $03EB ; Eight-byte mask. Admitted instrument descriptors.
vendor_source_mask = $03F3    ; Four bytes. Admitted sample-directory entries.
commander_speed_progress = $03F7
commander_speed_deadline = $03F8
commander_boot_pad = $03F9
commander_fast_allowed = $03FA
vendor_descriptor = $0400     ; Eighteen bytes transferred to SPC RAM at $0510.
vendor_metadata_end = $03CD   ; Word. Exclusive index of a metadata span.
vendor_new_end = $03B4         ; Word.
paint_pad_buttons = $03B6      ; Word. Held buttons from the panel owner.
paint_motion = $03B8           ; Pad or mouse directions in drawing mode.
paint_direction = $03B9        ; Current held pad directions.
paint_repeat = $03BA           ; Byte. VBlanks until the next pad step.
paint_previous_cell = $03AD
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
CUSTOM_PALETTE_ID = USER_PALETTE_COUNT
MAP_COPY   = $1000             ; CPU-visible mirror of the normal SNES tilemap
CARTRIDGE_HOOK = $0800
CARTRIDGE_CODE = $0A00
LEGACY_COMMAND = $02C2
LEGACY_ROW_DATA = $0284        ; Word. DATA_TRN intermediate area in bank $7E.
LEGACY_PACKET = $0600
MAP_SIZE   = 32 * 32 * 2
FRAME_SIZE = ROWS * ROW_BYTES
HALF_FRAME = FRAME_SIZE / 2
TRANSFER_SIZE = $1000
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
WRAM_TRANSFER = $F000          ; Staging bank for DATA_TRN
SECOND_TILES = $1000           ; VRAM word address for the inactive tile set
SECOND_BASE  = SECOND_TILES / $1000
MAP        = $7C00             ; SNES VRAM word address
BLACK_MAP  = $7800
BORDER_MAP = $7400
BORDER_TILES = $2000           ; 256 4bpp tiles in each of two VRAM sets
BORDER_SECOND_TILES = $3000
MENU_TILES = $4000
MENU_MAP = $7000
USER_BORDER_TILES = $5000
FINE_PAINT_TILES = $5200
CREDITS_MAP = $6400
USER_BORDER_MAP = $6C00
PAINT_MAP = $6800
PAINT_CELLS = $7E3800          ; Quadrant mask and color per tile, outside cartridge WRAM.
PAINT_ERASE = $7E3C00          ; Separate per-tile eraser preview masks.
EMPTY_TILE = ROWS * COLS
BLACK_TILE = EMPTY_TILE + 1

old_status   = $00
new_status   = $01
next_row     = $02
pending_packets = $03
frame_ready  = $04             ; 0 collecting, 1 complete, 2 first half published
in_vblank    = $05
pad          = $06
tile_base    = $07             ; BG12NBA value of the next tile set
mask_mode    = $08
palette_dirty = $09
palette_colors_left = $0A
palette_pair = $0B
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
audio_state = $D5              ; Zero until the resident SPC handshake succeeds
audio_token = $D6
audio_version = $D7
sound_transfer_ready = $D8
sound_block_length = $DA      ; Word
sound_block_target = $DC      ; Word
sound_upload_token = $DE
sound_block_index = $E0       ; Word
menu_open = $E2                ; Zero, port 1/mouse, or port 2 gamepad.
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
data_target = $F0             ; Three-byte SNES address
jump_target = $F3
cartridge_mode = $F6           ; 0 awaiting header, 1 DMG, 2 enhanced, $80 invalid
header_bytes = $F8             ; Word, count of stored payload bytes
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
.assert SYSTEM_PALETTES + TRANSFER_SIZE <= ATTRIBUTE_FILES, error, "screen transfer banks overlap"
.assert ATTRIBUTE_FILES + TRANSFER_SIZE <= BORDER_LOW_DATA, error, "screen transfer banks overlap"
.assert SOUND_DATA + TRANSFER_SIZE <= BORDER_PCT_DATA, error, "screen transfer banks overlap"
.assert BORDER_PCT_DATA + 2 * TRANSFER_SIZE <= WRAM_TRANSFER, error, "screen transfer banks overlap"
.assert WRAM_TRANSFER + TRANSFER_SIZE <= $10000, error, "screen transfer exceeds bank $7E"
.assert COLS .mod 4 = 0, error, "packed attributes require whole bytes per row"
.assert ATTRIBUTE_FILE_COUNT * ATTRIBUTE_FILE_SIZE <= TRANSFER_SIZE, error, "attribute files exceed transfer size"
.assert MAP_COPY + MAP_SIZE <= $1800, error, "tilemap overlaps cartridge space"
.assert .loword(PAINT_CELLS) >= FRAME + FRAME_SIZE, error, "drawing cells overlap frame staging"
.assert PAINT_CELLS + MAP_SIZE / 2 <= PAINT_ERASE, error, "drawing cells overlap erase marks"
.assert .loword(PAINT_ERASE) + MAP_SIZE / 2 <= SYSTEM_PALETTES, error, "erase marks overlap palette storage"
.assert PAINT_MAP + MAP_SIZE / 2 <= USER_BORDER_MAP, error, "drawing map overlaps border"
.assert packet + 7 * 16 <= palettes, error, "command buffer overlaps palettes"
.assert SECOND_TILES + (BLACK_TILE + 1) * 8 <= BORDER_TILES, error, "viewport and border tiles overlap"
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
    ldx #$0FFF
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
    ldx #interrupt
    stx nmi_target
    stz nmi_target+2
    jsr reset_controllers
    jsr reset_commander
    stz frame_ready
    stz viewport_recover
    stz in_vblank
    stz mask_mode
    stz pending_packets
    stz cartridge_mode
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
    stz system_palettes_valid
    stz attribute_files_valid
    lda #SECOND_BASE
    sta tile_base
    lda #ROWS
    sta next_row
    lda #$FF
    sta old_status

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
    sta BG1VOFS               ; Rendering starts at scroll + 1
    sta BG1VOFS
    sta BG3VOFS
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
    ; Shade 1 of reserved palette 4 is black. Keep a solid tile in each set.
    jsr write_black_tile
    ldx #SECOND_TILES + EMPTY_TILE * 8
    stx VMADD
    ldx #8
clear_second_empty:
    stz VMDATA
    stz VMDATA+1
    dex
    bne clear_second_empty
    jsr write_black_tile

    ldx #0
copy_initial_map:
    lda tilemap,x
    sta MAP_COPY,x
    inx
    cpx #MAP_SIZE
    bne copy_initial_map
    jsr publish_attributes
    ldx #BLACK_MAP
    stx VMADD
    ldx #black_tilemap
    stx A1T
    ldx #MAP_SIZE
    stx DAS
    stz A1B
    jsr copy_vram
    jsr reset_border
    jsr reset_user_border
    jsr reset_menu
    jsr reset_credits
    jsr default_palettes
    jsr apply_palettes
    lda #17                   ; BG3 palette 4, shade 1
    sta CGADD
    stz CGDATA
    stz CGDATA
    jsr boot_audio

    lda #$0F
    sta INIDISP
    lda #1
    sta NMITIMEN              ; Standard SNES automatic controller reads
    jsr apply_controller_mode  ; Release the GB with the board's normal divider

poll:
    jsr check_audio_owner
    jsr receive_packet
    rep #$10
.i16
    lda cartridge_mode
    bpl poll_game
    jmp show_cartridge_error
poll_game:
    ldx transfer_dest
    bne poll_capture
    lda mask_mode
    ora editor_still
    bne poll_vblank
poll_capture:
    jsr capture_row
poll_vblank:
    lda HVBJOY
    bmi vblank
    stz in_vblank
    bra poll
vblank:
    lda in_vblank
    beq begin_vblank
    jmp poll
begin_vblank:
    inc in_vblank
    lda vendor_ready_budget
    beq check_palette_dirty
    dec vendor_ready_budget
    bne check_palette_dirty
    jsr audio_offline
check_palette_dirty:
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
    bne controller
    lda frame_ready
    beq controller
    ; Upload the complete image when the full VBlank budget is available.
    ; Later starts keep the two-half path and the previous visible tile set.
    ldx #0
    lda tile_base
    beq target_ready
    ldx #SECOND_TILES
target_ready:
    lda frame_ready
    cmp #2
    beq viewport_second_half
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
    lda SLHV
    lda STAT78
    lda OPVCT
    tay
    lda OPVCT
    lsr a
    bcs viewport_first_half
    tya
    cmp #227
    bcs viewport_first_half
    ; NTSC has at least 35 full blank lines left. That allows 46,336
    ; active master clocks even with refresh, against 46,080 for the data.
    stx VMADD
    ldx #FRAME
    jsr copy_display_frame
    bra viewport_commit
viewport_first_half:
    stx VMADD
    ldx #FRAME
    jsr copy_half_frame
    inc frame_ready
    bra controller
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
    jsr copy_half_frame
viewport_commit:
    lda tile_base
    sta BG34NBA
    eor #SECOND_BASE
    sta tile_base
    stz frame_ready
    ; Reacquire row zero or recover it from the ring after controller I/O.
    jsr restart_capture
    inc viewport_recover
controller:
    jsr wait_pad_read
    bcc continue_poll
    jsr read_menu_pad
    lda credits_active
    bne credits_gamepad
    jsr forward_pads
    bra process_pending_commands
credits_gamepad:
    lda #$FF
    sta PAD1
process_pending_commands:
    lda sound_transfer_ready
    beq check_attribute_pending
    jsr upload_sound_transfer
check_attribute_pending:
    lda attribute_pending
    beq continue_poll
    stz attribute_pending
    jsr receive_attributes      ; Run long map updates after this frame's pad read.
continue_poll:
    lda viewport_recover
    beq viewport_poll_done
    stz viewport_recover
    ldx transfer_dest
    bne viewport_poll_done
    lda mask_mode
    ora editor_still
    bne viewport_poll_done
    jsr recover_viewport_rows
viewport_poll_done:
    jmp poll

; Watch the ICD write buffer. A change to the following row releases the
; previous row for reading. If polling fell behind, discard the partial
; image rather than reading a buffer that may already have been reused.
; The final LCD row can saturate at 17 during GB VBlank.
capture_row:
    lda LCD_ROW
    and #$FB
    cmp old_status
    bne row_changed
    rts
row_changed:
    sta new_status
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
    lda frame_ready
    beq check_row_successor
skip_row_capture:
    jmp row_advance
check_row_successor:
    lda next_row
    cmp #ROWS - 1
    beq row_capture
    lda new_status
    lsr a
    lsr a
    lsr a
    dec a
    cmp next_row
    bne row_advance
row_capture:
    ; Select the completed ring bank just before DMA. A status transition
    ; can occur between the first read and programming the DMA registers.
    rep #$20
.a16
    lda next_row
    and #$00FF
    asl a
    tax
    lda row_offsets,x
    clc
    ldy transfer_dest
    bne transfer_row_address
    adc #FRAME
    bra row_address_ready
transfer_row_address:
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
    lda next_row
    cmp #TRANSFER_ROWS - 1
    bne row_size_ready
    ldx #(TRANSFER_SIZE - (TRANSFER_ROWS - 1) * ROW_BYTES)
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
    bne row_advance
    lda old_status
    and #3
    sta ROW_SELECT
    lda #1
    sta MDMAEN
    inc next_row
    cpy #0
    bne transfer_row_done
    lda next_row
    cmp #ROWS
    bne row_advance
    inc frame_ready
    bra row_advance
transfer_row_done:
    lda next_row
    cmp #TRANSFER_ROWS
    bne row_advance
    jsr finish_screen_transfer
    bra restart_capture
row_advance:
    lda new_status
    sta old_status
    and #$F8
    bne row_return
    stz next_row
row_return:
    rts

; A VRAM upload can end before the ring has overwritten this frame's
; first row. Recover at most three consecutive rows from that same frame.
; A fourth row would already be writing over the first unread bank.
recover_viewport_rows:
    stz next_row
recover_viewport_next:
    lda LCD_ROW
    and #$FB
    sta new_status
    lsr a
    lsr a
    lsr a
    sec
    sbc next_row
    beq row_advance
    cmp #4
    bcs restart_capture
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
    bne recover_viewport_next
    jmp restart_capture

restart_capture:
    stz frame_ready
    lda #ROWS
    sta next_row
    lda #$FF
    sta old_status
    rts

copy_vram:
    lda #1                   ; Incrementing source, alternating $2118/$2119
    sta DMAP
    lda #<VMDATA
    sta BBAD
    lda #1
    sta MDMAEN
    rts

copy_half_frame:
    ldy #HALF_FRAME
    bra copy_display_chunk
copy_display_frame:
    ldy #FRAME_SIZE
copy_display_chunk:
    stx A1T
    lda #$7E
    sta A1B
    sty DAS
    jmp copy_vram

write_black_tile:
    ldx #8
    lda #$FF                  ; Plane 0 set, plane 1 clear, for every row
black_tile_line:
    sta VMDATA
    stz VMDATA+1
    dex
    bne black_tile_line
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
.include "palette_code.asm"
.include "paint.asm"
.include "user_border.asm"
.include "credits.asm"
.include "wram_commands.asm"
.include "cartridge_abi.asm"
.include "cartridge.asm"

.segment "RODATA"
palette:
    .word $7FFF, $56B5, $294A, $0842

row_offsets:
    .repeat ROWS, row
        .word row * ROW_BYTES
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

black_tilemap:
    .repeat 32, row
        .repeat 32, column
            .if (row >= 5) .and (row < 5 + ROWS) .and (column >= 6) .and (column < 6 + COLS)
                .word BLACK_TILE | (4 << 10)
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
