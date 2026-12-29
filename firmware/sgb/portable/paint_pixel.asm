; SPDX-License-Identifier: GPL-3.0-or-later
; Individual pixels use native SNES 4bpp planes. Two pools keep
; live artwork and its undo snapshot separate from the cartridge's RAM.
.segment "PAINT_CODE"

prepare_paint_pixel_planes:
    lda paint_cell_pixels+1
    cmp #>PAINT_PIXEL_MARKER
    beq read_pixel_planes
    jsr prepare_paint_detail_pixels
    phx
    jsr encode_paint_detail_planes
    .a16
    .repeat 4, row
        lda paint_detail_low + 2 * row
        sta paint_pixel_planes + 4 * row
        sta paint_pixel_planes + 4 * row + 2
        lda paint_detail_high + 2 * row
        sta paint_pixel_planes + 16 + 4 * row
        sta paint_pixel_planes + 16 + 4 * row + 2
    .endrepeat
    sep #$20
    .a8
    plx
    rts

read_pixel_planes:
    phx
    lda paint_cell_pixels
    jsr paint_pixel_offset
    .a16
    .repeat 8, word
        lda f:PAINT_PIXEL_LOW + 2 * word,x
        sta paint_pixel_planes + 2 * word
        lda f:PAINT_PIXEL_HIGH + 2 * word,x
        sta paint_pixel_planes + 16 + 2 * word
    .endrepeat
    bra finish_pixel_copy

write_pixel_planes:
    phx
    lda paint_pixel_slot
    jsr paint_pixel_offset
    .a16
    .repeat 8, word
        lda paint_pixel_planes + 2 * word
        sta f:PAINT_PIXEL_LOW + 2 * word,x
        lda paint_pixel_planes + 16 + 2 * word
        sta f:PAINT_PIXEL_HIGH + 2 * word,x
    .endrepeat
finish_pixel_copy:
    sep #$20
    .a8
    plx
    rts

paint_pixel_offset:
    rep #$20
    .a16
    and #$00FF
    .repeat 4
        asl a
    .endrepeat
    tax
    rts
    .a8

edit_pixel_cell_with_larger_brush:
    lda paint_detail
    ora paint_fine
    bne edit_paint_pixel
    lda paint_target_color
    jsr repeat_paint_color
    jmp record_paint_change

edit_paint_pixel:
    jsr prepare_paint_pixel_planes
    jsr choose_paint_pixel_span
    jsr ink_paint_pixel_span
    lda paint_pixel_changed
    bne :+
    rts
:
    jmp commit_paint_pixel_edit

choose_paint_pixel_span:
    ; Align the mask and scanline to the selected 1-, 2-, 4- or 8-pixel brush.
    phx
    jsr paint_brush_step
    sta paint_pixel_span
    dec a
    eor #$FF
    sta paint_pixel_mask
    and paint_x
    rep #$20
    .a16
    and #7
    tax
    sep #$20
    .a8
    rep #$20
    .a16
    lda paint_pixel_span
    and #$00FF
    tay
    sep #$20
    .a8
    lda paint_pixel_widths,y
    cpx #0
    beq pixel_width_ready
shift_pixel_width:
    lsr a
    dex
    bne shift_pixel_width
pixel_width_ready:
    pha
    lda paint_pixel_mask
    and paint_y
    rep #$20
    .a16
    and #7
    asl a
    tay
    sep #$20
    .a8
    pla
    sta paint_pixel_mask
    plx
    rts

ink_paint_pixel_span:
    stz paint_pixel_changed
ink_next_pixel_row:
    lda paint_target_color
    sta paint_render_color
    .repeat 4, plane
        .define pixel_plane_byte paint_pixel_planes + 16 * (plane / 2) + (plane .mod 2)
        lsr paint_render_color
        bcc :+
        lda pixel_plane_byte,y
        ora paint_pixel_mask
        bra :++
:
        lda paint_pixel_mask
        eor #$FF
        and pixel_plane_byte,y
:
        cmp pixel_plane_byte,y
        beq :+
        sta pixel_plane_byte,y
        inc paint_pixel_changed
:
        .undefine pixel_plane_byte
    .endrepeat
    iny
    iny
    dec paint_pixel_span
    beq :+
    jmp ink_next_pixel_row
:
    rts

commit_paint_pixel_edit:
    ; A character that can be represented exactly with two-pixel marks
    ; returns its individual-pixel slot to the pool. The detail writer
    ; further folds uniform quadrants into the ordinary canvas word.
    lda #1
    sta paint_pixel_changed
    jsr pack_pixel_pairs
    bcc save_pixel_edit
    jmp commit_paint_detail_from_pixel
save_pixel_edit:
    lda paint_cell_pixels+1
    cmp #>PAINT_PIXEL_MARKER
    bne claim_pixel_slot
    lda paint_cell_pixels
    bra edit_pixel_slot_ready
claim_pixel_slot:
    phx
    ldx #0
find_pixel_bitmap:
    lda paint_undo_stroke
    bne exclude_saved_pixels
    lda paint_pixel_used,x
    bra scan_pixel_bitmap
exclude_saved_pixels:
    lda paint_pixel_used,x
    ora paint_pixel_saved,x
scan_pixel_bitmap:
    cmp #$FF
    bne scan_pixel_bits
    inx
    cpx #PAINT_PIXEL_SLOTS / 8
    bcc find_pixel_bitmap
    plx
    rts
scan_pixel_bits:
    ldy #0
scan_pixel_slot:
    lsr a
    bcc take_pixel_slot
    iny
    bra scan_pixel_slot
take_pixel_slot:
    jsr paint_bitmap_tile
    txa
    plx
edit_pixel_slot_ready:
    sta paint_pixel_slot
    jsr remember_paint_cell
    lda paint_cell_pixels+1
    cmp #>PAINT_DETAIL_MARKER
    bne :+
    jsr release_paint_detail_cell
:
    phx
    lda paint_pixel_slot
    jsr paint_bitmap_position_from_slot
    lda paint_dirty_masks,y
    ora paint_pixel_used,x
    sta paint_pixel_used,x
    plx
    jsr write_pixel_planes
    lda paint_pixel_slot
    sta paint_cell_value
    lda #>PAINT_PIXEL_MARKER
    sta paint_cell_value+1
    jsr write_paint_cell
    jmp mark_detail_edit_dirty

pack_pixel_pairs:
    phx
    ldy #0
    ldx #0
pack_pixel_pair_row:
    .repeat 4, plane
        .define pair_plane_byte paint_pixel_planes + 16 * (plane / 2) + (plane .mod 2)
        lda pair_plane_byte,y
        cmp pair_plane_byte+2,y
        bne pixel_pairs_differ
        lsr a
        eor pair_plane_byte,y
        and #$55
        bne pixel_pairs_differ
        .undefine pair_plane_byte
    .endrepeat
    lda #$80
    sta paint_pixel_mask
pack_pixel_pair_half:
    jsr read_pixel_pair_color
    sta paint_render_color
    lsr paint_pixel_mask
    lsr paint_pixel_mask
    jsr read_pixel_pair_color
    .repeat 4
        asl a
    .endrepeat
    ora paint_render_color
    sta paint_detail_pixels,x
    inx
    lsr paint_pixel_mask
    lsr paint_pixel_mask
    bne pack_pixel_pair_half
    iny
    iny
    iny
    iny
    cpy #16
    beq pixel_pairs_complete
    jmp pack_pixel_pair_row
pixel_pairs_complete:
    plx
    sec
    rts
pixel_pairs_differ:
    plx
    clc
    rts

read_pixel_pair_color:
    lda #0
    .repeat 4, plane
        .define pair_plane_byte paint_pixel_planes + 16 * (plane / 2) + (plane .mod 2)
        pha
        lda pair_plane_byte,y
        and paint_pixel_mask
        beq :+
        pla
        ora #1 << plane
        pha
:
        pla
        .undefine pair_plane_byte
    .endrepeat
    rts

release_paint_pixel_slot:
    phx
    lda paint_cell_pixels
    jsr paint_bitmap_position_from_slot
    lda paint_dirty_masks,y
    eor #$FF
    and paint_pixel_used,x
    sta paint_pixel_used,x
    plx
    rts

save_paint_pixel_undo:
    .repeat PAINT_PIXEL_SLOTS / 8, group
        lda paint_pixel_used + group
        sta paint_pixel_saved + group
    .endrepeat
    .repeat PAINT_PIXEL_SLOTS / 8 - 1, group
        ora paint_pixel_used + group
    .endrepeat
    beq save_empty_pixel_undo
    phb
    rep #$20
    .a16
    .macro save_pixel_undo_plane live, head, middle, tail, last
        ldx #.loword(live)
        ldy #.loword(head)
        lda #PAINT_PIXEL_UNDO_HEAD - 1
        mvn #$7E,#$7E
        ldy #.loword(middle)
        lda #PAINT_PIXEL_UNDO_MIDDLE - 1
        mvn #$7E,#$7E
        ldy #.loword(tail)
        lda #PAINT_PIXEL_UNDO_TAIL - 1
        mvn #$7E,#$7E
        ldy #.loword(last)
        lda #PAINT_PIXEL_UNDO_LAST - 1
        mvn #$7E,#$7E
    .endmacro
    save_pixel_undo_plane PAINT_PIXEL_LOW, PAINT_PIXEL_UNDO_LOW, PAINT_PIXEL_UNDO_LOW_MIDDLE, PAINT_PIXEL_UNDO_LOW_TAIL, PAINT_PIXEL_UNDO_LOW_END
    save_pixel_undo_plane PAINT_PIXEL_HIGH, PAINT_PIXEL_UNDO_HIGH, PAINT_PIXEL_UNDO_HIGH_MIDDLE, PAINT_PIXEL_UNDO_HIGH_TAIL, PAINT_PIXEL_UNDO_HIGH_END
    plb
    sep #$20
    .a8
save_empty_pixel_undo:
    rts

restore_paint_pixel_tile:
    phx
    lda paint_cell_value
    jsr paint_pixel_offset
    .a16
    ; Choose the corresponding pair of Undo segments, then restore both
    ; planes of this character without changing the map cell's slot.
    ldy #0
    cpx #PAINT_PIXEL_UNDO_HEAD
    bcc restore_pixel_planes
    ldy #2
    cpx #PAINT_PIXEL_UNDO_HEAD + PAINT_PIXEL_UNDO_MIDDLE
    bcc restore_pixel_planes
    ldy #4
    cpx #PAINT_PIXEL_UNDO_HEAD + PAINT_PIXEL_UNDO_MIDDLE + PAINT_PIXEL_UNDO_TAIL
    bcc restore_pixel_planes
    ldy #6
restore_pixel_planes:
    .macro restore_pixel_undo_plane origins, live
        phy
        phx
        txa
        clc
        adc origins,y
        pha
        txa
        clc
        adc #.loword(live)
        tay
        plx
        phb
        lda #15
        mvn #$7E,#$7E
        plb
        plx
        ply
    .endmacro
    restore_pixel_undo_plane pixel_undo_low_offsets, PAINT_PIXEL_LOW
    restore_pixel_undo_plane pixel_undo_high_offsets, PAINT_PIXEL_HIGH
    jmp finish_pixel_copy
    .a8

pixel_undo_low_offsets:
    ; ADC adds the slot offset modulo 16 bits before the bank-$7E copy.
    .word .loword(PAINT_PIXEL_UNDO_LOW)
    .word .loword(PAINT_PIXEL_UNDO_LOW_MIDDLE) - PAINT_PIXEL_UNDO_HEAD
    .word .loword(PAINT_PIXEL_UNDO_LOW_TAIL - PAINT_PIXEL_UNDO_HEAD - PAINT_PIXEL_UNDO_MIDDLE)
    .word .loword(PAINT_PIXEL_UNDO_LOW_END) - PAINT_PIXEL_UNDO_HEAD - PAINT_PIXEL_UNDO_MIDDLE - PAINT_PIXEL_UNDO_TAIL
pixel_undo_high_offsets:
    .word .loword(PAINT_PIXEL_UNDO_HIGH)
    .word .loword(PAINT_PIXEL_UNDO_HIGH_MIDDLE) - PAINT_PIXEL_UNDO_HEAD
    .word .loword(PAINT_PIXEL_UNDO_HIGH_TAIL - PAINT_PIXEL_UNDO_HEAD - PAINT_PIXEL_UNDO_MIDDLE)
    .word .loword(PAINT_PIXEL_UNDO_HIGH_END) - PAINT_PIXEL_UNDO_HEAD - PAINT_PIXEL_UNDO_MIDDLE - PAINT_PIXEL_UNDO_TAIL

draw_pixel_cell_cursor:
    jsr read_paint_cell
    jsr prepare_paint_pixel_planes
    jsr choose_paint_pixel_span
    lda #15
    sta paint_target_color
    jsr ink_paint_pixel_span
    lda #PAINT_PIXEL_SLOTS
    jsr publish_pixel_character
    jmp paint_published

publish_paint_pixel_tile:
    jsr release_mixed_tile
    jsr read_pixel_planes
    jsr read_paint_marks
    beq publish_pixel_art
    sta paint_detail_quad
    jsr preview_pixel_quadrants
publish_pixel_art:
    lda paint_cell_pixels
    jsr publish_pixel_character
    lda #1
    sta paint_cell_uniform
    rts

publish_pixel_character:
    rep #$20
    .a16
    and #$00FF
    pha
    .repeat 4
        asl a
    .endrepeat
    clc
    adc #PAINT_PIXEL_BASE
    sta VMADD
    .repeat 16, word
        lda paint_pixel_planes + 2 * word
        sta VMDATA
    .endrepeat
    pla
    clc
    adc #$3C00 + (PAINT_PIXEL_BASE - MENU_TILES) / 16
    sta paint_tile_entry
    sep #$20
    .a8
    jsr address_paint_cell
    ldy paint_tile_entry
    sty VMDATA
    rts

pixel_row_occupancy:
    lda paint_pixel_planes,y
    ora paint_pixel_planes+1,y
    ora paint_pixel_planes+16,y
    ora paint_pixel_planes+17,y
    rts

paint_pixel_occupancy:
    stz paint_cell_occupied
    ldy #8
    jsr occupied_pixel_quadrants
    asl a
    asl a
    sta paint_cell_occupied
    ldy #0
    jsr occupied_pixel_quadrants
    ora paint_cell_occupied
    sta paint_cell_occupied
    rts

occupied_pixel_quadrants:
    jsr pixel_row_occupancy
    sta paint_render_color
    .repeat 3
        iny
        iny
        jsr pixel_row_occupancy
        ora paint_render_color
        sta paint_render_color
    .endrepeat
    and #$F0
    beq :+
    lda #1
:
    pha
    lda paint_render_color
    and #$0F
    beq :+
    lda #2
:
    sta paint_render_color
    pla
    ora paint_render_color
    rts

erase_pixel_quadrants:
    lda paint_quadrant
    sta paint_detail_quad
    jsr read_pixel_planes
    ldy #0
erase_pixel_row:
    jsr marked_pixel_row_mask
    eor #$FF
    .repeat 4, plane
        .define pixel_plane_byte paint_pixel_planes + 16 * (plane / 2) + (plane .mod 2)
        pha
        and pixel_plane_byte,y
        sta pixel_plane_byte,y
        pla
        .undefine pixel_plane_byte
    .endrepeat
    iny
    iny
    cpy #16
    bcc erase_pixel_row
    jmp commit_paint_pixel_edit

preview_pixel_quadrants:
    ldy #0
preview_pixel_row:
    jsr marked_pixel_row_mask
    sta paint_pixel_mask
    beq advance_preview_pixel
    jsr pixel_row_occupancy
    and paint_pixel_mask
    sta paint_render_color
    lda paint_pixel_mask
    eor #$FF
    sta paint_pixel_mask
    ; Preview ink is palette entry 13. Leave holes transparent.
    .repeat 4, plane
        .define pixel_plane_byte paint_pixel_planes + 16 * (plane / 2) + (plane .mod 2)
        lda pixel_plane_byte,y
        and paint_pixel_mask
        .if plane <> 1
            ora paint_render_color
        .endif
        sta pixel_plane_byte,y
        .undefine pixel_plane_byte
    .endrepeat
advance_preview_pixel:
    iny
    iny
    cpy #16
    bcc preview_pixel_row
    rts

marked_pixel_row_mask:
    lda paint_detail_quad
    cpy #8
    bcc :+
    lsr a
    lsr a
:
    rep #$20
    .a16
    and #3
    phx
    tax
    sep #$20
    .a8
    lda paint_pixel_row_masks,x
    plx
    rts

paint_pixel_row_masks:
    .byte $00,$F0,$0F,$FF
paint_pixel_widths:
    .byte 0,$80,$C0,0,$F0,0,0,0,$FF
