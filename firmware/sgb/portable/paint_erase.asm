; SPDX-License-Identifier: GPL-3.0-or-later
; Scratch masks use the low four bits. The paint buffer remains unchanged
; until the player confirms the erasure.
.segment "CODE"

mark_paint_erase:
    jsr is_paint_detail_cell
    bcc paint_larger_erase_mask
    beq :+
    jsr read_pixel_planes
    jsr paint_pixel_occupancy
    bra paint_filter_erase_mask
:
    jsr copy_paint_detail_pixels
    jsr paint_detail_occupancy
    bra paint_filter_erase_mask
paint_larger_erase_mask:
    jsr paint_canvas_mask
paint_filter_erase_mask:
    lda paint_fine
    beq paint_mark_occupied
    jsr calculate_paint_quadrant
    lda paint_erase_masks,y
    and paint_cell_occupied
    bra paint_mark_ready
paint_mark_occupied:
    lda paint_cell_occupied
paint_mark_ready:
    beq paint_mark_done
    pha
    jsr read_paint_marks
    sta paint_erase_mask
    pla
    ora paint_erase_mask
    jsr store_paint_marks
    cpx paint_erase_first
    bcs paint_mark_last
    stx paint_erase_first
paint_mark_last:
    cpx paint_erase_last
    bcc paint_mark_dirty
    stx paint_erase_last
paint_mark_dirty:
    jmp mark_dirty_paint_tile
paint_mark_done:
    rts

; A pair of adjacent tiles shares a byte of preview marks.
read_paint_marks:
    phx
    rep #$20
    .a16
    txa
    lsr a
    tax
    sep #$20
    .a8
    lda f:PAINT_ERASE,x
    plx
    bcc paint_marks_low_half
    .repeat 4
        lsr a
    .endrepeat
paint_marks_low_half:
    and #15
    rts

store_paint_marks:
    sta paint_erase_mask
    phx
    rep #$20
    .a16
    txa
    lsr a
    tax
    sep #$20
    .a8
    bcc store_paint_marks_low
    lda paint_erase_mask
    .repeat 4
        asl a
    .endrepeat
    sta paint_erase_mask
    lda f:PAINT_ERASE,x
    and #$0F
    bra store_packed_paint_marks
store_paint_marks_low:
    lda f:PAINT_ERASE,x
    and #$F0
store_packed_paint_marks:
    ora paint_erase_mask
    sta f:PAINT_ERASE,x
    plx
    rts

cancel_paint_erase:
    lda paint_erase_mode
    cmp #1
    bne paint_mark_done
    lda #2
finish_paint_erase:
    sta paint_erase_mode
    ldx paint_erase_first
    bpl paint_mark_done
    stz paint_erase_mode
    rts

publish_paint_erase:
    lda paint_erase_mode
    beq paint_mark_done
    cmp #1
    bne paint_erase_sweep
    ; Only the preview palette entry changes. The underlying art data
    ; can be restored without keeping a second copy of the painting.
    inc paint_erase_phase
    lda paint_erase_phase
    .repeat 3
        lsr a
    .endrepeat
    rep #$20
    .a16
    and #$000E
    tay
    sep #$20
    .a8
    lda #112 + 13
    sta CGADD
    lda paint_erase_colors,y
    sta CGDATA
    lda paint_erase_colors+1,y
    sta CGDATA
    rts

paint_erase_sweep:
    ldx paint_erase_first
    lda #16
    sta paint_erase_count
    lda #8
    sta paint_dirty_budget
paint_erase_next:
    jsr read_paint_marks
    beq paint_erase_advance
    sta paint_quadrant
    jsr paint_blank_available
    bcc save_erase_progress
    lda paint_dirty_budget
    cmp #4
    bcc save_erase_progress
    lda paint_erase_mode
    cmp #3
    bne paint_erase_show_canvas
    jsr read_paint_cell
    jsr is_paint_detail_cell
    bcc erase_larger_paint_cell
    beq :+
    jsr erase_pixel_quadrants
    bra paint_erase_show_canvas
:
    lda #0
    sta paint_target_color
    lda paint_quadrant
    jsr edit_paint_detail_quadrants
    bra paint_erase_show_canvas
erase_larger_paint_cell:
    lda paint_quadrant
    jsr paint_nibble_index
    lda #0
    jsr repeat_paint_color
    jsr paint_select_quadrants
    jsr remember_paint_cell
    jsr write_paint_cell
paint_erase_show_canvas:
    lda #0
    jsr store_paint_marks
    jsr publish_paint_tile
    jsr is_paint_detail_cell
    bcs pause_paint_erase_tile
    lda paint_cell_uniform
    beq charge_erase_tile
    dec paint_dirty_budget
    dec paint_dirty_budget
    dec paint_dirty_budget
charge_erase_tile:
    dec paint_dirty_budget
paint_erase_advance:
    cpx paint_erase_last
    beq paint_erase_finished
    inx
    dec paint_erase_count
    bne paint_erase_next
    bra save_erase_progress
pause_paint_erase_tile:
    cpx paint_erase_last
    beq paint_erase_finished
    inx
save_erase_progress:
    stx paint_erase_first
    lda #1
    sta paint_full_upload     ; Reserve this VBlank's budget.
    rts
paint_erase_finished:
    stz paint_erase_mode
    stz paint_undo_stroke
    ldx #$FFFF
    stx paint_erase_first
    ldx #0
    stx paint_erase_last
    lda #1
    sta paint_full_upload
    rts

.segment "RODATA"
paint_erase_masks:
    .byte $01,$02,$04,$08
paint_erase_colors:
    .word $03FF,$7FE0,$7C1F,$021F,$7E10,$401F,$03F0,$7DE0
