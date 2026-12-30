; SPDX-License-Identifier: GPL-3.0-or-later
; Original tile drawing surface on BG2. The cells and cursor have separate
; lifetimes so closing the editor keeps the drawing without baking in a cursor.
.segment "CODE"
VISIBLE_PAINT_TILES = 32 * 28
PAINT_SCAN_PER_FIELD = 16

reset_paint:
    stz paint_active
    stz paint_visible
    stz paint_palette_active
    stz paint_color
    stz paint_whole_screen
    stz paint_fine
    stz paint_detail
    stz paint_pixel
    stz paint_direction
    stz paint_repeat
    stz paint_erase_phase
    lda #32
    sta paint_x
    lda #24
    sta paint_y
    ldx #$FFFF
    stx paint_cursor_cell
    jsr queue_clear_paint
    stz paint_detail_saved
    stz paint_detail_saved+1
    stz paint_detail_saved+2
    stz paint_detail_saved+3
    .repeat PAINT_PIXEL_SLOTS / 8, group
        stz paint_pixel_saved + group
    .endrepeat
    ldx #FINE_PAINT_TILES
    stx VMADD
    ldx #fine_paint_tiles
    stx A1T
    lda #1
    sta A1B
    ldx #fine_paint_tiles_end - fine_paint_tiles
    stx DAS
    jmp copy_vram

open_paint:
    stz paint_direction
    stz paint_repeat
    lda #1
    sta paint_active
    sta paint_visible
    rts

open_pixel_paint:
    lda #1
    sta paint_pixel
    jsr clear_paint_mouse_motion
    bra open_paint

close_paint:
    jsr cancel_paint_erase
    stz paint_undo_stroke
    stz paint_active
    stz menu_open
    rts

.segment "PAINT_CODE"
read_paint:
    lda menu_pad_edges+1
    bpl paint_stay_open
    jmp close_paint
paint_stay_open:
    lda paint_undo_pending
    bne paint_edit_busy
    lda paint_erase_mode
    cmp #2
    bcc paint_erase_action
paint_edit_busy:
    rts                        ; Finish the bounded map update before editing again.
paint_erase_action:
    lda menu_pad_edges
    and #$20
    beq paint_check_area
    lda paint_erase_mode
    beq begin_paint_erase
    jmp cancel_paint_erase
begin_paint_erase:
    stz paint_undo_stroke
    stz paint_detail
    stz paint_pixel
    jsr align_paint_cursor
    jsr clear_paint_mouse_motion
    inc paint_erase_mode
    rts
paint_check_area:
    lda menu_pad_edges+1
    bit #$10
    beq paint_check_clear
    lda paint_whole_screen
    eor #1
    sta paint_whole_screen
paint_check_clear:
    lda menu_pad_edges+1
    and #$20
    beq paint_check_undo
    lda paint_erase_mode
    beq paint_clear_all
    lda #3
    jmp finish_paint_erase
paint_clear_all:
    jmp save_and_clear_paint
paint_check_undo:
    lda menu_pad_edges
    and #$40
    beq paint_check_color
    lda paint_erase_mode
    bne paint_cancel_preview
    lda menu_pad_edges
    bit #$10
    bne paint_toggle_pixel
    bra paint_undo_draw
paint_cancel_preview:
    jmp cancel_paint_erase
paint_toggle_pixel:
    lda paint_pixel
    eor #1
    sta paint_pixel
    bne reset_paint_mouse_fraction
    bra align_paint_brush
paint_undo_draw:
    lda paint_cleared
    beq check_stroke_undo
    stz paint_restore_scan
    stz paint_restore_scan+1
    bra schedule_paint_undo
check_stroke_undo:
    ldx paint_undo_first
    bmi paint_edit_busy
schedule_paint_undo:
    inc paint_undo_pending
    stz paint_undo_stroke
    rts
paint_check_color:
    lda menu_pad_edges
    bit #$10
    beq paint_check_quadrant_brush
    lda paint_erase_mode
    bne paint_check_quadrant_brush
    lda menu_pad_edges+1
    bit #$40
    beq paint_check_quadrant_brush
    stz paint_pixel
    lda paint_detail
    eor #1
    sta paint_detail
    bne reset_paint_mouse_fraction
    bra align_paint_brush
paint_check_quadrant_brush:
    lda menu_pad_edges
    bit #$10
    beq paint_check_next_color
    lda paint_fine
    eor #1
    sta paint_fine
    stz paint_detail
    stz paint_pixel
align_paint_brush:
    jsr align_paint_cursor
reset_paint_mouse_fraction:
    jsr clear_paint_mouse_motion
    bra paint_check_move
paint_check_next_color:
    lda menu_pad_edges+1
    and #$40
    beq paint_check_move
    inc paint_color
    lda paint_color
    cmp #12
    bcc paint_check_move
    stz paint_color
paint_check_move:
    ; A directional press moves the cursor once. Holding A repeats the
    ; movement to join successive cells into a stroke.
    ldx #0
    lda menu_open
    cmp #MENU_MOUSE
    beq paint_pad_ready
    cmp #MENU_PORT2
    beq paint_secondary_pad
    ldx menu_last_pad
    bra paint_pad_ready
paint_secondary_pad:
    ldx menu_last_secondary
paint_pad_ready:
    stx paint_pad_buttons
    lda mouse_buttons
    and #$C0
    bne paint_check_pad_held
    lda paint_pad_buttons
    bmi paint_held_direction
    stz paint_undo_stroke
    bra paint_single_direction
paint_check_pad_held:
    lda paint_pad_buttons
    bmi paint_held_direction
paint_single_direction:
    stz paint_direction
    stz paint_repeat
    lda menu_pad_edges+1
    and #$0F
    bra paint_merge_directions
paint_held_direction:
    lda paint_pad_buttons+1
    and #$0F
    beq paint_new_direction
    cmp paint_direction
    bne paint_new_direction
    dec paint_repeat
    bne paint_repeat_wait
paint_new_direction:
    sta paint_direction
    pha
    lda #4
    sta paint_repeat
    pla
    bra paint_merge_directions
paint_repeat_wait:
    lda #0
paint_merge_directions:
    sta paint_motion
    lda paint_mouse_steps
    ora paint_mouse_steps+1
    beq paint_pad_step
    jmp paint_mouse_stroke
paint_pad_step:
    jsr paint_move_cursor
    jmp paint_apply_input

.segment "CODE"
paint_move_cursor:
    jsr paint_brush_step
    sta paint_render_mask
    lda paint_motion
    bit #1
    beq paint_check_left
    lda paint_x
    clc
    adc paint_render_mask
    sta paint_x
paint_check_left:
    lda paint_motion
    bit #2
    beq paint_check_down
    lda paint_x
    sec
    sbc paint_render_mask
    sta paint_x
paint_check_down:
    lda paint_motion
    bit #4
    beq paint_check_up
    lda paint_y
    clc
    adc paint_render_mask
    cmp #224
    bcc :+
    sbc #224
:
    sta paint_y
paint_check_up:
    lda paint_motion
    bit #8
    beq paint_finish_move
    lda paint_y
    sec
    sbc paint_render_mask
    bcs paint_store_row
    clc
    adc #224
paint_store_row:
    sta paint_y
paint_finish_move:
    rts

paint_apply_input:
    lda mouse_edges
    bmi erase_paint_cell
    lda menu_pad_edges
    and #$80
    bne paint_with_color
    lda paint_motion
    beq paint_input_done
    lda mouse_buttons
    bmi erase_paint_cell
    asl a                      ; Left mouse button shares the draw action.
    ora paint_pad_buttons
    bmi paint_with_color
paint_input_done:
    rts

erase_paint_cell:
    lda #0
    bra store_paint_color
paint_with_color:
    lda paint_color
    inc a
store_paint_color:
    sta paint_target_color
    lda paint_whole_screen
    bne paint_target_ready
    lda paint_x
    cmp #48
    bcc paint_target_ready
    cmp #208
    bcs paint_target_ready
    lda paint_y
    cmp #40
    bcc paint_target_ready
    cmp #184
    bcs paint_target_ready
    rts
paint_target_ready:
    jsr calculate_paint_position
    jsr read_paint_cell
    lda paint_erase_mode
    beq paint_apply_to_canvas
    jmp mark_paint_erase
paint_apply_to_canvas:
    lda paint_pixel
    beq :+
    jmp edit_paint_pixel
:
    lda paint_cell_pixels+1
    cmp #>PAINT_PIXEL_MARKER
    bne :+
    jmp edit_pixel_cell_with_larger_brush
:
    lda paint_detail
    beq paint_apply_larger_brush
    jmp edit_paint_detail_pixel
paint_apply_larger_brush:
    lda paint_fine
    beq paint_apply_coarse_brush
    jsr is_paint_detail_cell
    bcc paint_apply_coarse_brush
    jsr calculate_paint_quadrant
    lda paint_erase_masks,y
    jmp edit_paint_detail_quadrants
paint_apply_coarse_brush:
    lda paint_target_color
    jsr repeat_paint_color
    ldy #15
    lda paint_fine
    beq paint_set_quadrants
    jsr calculate_paint_quadrant
    lda paint_erase_masks,y
    jsr paint_nibble_index
paint_set_quadrants:
    jsr paint_select_quadrants
record_paint_change:
    rep #$20
    .a16
    lda paint_cell_value
    cmp paint_cell_pixels
    beq paint_change_done
    sep #$20
    .a8
    jsr remember_paint_cell
    jsr release_paint_detail_cell
    jsr write_paint_cell
    jmp mark_detail_edit_dirty
paint_change_done:
    sep #$20
    .a8
    rts

read_paint_cell:
    rep #$20
    .a16
    phx
    txa
    asl a
    tax
    lda f:PAINT_CELLS,x
    sta paint_cell_pixels
    plx
    sep #$20
    .a8
    rts

write_paint_cell:
    rep #$20
    .a16
    phx
    txa
    asl a
    tax
    lda paint_cell_value
    sta f:PAINT_CELLS,x
    plx
    sep #$20
    .a8
    rts

; Fill each nibble with A's color before selecting the edited quadrants.
repeat_paint_color:
    sta paint_render_color
    .repeat 4
        asl a
    .endrepeat
    ora paint_render_color
    sta paint_cell_value
    sta paint_cell_value+1
    rts

; Y is a mask of the four quadrants, with one bit per edited quadrant.
paint_select_quadrants:
    rep #$20
    .a16
    tya
    asl a
    tay
    lda paint_change_masks,y
    and paint_cell_value
    sta paint_cell_value
    lda paint_change_masks,y
    eor #$FFFF
    and paint_cell_pixels
    ora paint_cell_value
    sta paint_cell_value
    sep #$20
    .a8
    rts

paint_nibble_index:
    rep #$20
    .a16
    and #$000F
    tay
    sep #$20
    .a8
    rts

clear_paint_undo:
    ldx paint_undo_first
    bmi paint_change_done
    lda #0
clear_paint_undo_byte:
    sta f:PAINT_UNDO_BITS,x
    inx
    cpx paint_undo_last
    bcc clear_paint_undo_byte
    beq clear_paint_undo_byte
    ldx #$FFFF
    stx paint_undo_first
    rts

remember_paint_cell:
    phx
    lda paint_undo_stroke
    bne find_paint_undo_bit
    stz paint_cleared
    jsr clear_paint_undo
    jsr save_paint_detail_undo
    inc paint_undo_stroke
find_paint_undo_bit:
    plx
    phx
    jsr paint_bitmap_position
    lda f:PAINT_UNDO_BITS,x
    and paint_dirty_masks,y
    bne paint_cell_remembered
    lda f:PAINT_UNDO_BITS,x
    ora paint_dirty_masks,y
    sta f:PAINT_UNDO_BITS,x
    ldy paint_undo_first
    bmi first_paint_undo_bit
    cpx paint_undo_first
    bcs check_paint_undo_end
    stx paint_undo_first
check_paint_undo_end:
    cpx paint_undo_last
    bcc save_paint_undo_value
    bra set_paint_undo_last
first_paint_undo_bit:
    stx paint_undo_first
set_paint_undo_last:
    stx paint_undo_last
save_paint_undo_value:
    plx
    rep #$20
    .a16
    phx
    txa
    asl a
    tax
    lda paint_cell_pixels
    sta f:PAINT_UNDO,x
    plx
    sep #$20
    .a8
    rts
paint_cell_remembered:
    plx
    rts

paint_mouse_stroke:
    ; Use the existing button-edge action at the origin and use held
    ; buttons on each traversed cell. Controller edges still act once.
    jsr paint_move_cursor
    jsr paint_apply_input
    ldx #1
paint_stroke_axis:
    lda paint_mouse_steps,x
    bpl paint_stroke_positive
    eor #$FF
    inc a
    sta paint_mouse_magnitude,x
    lda mouse_negative_bits,x
    bra paint_stroke_axis_ready
paint_stroke_positive:
    sta paint_mouse_magnitude,x
    lda mouse_positive_bits,x
paint_stroke_axis_ready:
    sta paint_mouse_direction,x
    dex
    bpl paint_stroke_axis
    ldx #0
    ldy #1
    lda paint_mouse_magnitude
    cmp paint_mouse_magnitude+1
    bcs paint_stroke_y_major
    inx
    dey
paint_stroke_y_major:
    lda paint_mouse_magnitude,y
    sta paint_stroke_minor
    lda paint_mouse_direction,y
    sta paint_stroke_secondary
    lda paint_mouse_magnitude,x
    sta paint_stroke_major
    sta paint_stroke_steps
    stz paint_stroke_error
    lda paint_mouse_direction,x
    sta paint_stroke_primary
    and #$0A
    beq paint_stroke_next
    lda paint_stroke_major
    dec a
    sta paint_stroke_error
paint_stroke_next:
    lda paint_stroke_primary
    sta paint_motion
    lda paint_stroke_error
    clc
    adc paint_stroke_minor
    cmp paint_stroke_major
    bcc paint_stroke_save_error
    sbc paint_stroke_major
    pha
    lda paint_motion
    ora paint_stroke_secondary
    sta paint_motion
    pla
paint_stroke_save_error:
    sta paint_stroke_error
    jsr paint_move_cursor
    lda mouse_buttons
    bmi paint_stroke_erase
    asl a
    ora paint_pad_buttons
    bpl paint_stroke_continue
    jsr paint_with_color
    bra paint_stroke_continue
paint_stroke_erase:
    jsr erase_paint_cell
paint_stroke_continue:
    dec paint_stroke_steps
    bne paint_stroke_next
    rts

queue_clear_paint:
    stz paint_cleared
    jsr prepare_clear_paint
    jmp clear_paint_cells

prepare_clear_paint:
    stz paint_erase_mode
    ldx #0
    stx paint_erase_last
    lda #1
    sta paint_clear_pending
    stz paint_undo_pending
    stz paint_undo_stroke
    ldx #$FFFF
    stx paint_undo_first
    stx paint_dirty_cell
    stx paint_erase_first
    ldx #MAP_SIZE / 16 - 1
clear_paint_dirty_bits:
    stz paint_dirty_bits,x
    dex
    bpl clear_paint_dirty_bits
    stx paint_dirty_last
    rts

save_and_clear_paint:
    ; Repeated clears keep the original drawing until another edit occurs.
    lda paint_cleared
    beq save_before_clear
    rts
save_before_clear:
    jsr clear_paint_undo
    jsr save_paint_detail_undo
    ldx #(VISIBLE_PAINT_TILES - 1) * 2
    ldy #0
    rep #$20
    .a16
save_clear_row:
    lda f:PAINT_CELLS,x
    beq save_clear_next
    ldy #1
save_clear_next:
    sta f:PAINT_UNDO,x
    dex
    dex
    bpl save_clear_row
    sep #$20
    .a8
    tya
    beq clear_empty_paint
    sta paint_cleared
    jsr prepare_clear_paint
    jmp clear_paint_cells
clear_empty_paint:
    jmp queue_clear_paint

clear_paint_cells:
    jsr clear_paint_detail_slots
    rep #$20
    .a16
    ldx #(VISIBLE_PAINT_TILES - 1) * 2
    lda #0
clear_paint_cell:
    sta f:PAINT_CELLS,x
    dex
    dex
    bpl clear_paint_cell
    ldx #VISIBLE_PAINT_TILES / 2 - 2
clear_paint_marks:
    sta f:PAINT_ERASE,x
    dex
    dex
    bpl clear_paint_marks
    lda #$FFFF
    ldx #VISIBLE_PAINT_TILES - 2
clear_mixed_slots:
    sta f:PAINT_MIXED_TILES,x
    dex
    dex
    bpl clear_mixed_slots
    ldx #PAINT_CACHE_COUNT - 2
clear_mixed_cache:
    sta f:PAINT_MIXED_CACHE,x
    dex
    dex
    bpl clear_mixed_cache
    lda #0
    ldx #2 * PAINT_MIXED_COUNT - 2
clear_mixed_refs:
    sta f:PAINT_MIXED_REFS,x
    dex
    dex
    bpl clear_mixed_refs
    sep #$20
    .a8
    stz paint_mixed_free
    ldx #PAINT_MIXED_COUNT - 1
    lda #$FF
init_mixed_slots:
    sta f:PAINT_MIXED_NEXT,x
    txa
    dex
    bpl init_mixed_slots
    stz paint_mixed_waiting
    stz paint_mixed_scan
    stz paint_mixed_scan+1
    lda #0
    ldx #MAP_SIZE / 16 - 1
clear_paint_journal:
    sta f:PAINT_UNDO_BITS,x
    dex
    bpl clear_paint_journal
    rts

clear_paint_detail_slots:
    stz paint_detail_used
    stz paint_detail_used+1
    stz paint_detail_used+2
    stz paint_detail_used+3
    .repeat PAINT_PIXEL_SLOTS / 8, group
        stz paint_pixel_used + group
    .endrepeat
    rts

calculate_paint_position:
    rep #$20
    .a16
    lda paint_y
    and #$00FF
    lsr a
    lsr a
    lsr a
    .repeat 5
        asl a
    .endrepeat
    sta paint_position
    lda paint_x
    and #$00FF
    lsr a
    lsr a
    lsr a
    ora paint_position
    tax
    sep #$20
    .a8
    rts

calculate_paint_quadrant:
    lda paint_y
    and #4
    lsr a
    sta paint_quadrant
    lda paint_x
    lsr a
    lsr a
    and #1
    ora paint_quadrant
    ; Eight-bit transfers into a wide index can carry the hidden B byte.
    ; Keep the full index in 0..3 after word-sized cell and journal writes.
    rep #$20
    .a16
    and #$0003
    tay
    sep #$20
    .a8
    rts

publish_paint:
    stz paint_full_upload
    lda paint_active
    bne show_paint_map
    lda menu_open
    bne restore_standard_map
    lda paint_visible
    bne show_paint_map
restore_standard_map:
    jmp show_standard_menu_map
show_paint_map:
    lda #>PAINT_MAP
    sta BG2SC
    lda paint_palette_active
    bne check_clear_paint
    inc paint_palette_active
    lda #112
    sta CGADD
    ldx #0
write_paint_palette:
    lda paint_palette,x
    sta CGDATA
    inx
    cpx #32
    bne write_paint_palette
check_clear_paint:
    lda paint_clear_pending
    beq update_paint_tiles
    stz paint_clear_pending
    ldx #PAINT_MAP
    stx VMADD
    ldx #transparent_paint_word
    stx A1T
    stz A1B
    ldx #MAP_SIZE
    stx DAS
    lda #9
    sta DMAP
    lda #<VMDATA
    sta BBAD
    lda #1
    sta MDMAEN
    sta paint_full_upload
update_paint_tiles:
    ldx paint_cursor_cell
    bmi publish_dirty_paint_tile
    jsr paint_blank_available
    bcc paint_published
    jsr publish_paint_tile
    ldx #$FFFF
    stx paint_cursor_cell
publish_dirty_paint_tile:
    lda paint_undo_pending
    beq publish_dirty_paint_layer
    jsr publish_paint_undo
    bra draw_paint_cursor
publish_dirty_paint_layer:
    jsr publish_dirty_paint
    jsr publish_waiting_paint
draw_paint_cursor:
    jsr publish_paint_erase
    lda paint_active
    beq paint_published
    jsr paint_blank_available
    bcc paint_published
    jsr calculate_paint_position
    stx paint_cursor_cell
    jsr address_paint_cell
    lda paint_pixel
    beq :+
    jmp draw_pixel_cell_cursor
:
    lda paint_detail
    beq draw_larger_paint_cursor
    jmp draw_paint_detail_cursor
draw_larger_paint_cursor:
    lda paint_fine
    beq draw_full_paint_cursor
    jsr calculate_paint_quadrant
    clc
    adc #<((fine_paint_cursor - fine_paint_tiles) / 32 + (FINE_PAINT_TILES - MENU_TILES) / 16)
    jsr write_fine_paint_tile
    bra paint_published
draw_full_paint_cursor:
    lda paint_erase_mode
    cmp #1
    beq draw_erase_paint_cursor
    lda #(paint_tiles - menu_tiles) / 32 + 12
    sta VMDATA
    lda #$3C
    sta VMDATA+1
    bra paint_published
draw_erase_paint_cursor:
    lda #<((fine_paint_erase - fine_paint_tiles) / 32 + (FINE_PAINT_TILES - MENU_TILES) / 16 + 15)
    jsr write_fine_paint_tile
paint_published:
    lda paint_full_upload
    lsr a
    rts

; A character and its map entry must be written before active scanout.
; Reserve the last four NTSC VBlank lines for a single drawing tile.
; The 262-line limit is used conservatively on PAL as well.
paint_blank_available:
    lda HVBJOY
    bpl paint_blank_closed
    jsr latch_scanline
    bcc paint_blank_open
    cmp #2                    ; Line 256 or 257 still leaves four blank lines.
    bcs paint_blank_closed
paint_blank_open:
    sec
    rts
paint_blank_closed:
    clc
    rts

show_standard_menu_map:
    lda #>MENU_MAP
    sta BG2SC
    lda paint_palette_active
    beq paint_published
    stz paint_palette_active
    jsr restore_menu_colors
    lda menu_palette
    cmp #CUSTOM_PALETTE_ID
    bne paint_published
    jsr mark_palette_dirty
    bra paint_published

mark_dirty_paint_tile:
    ; Mark a tile once even when several stroke points share its quadrants.
    jsr paint_bitmap_position
    lda paint_dirty_masks,y
    ora paint_dirty_bits,x
    sta paint_dirty_bits,x
    cpx paint_dirty_cell
    bcs mark_dirty_end
    stx paint_dirty_cell
mark_dirty_end:
    ldy paint_dirty_last
    bmi mark_dirty_last
    cpx paint_dirty_last
    bcc paint_dirty_done
mark_dirty_last:
    stx paint_dirty_last
paint_dirty_done:
    rts

paint_bitmap_position:
    rep #$20
    .a16
    txa
    and #7
    tay
    txa
    lsr a
    lsr a
    lsr a
    tax
    sep #$20
    .a8
    rts

publish_paint_undo:
    lda paint_cleared
    bne publish_clear_undo
    ldx paint_undo_first
    lda #8
    sta paint_undo_budget
    lda #1
    sta paint_full_upload
publish_undo_byte:
    lda f:PAINT_UNDO_BITS,x
    beq publish_undo_advance
    stx paint_undo_first
    ldy #0
publish_undo_find_bit:
    lsr a
    bcs publish_undo_found
    iny
    bra publish_undo_find_bit
publish_undo_found:
    jsr paint_blank_available
    bcc save_undo_progress
    lda paint_undo_budget
    cmp #4
    bcc save_undo_progress
    lda paint_dirty_masks,y
    eor #$FF
    and f:PAINT_UNDO_BITS,x
    sta f:PAINT_UNDO_BITS,x
    jsr paint_bitmap_tile
    jsr load_paint_undo_value
    jsr restore_paint_detail_tile
    jsr write_paint_cell
    jsr publish_paint_tile
    ldx paint_undo_first
    jsr is_paint_detail_cell
    bcs save_undo_progress
    lda paint_cell_uniform
    beq charge_undo_tile
    dec paint_undo_budget
    dec paint_undo_budget
    dec paint_undo_budget
charge_undo_tile:
    dec paint_undo_budget
    bne publish_undo_byte
save_undo_progress:
    rts
publish_undo_advance:
    cpx paint_undo_last
    bcs publish_undo_finished
    inx
    bra publish_undo_byte
publish_undo_finished:
    jsr restore_paint_detail_bitmap
    stz paint_undo_pending
    ldx #$FFFF
    stx paint_undo_first
    rts

publish_clear_undo:
    ; A dense canvas restores in several VBlanks. Each slice scans at
    ; most one tile row and writes no more than eight visible tiles.
    ldx paint_restore_scan
    ldy #32
    lda #8
    sta paint_undo_budget
    lda #1
    sta paint_full_upload
publish_clear_cell:
    jsr load_paint_undo_value
    lda paint_cell_value
    ora paint_cell_value+1
    beq publish_clear_advance
    jsr paint_blank_available
    bcc save_clear_progress
    lda paint_undo_budget
    cmp #4
    bcc save_clear_progress
    jsr restore_paint_detail_tile
    jsr write_paint_cell
    phy
    jsr publish_paint_tile
    ply
    jsr is_paint_detail_cell
    bcs pause_clear_undo
    lda paint_cell_uniform
    beq charge_clear_tile
    dec paint_undo_budget
    dec paint_undo_budget
    dec paint_undo_budget
charge_clear_tile:
    dec paint_undo_budget
    beq pause_clear_undo
publish_clear_advance:
    inx
    cpx #VISIBLE_PAINT_TILES
    bcs finish_clear_undo
    dey
    bne publish_clear_cell
save_clear_progress:
    stx paint_restore_scan
    rts
pause_clear_undo:
    inx
    stx paint_restore_scan
    cpx #VISIBLE_PAINT_TILES
    bcc pending_clear_undo
finish_clear_undo:
    jsr restore_paint_detail_bitmap
    stz paint_cleared
    stz paint_undo_pending
pending_clear_undo:
    rts

load_paint_undo_value:
    rep #$20
    .a16
    phx
    txa
    asl a
    tax
    lda f:PAINT_UNDO,x
    sta paint_cell_value
    plx
    sep #$20
    .a8
    rts

publish_dirty_paint:
    ldx paint_dirty_cell
    bmi publish_no_dirty_paint
    lda #8
    sta paint_dirty_budget
publish_dirty_next_byte:
    lda paint_dirty_bits,x
    beq publish_dirty_advance
    stx paint_dirty_cell
    ldy #0
publish_dirty_find_bit:
    lsr a
    bcs publish_dirty_found
    iny
    bra publish_dirty_find_bit
publish_dirty_found:
    jsr paint_blank_available
    bcc pause_dirty_paint
    lda paint_dirty_budget
    cmp #4
    bcc pause_dirty_paint
    lda paint_dirty_masks,y
    eor #$FF
    and paint_dirty_bits,x
    sta paint_dirty_bits,x
    jsr paint_bitmap_tile
    jsr publish_paint_tile
    ldx paint_dirty_cell
    jsr is_paint_detail_cell
    bcs pause_dirty_paint
    dec paint_dirty_budget
    lda paint_cell_uniform
    beq continue_dirty_paint
    ; A mixed cell writes 32 character bytes as well as a map entry.
    ; Two such publications leave time for cursor and controller work.
    lda paint_dirty_budget
    sec
    sbc #3
    sta paint_dirty_budget
continue_dirty_paint:
    lda paint_dirty_budget
    bne publish_dirty_next_byte
pause_dirty_paint:
    lda #1
    sta paint_full_upload
    rts
publish_dirty_advance:
    cpx paint_dirty_last
    bcs publish_dirty_finished
    inx
    bra publish_dirty_next_byte
publish_dirty_finished:
    ldx #$FFFF
    stx paint_dirty_cell
    stx paint_dirty_last
publish_no_dirty_paint:
    rts

publish_waiting_paint:
    lda paint_mixed_waiting
    beq wait_paint_done
    lda paint_mixed_free
    cmp #$FF
    beq wait_paint_done
    jsr paint_blank_available
    bcc wait_paint_done
    ; Revisit a small span per VBlank after an erase releases a slot.
    ; Clear/recover and ordinary changes keep their existing priority.
    lda #PAINT_SCAN_PER_FIELD
    sta paint_scan_budget
    ldx paint_mixed_scan
check_wait_paint_tile:
    lda f:PAINT_MIXED_TILES,x
    cmp #$FF
    bne advance_wait_paint_tile
    jsr read_paint_cell
    jsr is_paint_detail_cell
    bcs advance_wait_paint_tile
    lda paint_cell_pixels
    ora paint_cell_pixels+1
    bne retry_wait_paint_tile
advance_wait_paint_tile:
    inx
    cpx #VISIBLE_PAINT_TILES
    bcs finish_wait_paint_scan
    dec paint_scan_budget
    bne check_wait_paint_tile
    stx paint_mixed_scan
wait_paint_done:
    rts
retry_wait_paint_tile:
    ; A marked portion may be the only second color in a tile.
    jsr compose_paint_marks
    ; Only mixed cells need a private character. A uniform tile must
    ; leave the free slot and this frame's update time for other work.
    jsr paint_canvas_mask
    lda paint_cell_uniform
    beq advance_wait_paint_tile
    stx paint_mixed_scan
    jsr paint_blank_available
    bcc wait_paint_done
    ; Publishing uses Y internally. A single reconstructed tile is enough
    ; for this visit, so there is no need to retain the scan budget.
    phx
    jsr publish_paint_tile
    plx
    inx
    stx paint_mixed_scan
    cpx #VISIBLE_PAINT_TILES
    bcc wait_paint_done
finish_wait_paint_scan:
    stz paint_mixed_waiting
    stz paint_mixed_scan
    stz paint_mixed_scan+1
    rts

paint_bitmap_tile:
    rep #$20
    .a16
    txa
    asl a
    asl a
    asl a
    sty paint_position
    ora paint_position
    tax
    sep #$20
    .a8
    rts

publish_paint_tile:
    jsr read_paint_cell
    jsr is_paint_detail_cell
    bcc publish_larger_paint_tile
    jmp publish_paint_detail_tile
publish_larger_paint_tile:
    jsr compose_paint_marks
    jsr paint_canvas_mask
    jsr address_paint_cell
    lda paint_cell_uniform
    beq publish_uniform_tile
    jmp publish_mixed_tile
compose_paint_marks:
    jsr read_paint_marks
    beq paint_colors_ready
    jsr paint_nibble_index
    lda #13
    jsr repeat_paint_color
    jsr paint_select_quadrants
    ldy paint_cell_value
    sty paint_cell_pixels
paint_colors_ready:
    rts
publish_uniform_tile:
    jsr release_mixed_tile
    lda paint_cell_first_color
    beq write_paint_tile
    cmp #13
    beq publish_uniform_marks
    lda paint_cell_occupied
    cmp #15
    bne publish_fine_paint_tile
publish_full_paint_tile:
    lda paint_cell_first_color
    clc
    adc #(paint_tiles - menu_tiles) / 32 - 1
write_paint_tile:
    sta VMDATA
    lda #$3C
    sta VMDATA+1
    rts

publish_fine_paint_tile:
    lda paint_cell_occupied
    cmp #15
    beq publish_full_paint_tile
    phx
    lda paint_cell_first_color
    rep #$20
    .a16
    and #$00FF
    tax
    lda fine_paint_starts-1,x
    ; Color indexes are bytes, so read the low byte of one start offset.
    and #$00FF
    pha
    lda paint_cell_occupied
    and #$000F
    asl a
    tax
    pla
    clc
    adc fine_paint_entries,x
    sta VMDATA
    plx
    sep #$20
    .a8
    rts
write_fine_paint_tile:
    sta VMDATA
    lda #$3C | >((FINE_PAINT_TILES - MENU_TILES) / 16)
    sta VMDATA+1
    rts

publish_uniform_marks:
    lda paint_cell_occupied
    clc
    adc #<((fine_paint_erase - fine_paint_tiles) / 32 + (FINE_PAINT_TILES - MENU_TILES) / 16)
    bra write_fine_paint_tile

; Extract the occupied quadrants and the first nonzero color.
paint_canvas_mask:
    stz paint_cell_occupied
    stz paint_cell_uniform
    stz paint_cell_first_color
    ldy #0
    lda paint_cell_pixels
    and #15
    jsr note_paint_color
    iny
    lda paint_cell_pixels
    .repeat 4
        lsr a
    .endrepeat
    jsr note_paint_color
    iny
    lda paint_cell_pixels+1
    and #15
    jsr note_paint_color
    iny
    lda paint_cell_pixels+1
    .repeat 4
        lsr a
    .endrepeat
    jmp note_paint_color
note_paint_color:
    cmp #0
    beq paint_color_noted
    pha
    lda paint_erase_masks,y
    ora paint_cell_occupied
    sta paint_cell_occupied
    pla
    cmp paint_cell_first_color
    beq paint_color_noted
    pha
    lda paint_cell_first_color
    bne paint_color_varies
    pla
    sta paint_cell_first_color
    rts
paint_color_varies:
    pla
    inc paint_cell_uniform
paint_color_noted:
    rts

; Uniform-color shapes use fixed characters. Mixed cells can share a
; character while their packed quadrant colors match.
.pushseg
.segment "LATE_CODE"
release_mixed_tile:
    lda f:PAINT_MIXED_TILES,x
    cmp #$FF
    beq mixed_tile_released
    phx
    rep #$20
    .a16
    and #$00FF
    pha
    asl a
    tax
    lda f:PAINT_MIXED_REFS,x
    dec a
    sta f:PAINT_MIXED_REFS,x
    bne mixed_slot_still_referenced
    pla
    tax
    sep #$20
    .a8
    lda paint_mixed_free
    sta f:PAINT_MIXED_NEXT,x
    txa
    sta paint_mixed_free
    bra forget_mixed_slot
mixed_slot_still_referenced:
    pla
    sep #$20
    .a8
forget_mixed_slot:
    plx
    lda #$FF
    sta f:PAINT_MIXED_TILES,x
mixed_tile_released:
    rts
.popseg

publish_mixed_tile:
    ; Check two candidates so alternating patterns can share slots even
    ; when their hashes match. Neither lookup scans the character pool.
    phx
    lda paint_cell_pixels
    eor paint_cell_pixels+1
    and #PAINT_CACHE_COUNT - 1
    rep #$20
    .a16
    and #$00FF
    tay
    sep #$20
    .a8
    tyx
    lda f:PAINT_MIXED_CACHE,x
    jsr check_cached_mixed_slot
    bcs mixed_cache_hit
    tyx
    lda f:PAINT_MIXED_PREVIOUS,x
    jsr check_cached_mixed_slot
    bcc mixed_cache_miss
mixed_cache_hit:
    plx
    cmp f:PAINT_MIXED_TILES,x
    beq write_mixed_tile_map
    pha
    jsr release_mixed_tile
    pla
    jsr retain_mixed_tile
    bra write_mixed_tile_map
mixed_cache_miss:
    plx
    lda f:PAINT_MIXED_TILES,x
    cmp #$FF
    beq allocate_new_mixed_tile
    ; An exclusive character is safe to update in place. Shared ones
    ; retain their pixel data until the last cell stops using them.
    phx
    rep #$20
    .a16
    and #$00FF
    asl a
    tax
    lda f:PAINT_MIXED_REFS,x
    cmp #1
    sep #$20
    .a8
    plx
    beq reuse_mixed_slot
    jsr release_mixed_tile
allocate_new_mixed_tile:
    jsr allocate_mixed_tile
    bcc mixed_tile_full
    jsr retain_mixed_tile
    bra cache_mixed_slot
reuse_mixed_slot:
    lda f:PAINT_MIXED_TILES,x
cache_mixed_slot:
    phx
    tyx
    sta paint_tile_entry
    lda f:PAINT_MIXED_CACHE,x
    cmp paint_tile_entry
    beq publish_cached_mixed_slot
    sta f:PAINT_MIXED_PREVIOUS,x
    lda paint_tile_entry
    sta f:PAINT_MIXED_CACHE,x
publish_cached_mixed_slot:
    lda paint_tile_entry
    plx
    pha
    phx
    rep #$20
    .a16
    and #$00FF
    asl a
    tax
    lda paint_cell_pixels
    sta f:PAINT_MIXED_KEYS,x
    sep #$20
    .a8
    plx
    pla
    phx
    jsr make_mixed_tile
    plx
    lda f:PAINT_MIXED_TILES,x
write_mixed_tile_map:
    phx
    jsr prepare_mixed_tile_entry
    ldx paint_cell_address
    stx VMADD
    ldx paint_tile_entry
    stx VMDATA
    plx
    rts
.pushseg
.segment "LATE_CODE"
check_cached_mixed_slot:
    ; The second table is only a hint. Reset already clears every
    ; reference count, so even untouched bytes cannot select stale pixels.
    cmp #PAINT_MIXED_COUNT
    bcs reject_cached_slot
    rep #$20
    .a16
    and #$00FF
    asl a
    tax
    lda f:PAINT_MIXED_REFS,x
    beq reject_cached_word
    lda f:PAINT_MIXED_KEYS,x
    cmp paint_cell_pixels
    bne reject_cached_word
    txa
    lsr a
    sep #$20
    .a8
    sec
    rts
reject_cached_word:
    sep #$20
    .a8
reject_cached_slot:
    clc
    rts
.popseg
retain_mixed_tile:
    sta f:PAINT_MIXED_TILES,x
    phx
    rep #$20
    .a16
    and #$00FF
    pha
    asl a
    tax
    lda f:PAINT_MIXED_REFS,x
    inc a
    sta f:PAINT_MIXED_REFS,x
    pla
    sep #$20
    .a8
    plx
    rts
mixed_tile_full:
    ; Retain canvas data at capacity. The shared tile still displays the
    ; occupied footprint until a slot is made available.
    lda #1
    sta paint_mixed_waiting
    stz paint_mixed_scan
    stz paint_mixed_scan+1
    lda paint_cell_first_color
    cmp #13
    bne mixed_tile_shared_color
    jmp publish_uniform_marks
mixed_tile_shared_color:
    jmp publish_fine_paint_tile

allocate_mixed_tile:
    lda paint_mixed_free
    cmp #$FF
    bne find_free_mixed_tile
    clc
    rts
find_free_mixed_tile:
    phx
    rep #$20
    .a16
    and #$00FF
    tax
    sep #$20
    .a8
    lda f:PAINT_MIXED_NEXT,x
    sta paint_mixed_free
    txa
    plx
    sec
    rts

prepare_mixed_tile_entry:
    rep #$20
    .a16
    and #$00FF
    clc
    adc #$3C00 + (PAINT_MIXED_VRAM - MENU_TILES) / 16
    sta paint_tile_entry
    sep #$20
    .a8
    rts

make_mixed_tile:
    rep #$20
    .a16
    and #$00FF
    .repeat 4
        asl a
    .endrepeat
    clc
    adc #PAINT_MIXED_VRAM
    sta VMADD
    ldx #6
clear_mixed_planes:
    stz paint_render_planes,x
    dex
    dex
    bpl clear_mixed_planes
    sep #$20
    .a8
    ldx #0
    ldy #0
mixed_half_row:
    lda #$F0
    sta paint_render_mask
    lda paint_cell_pixels,y
    and #15
    jsr add_mixed_color
    lda #$0F
    sta paint_render_mask
    lda paint_cell_pixels,y
    .repeat 4
        lsr a
    .endrepeat
    jsr add_mixed_color
    iny
    cpy #2
    bcc mixed_half_row
    ldx #0
write_mixed_planes:
    lda paint_render_planes,x
    sta VMDATA
    lda paint_render_planes+1,x
    sta VMDATA+1
    lda paint_render_planes,x
    sta VMDATA
    lda paint_render_planes+1,x
    sta VMDATA+1
    lda paint_render_planes,x
    sta VMDATA
    lda paint_render_planes+1,x
    sta VMDATA+1
    lda paint_render_planes,x
    sta VMDATA
    lda paint_render_planes+1,x
    sta VMDATA+1
    inx
    inx
    cpx #8
    bcc write_mixed_planes
    rts
add_mixed_color:
    sta paint_render_color
    rep #$20
    .a16
    tya
    asl a
    tax
    sep #$20
    .a8
    lda paint_render_color
    lsr a
    bcc mixed_plane_1
    lda paint_render_planes,x
    ora paint_render_mask
    sta paint_render_planes,x
mixed_plane_1:
    lda paint_render_color
    and #2
    beq mixed_plane_2
    lda paint_render_planes+1,x
    ora paint_render_mask
    sta paint_render_planes+1,x
mixed_plane_2:
    lda paint_render_color
    and #4
    beq mixed_plane_3
    lda paint_render_planes+4,x
    ora paint_render_mask
    sta paint_render_planes+4,x
mixed_plane_3:
    lda paint_render_color
    and #8
    beq added_mixed_color
    lda paint_render_planes+5,x
    ora paint_render_mask
    sta paint_render_planes+5,x
added_mixed_color:
    rts
address_paint_cell:
    rep #$20
    .a16
    txa
    clc
    adc #PAINT_MAP
    sta paint_cell_address
    sta VMADD
    sep #$20
    .a8
    rts

.segment "RODATA"
transparent_paint_word:
    .byte 0
paint_palette:
    .word 0,$001F,$03E0,$7C00,$03FF,$7FE0,$7C1F,$7FFF
    .word $0000,$021F,$401F,$03F0,$7E10,$03FF,$0000,$7FFF
paint_change_masks:
    .repeat 16, mask
        .word ($000F * (mask & 1)) | ($00F0 * ((mask >> 1) & 1)) | ($0F00 * ((mask >> 2) & 1)) | ($F000 * ((mask >> 3) & 1))
    .endrepeat
paint_dirty_masks:
    .byte $01,$02,$04,$08,$10,$20,$40,$80
fine_paint_starts:
    .repeat 12, color
        .byte color * FINE_PAINT_SHAPES
    .endrepeat
fine_paint_entries:
    ; Bits 14/15 reflect the canonical mask within its 8×8 tile.
    .scope
        FINE = $3C00 + (FINE_PAINT_TILES - MENU_TILES) / 16
        H = $4000
        V = $8000
        .word FINE, FINE, FINE | H, FINE + 1
        .word FINE | V, FINE + 2, (FINE + 3) | H, FINE + 4
        .word FINE | H | V, FINE + 3, (FINE + 2) | H, (FINE + 4) | H
        .word (FINE + 1) | V, (FINE + 4) | V, (FINE + 4) | H | V, FINE
    .endscope

.include "paint_erase.asm"

.segment "PAINT_DATA"
.macro paint_plane_pair color, quadrants, plane
    .local upper_bits, lower_bits
    upper_bits = ($F0 * (quadrants & 1)) | ($0F * ((quadrants >> 1) & 1))
    lower_bits = ($F0 * ((quadrants >> 2) & 1)) | ($0F * ((quadrants >> 3) & 1))
    .repeat 2, half
        .repeat 4
            .if half = 0
                .byte upper_bits * ((color >> plane) & 1), upper_bits * ((color >> (plane + 1)) & 1)
            .else
                .byte lower_bits * ((color >> plane) & 1), lower_bits * ((color >> (plane + 1)) & 1)
            .endif
        .endrepeat
    .endrepeat
.endmacro
fine_paint_tiles:
    .repeat 12, color
        paint_plane_pair color + 1, 1, 0
        paint_plane_pair color + 1, 1, 2
        paint_plane_pair color + 1, 3, 0
        paint_plane_pair color + 1, 3, 2
        paint_plane_pair color + 1, 5, 0
        paint_plane_pair color + 1, 5, 2
        paint_plane_pair color + 1, 9, 0
        paint_plane_pair color + 1, 9, 2
        paint_plane_pair color + 1, 7, 0
        paint_plane_pair color + 1, 7, 2
    .endrepeat
fine_paint_cursor:
.assert fine_paint_cursor - fine_paint_tiles = 12 * FINE_PAINT_SHAPES * 32, error, "fine drawing table disagrees with tile data"
    .repeat 4, quadrant
        .repeat 2
            .repeat 8, row
                .if row / 4 <> quadrant / 2
                    .byte 0,0
                .elseif row .mod 4 = 0 .or row .mod 4 = 3
                    .byte $F0 >> (4 * (quadrant & 1)), $F0 >> (4 * (quadrant & 1))
                .else
                    .byte $90 >> (4 * (quadrant & 1)), $90 >> (4 * (quadrant & 1))
                .endif
            .endrepeat
        .endrepeat
    .endrepeat
fine_paint_erase:
    .repeat 16, quadrants
        paint_plane_pair 13, quadrants, 0
        paint_plane_pair 13, quadrants, 2
    .endrepeat
fine_paint_tiles_end:
.assert USER_BORDER_TILES + (user_border_tiles_end - user_border_tiles) / 2 <= FINE_PAINT_TILES, error, "user border and drawing tiles overlap"
.assert FINE_PAINT_TILES + (fine_paint_tiles_end - fine_paint_tiles) / 2 = PAINT_MIXED_VRAM, error, "static and dynamic drawing tiles must be contiguous"
.assert (FINE_PAINT_TILES - MENU_TILES) / $1000 = (FINE_PAINT_TILES + (fine_paint_tiles_end - fine_paint_tiles - 1) / 2 - MENU_TILES) / $1000, error, "fine drawing tiles cross map index high-byte boundary"
