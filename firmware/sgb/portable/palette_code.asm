; SPDX-License-Identifier: GPL-3.0-or-later
; Shareable GBB color codes represent four RGB555 words as four hex groups.
; Edit a temporary copy and commit it on A or discard it on B.
.segment "CODE"

open_palette_code:
    lda #1
    sta palette_code_open
    sta palette_code_dirty
    sta editor_dirty
    stz palette_code_digit
    ldx #7
copy_palette_to_code:
    lda CUSTOM_PALETTE,x
    sta palette_code_words,x
    dex
    bpl copy_palette_to_code
    rts

read_palette_code:
    lda menu_pad_edges+1
    bpl palette_code_check_apply
    jmp cancel_palette_code
palette_code_check_apply:
    lda menu_pad_edges
    bpl palette_code_check_right
    jmp apply_palette_code
palette_code_check_right:
    lda menu_pad_edges+1
    bit #$01
    beq palette_code_left
    inc palette_code_digit
palette_code_left:
    bit #$02
    beq palette_code_wrap
    dec palette_code_digit
palette_code_wrap:
    lda palette_code_digit
    and #15
    sta palette_code_digit
    lda menu_pad_edges+1
    and #$0F
    beq palette_code_input_done
    lda #1
    sta palette_code_dirty
    lda menu_pad_edges+1
    and #$0C
    beq palette_code_input_done
    lda palette_code_digit
    jsr palette_code_field
    ldx palette_code_cursor_byte
    ; The first digit of an RGB555 word is restricted to 0..7.
    lda palette_code_digit
    and #3
    bne palette_code_normal_digit
    lda #7
    bra palette_code_mask_ready
palette_code_normal_digit:
    lda #15
palette_code_mask_ready:
    sta palette_code_mask
    sty palette_code_shift
    lda palette_code_words,x
    cpy #0
    beq palette_code_low_digit
    lsr a
    lsr a
    lsr a
    lsr a
palette_code_low_digit:
    pha
    lda menu_pad_edges+1
    bit #$08
    beq lower_code_digit
    pla
    inc a
    bra code_digit_changed
lower_code_digit:
    pla
    dec a
code_digit_changed:
    and palette_code_mask
    ldy palette_code_shift
    beq insert_code_low
    asl a
    asl a
    asl a
    asl a
    sta palette_code_value
    lda palette_code_words,x
    and #$0F
    bra write_code_digit
insert_code_low:
    sta palette_code_value
    lda palette_code_words,x
    and #$F0
write_code_digit:
    ora palette_code_value
    sta palette_code_words,x
palette_code_input_done:
    rts

apply_palette_code:
    ldx #7
copy_code_to_palette:
    lda CUSTOM_PALETTE,x
    sta editor_undo_palette,x
    lda palette_code_words,x
    sta CUSTOM_PALETTE,x
    dex
    bpl copy_code_to_palette
    lda #$FE
    sta editor_undo_index
    jsr mark_palette_dirty
cancel_palette_code:
    stz palette_code_open
    stz palette_code_dirty
    lda #1
    sta editor_dirty
    rts

; A is the digit index 0..15. Return its byte offset and low/high nibble.
palette_code_field:
    rep #$20
    .a16
    and #$000F
    pha
    lsr a
    eor #1                    ; High byte is displayed before low byte.
    tax
    pla
    and #1
    eor #1
    tay
    sep #$20
    .a8
    stx palette_code_cursor_byte
    rts

palette_code_nibble:
    jsr palette_code_field
    lda palette_code_words,x
    cpy #0
    beq palette_code_render_low
    lsr a
    lsr a
    lsr a
    lsr a
palette_code_render_low:
    and #15
    rts

draw_palette_code:
    lda palette_code_dirty
    bne palette_code_render_panel
    rts
palette_code_render_panel:
    stz palette_code_dirty
    stz palette_code_render
    ldy #MENU_MAP + 12 * 32 + 7
    sty VMADD
palette_code_next_digit:
    lda palette_code_render
    beq palette_code_write
    and #3
    bne palette_code_write
    lda #21                    ; Dash
    jsr publish_editor_cell
palette_code_write:
    lda palette_code_render
    jsr palette_code_nibble
    tax
    lda palette_hex_tiles,x
    jsr publish_editor_cell
    inc palette_code_render
    lda palette_code_render
    cmp #16
    bcc palette_code_next_digit
    ldx #0
    ldy #MENU_MAP + 13 * 32 + 7
    sty VMADD
palette_code_next_cursor:
    txa
    beq palette_code_write_cursor
    and #3
    bne palette_code_write_cursor
    lda #1
    jsr publish_editor_cell
palette_code_write_cursor:
    txa
    cmp palette_code_digit
    jsr write_editor_cursor
    inx
    cpx #16
    bcc palette_code_next_cursor
    rts

.segment "RODATA"
palette_hex_tiles:
    .repeat 10, digit
        .byte (hex_glyphs - menu_tiles) / 32 + digit
    .endrepeat
    .byte 3,4,5,6,7,(hex_glyphs - menu_tiles) / 32 + 10
palette_code_tilemap:
    .res 8 * 32 * 2, 0
    menu_label_row "PALETTE CODE"
    menu_label_row ""
    menu_label_row "RGB COLOR CODE"
    menu_label_row ""
    menu_label_row ""
    menu_label_row ""
    menu_label_row "UP DOWN EDIT"
    menu_label_row "A APPLY"
    menu_label_row "B TO RETURN"
    menu_label_row ""
    .res 14 * 32 * 2, 0
.assert * - palette_code_tilemap = MAP_SIZE, error, "palette code map has an invalid size"
