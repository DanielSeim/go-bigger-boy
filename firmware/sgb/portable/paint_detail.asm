; SPDX-License-Identifier: GPL-3.0-or-later
; Detailed tiles hold sixteen independent two-pixel marks in eight bytes.
; The normal canvas word stores either four colors or a detailed slot number.
.segment "CODE"

paint_brush_step:
    lda paint_pixel
    bne paint_step_one
    lda paint_detail
    bne paint_step_two
    lda paint_fine
    bne paint_step_four
    lda #8
    rts
paint_step_four:
    lda #4
    rts
paint_step_two:
    lda #2
    rts
paint_step_one:
    lda #1
    rts

align_paint_cursor:
    ; Coarse mode keeps the quadrant within the cell, as before.
    lda #1
    ldy paint_detail
    bne :+
    lda #3
:
    trb paint_x
    trb paint_y
    rts

clear_paint_mouse_motion:
    stz mouse_remainder
    stz mouse_remainder+1
    stz paint_mouse_steps
    stz paint_mouse_steps+1
    rts

is_paint_detail_cell:
    lda paint_cell_pixels+1
    cmp #>PAINT_DETAIL_MARKER
    rts

paint_detail_slot_offset:
    rep #$20
    .a16
    and #$00FF
    asl a
    asl a
    asl a
    tay
    sep #$20
    .a8
    rts

copy_paint_detail_pixels:
    lda paint_cell_pixels
    bra read_paint_detail_slot

read_paint_detail_slot:
    jsr paint_detail_slot_offset
    phx
    tyx
    rep #$20
    .a16
    .repeat 4, word
        lda f:PAINT_DETAIL_CELLS + 2 * word,x
        sta paint_detail_pixels + 2 * word
    .endrepeat
    sep #$20
    .a8
    plx
    rts

write_paint_detail_slot:
    jsr paint_detail_slot_offset
    phx
    tyx
    rep #$20
    .a16
    .repeat 4, word
        lda paint_detail_pixels + 2 * word
        sta f:PAINT_DETAIL_CELLS + 2 * word,x
    .endrepeat
    sep #$20
    .a8
    plx
    rts

prepare_paint_detail_pixels:
    ; One-pixel characters use a separate pool, even when the slot
    ; number happens to fit in the detail bitmap.
    jsr is_paint_detail_cell
    beq copy_paint_detail_pixels
    .repeat 2, half
        lda paint_cell_pixels + half
        and #15
        jsr detail_repeat_color
        sta paint_detail_pixels + 4 * half
        sta paint_detail_pixels + 4 * half + 2
        lda paint_cell_pixels + half
        .repeat 4
            lsr a
        .endrepeat
        jsr detail_repeat_color
        sta paint_detail_pixels + 4 * half + 1
        sta paint_detail_pixels + 4 * half + 3
    .endrepeat
    rts

detail_repeat_color:
    sta paint_render_color
    .repeat 4
        asl a
    .endrepeat
    ora paint_render_color
    rts

paint_detail_position:
    lda paint_y
    and #6
    sta paint_detail_offset
    lda paint_x
    and #4
    lsr a
    lsr a
    ora paint_detail_offset
    rep #$20
    .a16
    and #7
    tay
    sep #$20
    .a8
    lda paint_x
    and #2
    rts

edit_paint_detail_pixel:
    jsr prepare_paint_detail_pixels
    jsr paint_detail_position
    bne detail_edit_high_nibble
    lda #$F0
    sta paint_detail_mask
    lda paint_target_color
    bra detail_merge_pixel
detail_edit_high_nibble:
    lda #$0F
    sta paint_detail_mask
    lda paint_target_color
    .repeat 4
        asl a
    .endrepeat
detail_merge_pixel:
    sta paint_render_color
    lda paint_detail_pixels,y
    and paint_detail_mask
    ora paint_render_color
    cmp paint_detail_pixels,y
    bne detail_pixel_changed
    rts
detail_pixel_changed:
    sta paint_detail_pixels,y
    jmp commit_paint_detail_edit

edit_paint_detail_quadrants:
    sta paint_detail_quad
    jsr copy_paint_detail_pixels
    jsr fill_paint_detail_quadrants
    ; A larger brush can replace a full quadrant of detailed marks.
    jmp commit_paint_detail_edit

fill_paint_detail_quadrants:
    lda paint_target_color
    jsr detail_repeat_color
    .repeat 4, quad
        lsr paint_detail_quad
        bcc :+
        sta paint_detail_pixels + (quad / 2) * 4 + (quad .mod 2)
        sta paint_detail_pixels + (quad / 2) * 4 + (quad .mod 2) + 2
:
    .endrepeat
    rts

paint_detail_occupancy:
    stz paint_cell_occupied
    .repeat 4, quad
        lda paint_detail_pixels + (quad / 2) * 4 + (quad .mod 2)
        ora paint_detail_pixels + (quad / 2) * 4 + (quad .mod 2) + 2
        beq :+
        lda paint_cell_occupied
        ora #1 << quad
        sta paint_cell_occupied
:
    .endrepeat
    rts

commit_paint_detail_edit:
    stz paint_pixel_changed
commit_paint_detail_from_pixel:
    ; Collapse to the dense representation whenever all four quadrants
    ; are uniform. Erasing a detailed tile thus releases its character.
    stz paint_cell_value
    stz paint_cell_value+1
    .repeat 4, quad
        lda paint_detail_pixels + (quad / 2) * 4 + (quad .mod 2)
        cmp paint_detail_pixels + (quad / 2) * 4 + (quad .mod 2) + 2
        bne save_paint_detail_edit
        and #15
        jsr detail_repeat_color
        cmp paint_detail_pixels + (quad / 2) * 4 + (quad .mod 2)
        bne save_paint_detail_edit
        .if quad .mod 2 = 0
            and #$0F
        .else
            and #$F0
        .endif
        ora paint_cell_value + quad / 2
        sta paint_cell_value + quad / 2
    .endrepeat
    jmp record_paint_change

save_paint_detail_edit:
    jsr is_paint_detail_cell
    ; Folding a one-pixel tile needs its own free detail slot.
    bne allocate_paint_detail_slot
    lda paint_cell_pixels
    sta paint_detail_slot
    bra write_paint_detail_edit
allocate_paint_detail_slot:
    ; A full pool leaves the old canvas intact. During the same stroke,
    ; keep slots from the undo snapshot reserved until the next edit.
    phx
    ldx #0
find_paint_detail_slot:
    lda paint_undo_stroke
    bne exclude_journal_slots
    lda paint_detail_used,x
    bra check_paint_detail_slot
exclude_journal_slots:
    lda paint_detail_used,x
    ora paint_detail_saved,x
check_paint_detail_slot:
    cmp #$FF
    bne claim_paint_detail_slot
    inx
    cpx #PAINT_DETAIL_SLOTS / 8
    bcc find_paint_detail_slot
    plx
    lda paint_pixel_changed
    beq :+
    ; A lossless conversion is optional when no detailed slot is free.
    ; Retain the edit in the pixel pool instead.
    jmp save_pixel_edit
:
    rts
claim_paint_detail_slot:
    ldy #0
:
    lsr a
    bcc :+
    iny
    bra :-
:
    jsr paint_bitmap_tile
    txa
    sta paint_detail_slot
    plx
write_paint_detail_edit:
    jsr remember_paint_cell
    lda paint_cell_pixels+1
    cmp #>PAINT_PIXEL_MARKER
    bne :+
    jsr release_paint_pixel_slot
:
    phx
    lda paint_detail_slot
    jsr paint_bitmap_position_from_slot
    lda paint_detail_used,x
    ora paint_dirty_masks,y
    sta paint_detail_used,x
    plx
    lda paint_detail_slot
    jsr write_paint_detail_slot
    lda paint_detail_slot
    sta paint_cell_value
    lda #>PAINT_DETAIL_MARKER
    sta paint_cell_value+1
    jsr write_paint_cell
    jmp mark_detail_edit_dirty

mark_detail_edit_dirty:
    ; A confirmed erase already publishes the changed tile. Other
    ; callers queue it for VBlank, keeping the cell index for the sweep.
    lda paint_erase_mode
    cmp #3
    beq release_detail_done
    jmp mark_dirty_paint_tile

paint_bitmap_position_from_slot:
    rep #$20
    .a16
    and #$00FF
    tax
    sep #$20
    .a8
    jmp paint_bitmap_position

release_paint_detail_cell:
    jsr is_paint_detail_cell
    bcc release_detail_done
    beq :+
    jmp release_paint_pixel_slot
:
    phx
    lda paint_cell_pixels
    jsr paint_bitmap_position_from_slot
    lda paint_dirty_masks,y
    eor #$FF
    and paint_detail_used,x
    sta paint_detail_used,x
    plx
release_detail_done:
    rts

save_paint_detail_undo:
    ; One bounded copy journals all 32 slots. Both buffers are in the
    ; same WRAM bank and MVN briefly changes DBR to that bank.
    jsr save_paint_pixel_undo
    lda paint_detail_used
    ora paint_detail_used+1
    ora paint_detail_used+2
    ora paint_detail_used+3
    beq save_empty_detail_undo
    phb
    ldx #.loword(PAINT_DETAIL_CELLS)
    ldy #.loword(PAINT_DETAIL_UNDO)
    rep #$20
    .a16
    lda #PAINT_DETAIL_BYTES - 1
    mvn #$7E,#$7E
    lda paint_detail_used
    sta paint_detail_saved
    lda paint_detail_used+2
    sta paint_detail_saved+2
    sep #$20
    .a8
    plb
    rts
save_empty_detail_undo:
    stz paint_detail_saved
    stz paint_detail_saved+1
    stz paint_detail_saved+2
    stz paint_detail_saved+3
    rts

restore_paint_detail_tile:
    lda paint_cell_value+1
    cmp #>PAINT_DETAIL_MARKER
    bcc restore_detail_done
    beq :+
    jmp restore_paint_pixel_tile
:
    phx
    phy
    lda paint_cell_value
    jsr paint_detail_slot_offset
    tyx
    rep #$20
    .a16
    .repeat 4, word
        lda f:PAINT_DETAIL_UNDO + 2 * word,x
        sta f:PAINT_DETAIL_CELLS + 2 * word,x
    .endrepeat
    sep #$20
    .a8
    ply
    plx
restore_detail_done:
    rts

restore_paint_detail_bitmap:
    rep #$20
    .a16
    lda paint_detail_saved
    sta paint_detail_used
    lda paint_detail_saved+2
    sta paint_detail_used+2
    sep #$20
    .a8
    .repeat PAINT_PIXEL_SLOTS / 8, group
        lda paint_pixel_saved + group
        sta paint_pixel_used + group
    .endrepeat
    rts

publish_paint_detail_tile:
    bne publish_pixel_tile_from_detail
    jsr release_mixed_tile
    jsr copy_paint_detail_pixels
    jsr read_paint_marks
    beq publish_detail_pixels
    sta paint_detail_quad
    ; Paint the existing marks with the preview color, leaving holes
    ; transparent so the original drawing stays visible underneath.
    ldy #0
detail_mark_next_quad:
    lsr paint_detail_quad
    bcc detail_mark_skip_quad
    lda paint_detail_pixels,y
    jsr detail_preview_color
    sta paint_detail_pixels,y
    lda paint_detail_pixels+2,y
    jsr detail_preview_color
    sta paint_detail_pixels+2,y
detail_mark_skip_quad:
    iny
    cpy #2
    bne :+
    ldy #4
:
    cpy #6
    bcc detail_mark_next_quad
publish_detail_pixels:
    lda paint_cell_pixels
    jsr publish_detail_character
    lda #1
    sta paint_cell_uniform
    rts

publish_pixel_tile_from_detail:
    jmp publish_paint_pixel_tile

detail_preview_color:
    sta paint_render_color
    and #$0F
    beq :+
    lda #13
:
    sta paint_render_mask
    lda paint_render_color
    and #$F0
    beq :+
    lda #$D0
:
    ora paint_render_mask
    rts

draw_paint_detail_cursor:
    jsr read_paint_cell
    lda paint_cell_pixels+1
    cmp #>PAINT_PIXEL_MARKER
    bne :+
    jmp draw_pixel_cell_cursor
:
    jsr prepare_paint_detail_pixels
    jsr paint_detail_position
    bne :+
    lda paint_detail_pixels,y
    and #$F0
    ora #15
    bra store_paint_detail_cursor
:
    lda paint_detail_pixels,y
    and #$0F
    ora #$F0
store_paint_detail_cursor:
    sta paint_detail_pixels,y
    lda #PAINT_DETAIL_SLOTS
    jsr publish_detail_character
    jmp paint_published

publish_detail_character:
    ; Each packed byte is a four-pixel half-row. Translate its two
    ; color nibbles to four plane bytes and combine the two halves.
    phx
    rep #$20
    .a16
    and #$00FF
    pha
    .repeat 4
        asl a
    .endrepeat
    clc
    adc #PAINT_DETAIL_BASE
    sta VMADD
    jsr encode_paint_detail_planes
    .repeat 4, row
        lda paint_detail_low + 2 * row
        sta VMDATA
        sta VMDATA
    .endrepeat
    .repeat 4, row
        lda paint_detail_high + 2 * row
        sta VMDATA
        sta VMDATA
    .endrepeat
    pla
    clc
    adc #$3C00 + (PAINT_DETAIL_BASE - MENU_TILES) / 16
    sta paint_tile_entry
    plx
    sep #$20
    .a8
    jsr address_paint_cell
    ldy paint_tile_entry
    sty VMDATA
    rts

.segment "PAINT_CODE"
encode_paint_detail_planes:
    rep #$20
    .a16
    .repeat 4, row
        lda paint_detail_pixels + 2 * row
        and #$00FF
        asl a
        tax
        lda paint_detail_pixels + 2 * row + 1
        and #$00FF
        asl a
        tay
        lda f:$028000 + (paint_detail_left_low - $8000),x
        ora paint_detail_right_low,y
        sta paint_detail_low + 2 * row
        lda f:$028000 + (paint_detail_left_high - $8000),x
        ora paint_detail_right_high,y
        sta paint_detail_high + 2 * row
    .endrepeat
    rts
    .a8

.segment "CHART_DATA"
.macro detail_plane_word colors, plane, first, second
    .local low_plane, high_plane
    low_plane = first * ((colors >> plane) & 1) | second * ((colors >> (plane + 4)) & 1)
    high_plane = first * ((colors >> (plane + 1)) & 1) | second * ((colors >> (plane + 5)) & 1)
    .word low_plane | (high_plane << 8)
.endmacro
.macro detail_plane_table plane, first, second
    .repeat 256, colors
        detail_plane_word colors, plane, first, second
    .endrepeat
.endmacro
paint_detail_left_low:
    detail_plane_table 0, $C0, $30
paint_detail_left_high:
    detail_plane_table 2, $C0, $30
.segment "RODATA"
paint_detail_right_low:
    detail_plane_table 0, $0C, $03
paint_detail_right_high:
    detail_plane_table 2, $0C, $03

.assert MENU_TILES + (menu_tiles_end - menu_tiles) / 2 <= PAINT_DETAIL_BASE, error, "menu and detail characters overlap"
