; SPDX-License-Identifier: GPL-3.0-or-later
; Scratch masks use the low four bits. The paint buffer remains unchanged
; until the player confirms the erasure.
.segment "CODE"

mark_paint_erase:
    lda paint_previous_cell
    .repeat 4
        lsr a
    .endrepeat
    sta paint_previous_cell
    lda paint_fine
    beq paint_mark_occupied
    jsr calculate_paint_quadrant
    lda paint_erase_masks,y
    and paint_previous_cell
    bra paint_mark_ready
paint_mark_occupied:
    lda paint_previous_cell
paint_mark_ready:
    beq paint_mark_done
    ora f:PAINT_ERASE,x
    sta f:PAINT_ERASE,x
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
paint_erase_next:
    lda f:PAINT_ERASE,x
    beq paint_erase_advance
    sta paint_quadrant
    lda paint_erase_mode
    cmp #3
    bne paint_erase_show_canvas
    lda f:PAINT_CELLS,x
    sta paint_previous_cell
    lda paint_quadrant
    .repeat 4
        asl a
    .endrepeat
    eor #$FF
    and paint_previous_cell
    bit #$F0
    bne paint_erase_store
    lda #0
paint_erase_store:
    cmp paint_previous_cell
    beq paint_erase_show_canvas
    jsr remember_paint_cell
    sta f:PAINT_CELLS,x
paint_erase_show_canvas:
    lda #0
    sta f:PAINT_ERASE,x
    jsr publish_paint_tile
paint_erase_advance:
    cpx paint_erase_last
    beq paint_erase_finished
    inx
    dec paint_erase_count
    bne paint_erase_next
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
