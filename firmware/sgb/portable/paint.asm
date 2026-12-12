; SPDX-License-Identifier: GPL-3.0-or-later
; Original tile drawing surface on BG2. The cells and cursor have separate
; lifetimes so closing the editor keeps the drawing without baking in a cursor.
.segment "CODE"

reset_paint:
    stz paint_active
    stz paint_visible
    stz paint_palette_active
    stz paint_color
    stz paint_whole_screen
    stz paint_direction
    stz paint_repeat
    lda #4
    sta paint_x
    lda #3
    sta paint_y
    ldx #$FFFF
    stx paint_cursor_cell
    jmp queue_clear_paint

open_paint:
    stz paint_direction
    stz paint_repeat
    lda #1
    sta paint_active
    sta paint_visible
    rts

close_paint:
    stz paint_active
    stz menu_open
    rts

read_paint:
    lda menu_pad_edges+1
    bpl paint_stay_open
    jmp close_paint
paint_stay_open:
    bit #$10
    beq paint_check_clear
    lda paint_whole_screen
    eor #1
    sta paint_whole_screen
paint_check_clear:
    lda menu_pad_edges+1
    and #$20
    beq paint_check_undo
    jmp queue_clear_paint
paint_check_undo:
    lda menu_pad_edges
    and #$40
    beq paint_check_color
    jmp undo_paint_cell
paint_check_color:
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
    lda menu_open
    cmp #2
    beq paint_secondary_pad
    ldx menu_last_pad
    bra paint_pad_ready
paint_secondary_pad:
    ldx menu_last_secondary
paint_pad_ready:
    stx paint_pad_buttons
    lda paint_pad_buttons
    bmi paint_held_direction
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
    bne paint_mouse_direction
paint_new_direction:
    sta paint_direction
    pha
    lda #4
    sta paint_repeat
    pla
    bra paint_merge_directions
paint_mouse_direction:
    lda #0
paint_merge_directions:
    ora mouse_motion
    sta paint_motion
    bit #1
    beq paint_check_left
    inc paint_x
paint_check_left:
    bit #2
    beq paint_check_down
    dec paint_x
paint_check_down:
    bit #4
    beq paint_check_up
    inc paint_y
paint_check_up:
    bit #8
    beq paint_finish_move
    dec paint_y
paint_finish_move:
    lda paint_x
    and #31
    sta paint_x
    lda paint_y
    bmi paint_bottom_row
    cmp #28
    bcc paint_store_row
    lda #0
    bra paint_store_row
paint_bottom_row:
    lda #27
paint_store_row:
    sta paint_y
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
    pha
    lda paint_whole_screen
    bne paint_target_ready
    lda paint_x
    cmp #6
    bcc paint_target_ready
    cmp #26
    bcs paint_target_ready
    lda paint_y
    cmp #5
    bcc paint_target_ready
    cmp #23
    bcs paint_target_ready
    pla
    rts
paint_target_ready:
    jsr calculate_paint_position
    pla
    tay
    lda f:PAINT_CELLS,x
    sta paint_previous_cell
    tya
    cmp paint_previous_cell
    beq paint_input_done
    lda paint_previous_cell
    sta paint_undo_value
    stx paint_undo_cell
    stx paint_dirty_cell
    tya
    sta f:PAINT_CELLS,x
    rts

undo_paint_cell:
    ldx paint_undo_cell
    bmi paint_input_done
    lda paint_undo_value
    sta f:PAINT_CELLS,x
    stx paint_dirty_cell
    ldx #$FFFF
    stx paint_undo_cell
    rts

queue_clear_paint:
    lda #1
    sta paint_clear_pending
    ldx #$FFFF
    stx paint_undo_cell
    stx paint_dirty_cell
    jmp clear_paint_cells

clear_paint_cells:
    ldx #32 * 32 - 1
    lda #0
clear_paint_cell:
    sta f:PAINT_CELLS,x
    dex
    bpl clear_paint_cell
    rts

calculate_paint_position:
    rep #$20
    .a16
    lda paint_y
    and #$00FF
    .repeat 5
        asl a
    .endrepeat
    sta paint_position
    lda paint_x
    and #$00FF
    ora paint_position
    tax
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
    jsr publish_paint_tile
    ldx #$FFFF
    stx paint_cursor_cell
publish_dirty_paint_tile:
    ldx paint_dirty_cell
    bmi draw_paint_cursor
    jsr publish_paint_tile
    ldx #$FFFF
    stx paint_dirty_cell
draw_paint_cursor:
    lda paint_active
    beq paint_published
    jsr calculate_paint_position
    stx paint_cursor_cell
    jsr address_paint_cell
    lda #(paint_tiles - menu_tiles) / 32 + 12
    sta VMDATA
    lda #$3C
    sta VMDATA+1
paint_published:
    lda paint_full_upload
    lsr a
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

publish_paint_tile:
    jsr address_paint_cell
    lda f:PAINT_CELLS,x
    beq write_paint_tile
    clc
    adc #(paint_tiles - menu_tiles) / 32 - 1
write_paint_tile:
    sta VMDATA
    lda #$3C
    sta VMDATA+1
    rts

address_paint_cell:
    rep #$20
    .a16
    txa
    clc
    adc #PAINT_MAP
    sta VMADD
    sep #$20
    .a8
    rts

.segment "RODATA"
transparent_paint_word:
    .byte 0
paint_palette:
    .word 0,$001F,$03E0,$7C00,$03FF,$7FE0,$7C1F,$7FFF
    .word $0000,$021F,$401F,$03F0,$7E10,0,$0000,$7FFF
