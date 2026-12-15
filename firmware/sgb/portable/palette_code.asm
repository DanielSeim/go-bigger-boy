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
.ifdef LOCAL_PALETTE_PASSWORDS
    lda menu_pad_edges
    and #$10
    beq palette_code_current_format
    jmp toggle_palette_code_format
palette_code_current_format:
    lda palette_code_open
    cmp #2
    bne read_hex_palette_code
    jmp read_decimal_palette_code
read_hex_palette_code:
.endif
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
insert_palette_digit:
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
.ifdef LOCAL_PALETTE_PASSWORDS
    lda palette_code_open
    cmp #2
    bne palette_code_render_hex
    jmp draw_decimal_palette_code
palette_code_render_hex:
.endif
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

.ifdef LOCAL_PALETTE_PASSWORDS
; The panel reuses its temporary RGB storage for the three BCD words.
; Byte 6 contains the invalid-code indicator while in decimal mode.
toggle_palette_code_format:
    lda palette_code_open
    cmp #2
    bne open_decimal_palette_code
    jmp open_palette_code
open_decimal_palette_code:
    lda #2
    sta palette_code_open
    stz palette_code_digit
    ldx #6
:
    stz palette_code_words,x
    dex
    bpl :-
    inc palette_code_dirty
    rts

.segment "PAINT_CODE"
read_decimal_palette_code:
    lda menu_pad_edges+1
    bpl decimal_code_check_apply
    jmp cancel_palette_code
decimal_code_check_apply:
.if .defined(LOCAL_PALETTE_INDICES) .and (.not .defined(LOCAL_PALETTE_PASSWORD_OVERRIDES))
    lda menu_pad_edges
    and #$40                    ; X describes the current custom palette.
    beq :+
    jmp export_local_palette_indices
:
.endif
    lda menu_pad_edges
    bmi apply_decimal_palette_code
    lda menu_pad_edges+1
    and #$0F
    beq decimal_code_done
    inc palette_code_dirty
    stz palette_code_words+6
    lda menu_pad_edges+1
    bit #$01
    beq decimal_code_check_left
    inc palette_code_digit
    lda palette_code_digit
    cmp #12
    bcc decimal_code_check_left
    stz palette_code_digit
decimal_code_check_left:
    lda menu_pad_edges+1
    bit #$02
    beq decimal_code_check_change
    lda palette_code_digit
    bne decimal_code_left
    lda #12
decimal_code_left:
    dec a
    sta palette_code_digit
decimal_code_check_change:
    lda menu_pad_edges+1
    and #$0C
    beq decimal_code_done
    lda palette_code_digit
    jsr palette_code_nibble
    pha
    lda menu_pad_edges+1
    bit #$08
    beq decimal_code_down
    pla
    inc a
    cmp #10
    bcc decimal_code_insert
    lda #0
    bra decimal_code_insert
decimal_code_down:
    pla
    bne :+
    lda #10
:
    dec a
decimal_code_insert:
    ; Reuse the hexadecimal editor's masked nibble write.
    cpy #0
    jmp insert_palette_digit
decimal_code_done:
    rts

apply_decimal_palette_code:
.ifdef LOCAL_PALETTE_PASSWORD_OVERRIDES
    ldx #0
    rep #$20
    .a16
find_local_palette_password:
    lda f:$020000 + palette_passwords,x
    cmp palette_code_words
    bne next_local_palette_password
    lda f:$020000 + palette_passwords+2,x
    cmp palette_code_words+2
    bne next_local_palette_password
    lda f:$020000 + palette_passwords+4,x
    cmp palette_code_words+4
    bne next_local_palette_password
    .repeat 4, color
        lda f:$020000 + palette_passwords+6+color*2,x
        sta palette_code_words+color*2
    .endrepeat
    sep #$20
    .a8
    jmp apply_palette_code
    .a16
next_local_palette_password:
    txa
    clc
    adc #14
    tax
    cpx #palette_passwords_end - palette_passwords
    bcc find_local_palette_password
    sep #$20
    .a8
.endif
.ifdef LOCAL_PALETTE_INDICES
    jmp apply_local_palette_indices
.endif
decimal_palette_missing:
    lda #1
    sta palette_code_words+6
    inc palette_code_dirty
    rts

.ifdef LOCAL_PALETTE_INDICES
; Nibble lookup does not use this scratch mask word. Decoded colors live
; on the stack until all four indices resolve, preserving rejected input.
.segment "LATE_CODE"
palette_code_index = palette_code_mask
apply_local_palette_indices:
    ; Decode three digits per shade, regardless of the displayed dash
    ; positions. Keep the entered digits until all four indices resolve.
    stz palette_code_render
    ldy #0
next_palette_index_shade:
    phy
    lda palette_code_render
    jsr palette_code_nibble
    sta $4202                  ; SNES multiplier input A.
    lda #100
    sta $4203                  ; SNES multiplier input B.
    inc palette_code_render
    lda palette_code_render
    jsr palette_code_nibble
    rep #$20
    .a16
    and #$00FF
    asl a
    tax
    asl a
    asl a
    stx palette_code_index
    clc
    adc palette_code_index
    clc
    adc $4216
    sta palette_code_index
    sep #$20
    .a8
    inc palette_code_render
    lda palette_code_render
    jsr palette_code_nibble
    rep #$20
    .a16
    and #$00FF
    clc
    adc palette_code_index
    asl a
    ply
    clc
    adc palette_index_offsets,y
    tax
    lda f:$020000 + palette_index_colors,x
    bmi missing_palette_index
    pha
    iny
    iny
    sep #$20
    .a8
    inc palette_code_render
    cpy #8
    bne next_palette_index_shade
    rep #$20
    .a16
    ldx #6
:
    pla
    sta palette_code_words,x
    dex
    dex
    bpl :-
    sep #$20
    .a8
    jmp apply_palette_code
.a16
missing_palette_index:
    cpy #0
    beq palette_index_stack_ready
:
    pla
    dey
    dey
    bne :-
palette_index_stack_ready:
    sep #$20
    .a8
    jmp decimal_palette_missing

.ifndef LOCAL_PALETTE_PASSWORD_OVERRIDES
export_local_palette_indices:
    ; Find the lowest exact index for each shade. Keep the candidate
    ; indices on the stack, so a missing color cannot change the digits.
    rep #$20
    .a16
    ldy #0
export_index_shade:
    lda palette_index_offsets,y
    tax
    clc
    adc #2000
    sta palette_code_index
    lda a:CUSTOM_PALETTE,y
    sta palette_code_cursor_byte
export_index_search:
    lda f:$020000 + palette_index_colors,x
    cmp palette_code_cursor_byte
    beq export_index_found
    inx
    inx
    cpx palette_code_index
    bcc export_index_search
    jmp missing_palette_index
export_index_found:
    txa
    sec
    sbc palette_index_offsets,y
    lsr a
    pha
    iny
    iny
    cpy #8
    bcc export_index_shade

    ; Convert the stacked indices to packed decimal in reverse order.
    ; Within each three-digit index write units, tens and hundreds.
    stz palette_code_words
    stz palette_code_words+2
    stz palette_code_words+4
    stz palette_code_words+6
    sep #$20
    .a8
    lda #11
    sta palette_code_render
export_index_digits:
    rep #$20
    .a16
    pla
    ldy #0
    sec
export_index_hundreds:
    sbc #100
    bcc export_index_tens_start
    iny
    bra export_index_hundreds
export_index_tens_start:
    adc #100
    sty palette_code_mask
    ldy #0
    sec
export_index_tens:
    sbc #10
    bcc export_index_units
    iny
    bra export_index_tens
export_index_units:
    adc #10
    sty palette_code_shift
    sep #$20
    .a8
    jsr write_exported_palette_digit
    lda palette_code_shift
    jsr write_exported_palette_digit
    lda palette_code_mask
    jsr write_exported_palette_digit
    lda palette_code_render
    bpl export_index_digits
    stz palette_code_digit
    inc palette_code_dirty
    rts

write_exported_palette_digit:
    pha
    lda palette_code_render
    jsr palette_code_field
    pla
    cpy #0
    jsr insert_palette_digit
    dec palette_code_render
    rts
.endif
.endif

.segment "LATE_CODE"
draw_decimal_palette_code:
    stz palette_code_dirty
    stz palette_code_render
    ldy #MENU_MAP + 10 * 32 + 10
    sty VMADD
    ldx #0
    lda palette_code_words+6
    beq decimal_mode_valid
:
    lda decimal_code_invalid,x
    jsr publish_editor_cell
    inx
    cpx #13
    bcc :-
    bra decimal_code_digits
decimal_mode_valid:
    lda decimal_code_label,x
    jsr publish_editor_cell
    inx
    cpx #13
    bcc decimal_mode_valid
decimal_code_digits:
    ldy #MENU_MAP + 12 * 32 + 7
    sty VMADD
decimal_next_digit:
    lda palette_code_render
    beq decimal_write_digit
    and #3
    bne decimal_write_digit
    lda #21
    jsr publish_editor_cell
decimal_write_digit:
    lda palette_code_render
    jsr palette_code_nibble
    tax
    lda palette_hex_tiles,x
    jsr publish_editor_cell
    inc palette_code_render
    lda palette_code_render
    cmp #12
    bcc decimal_next_digit
    ; The RGB panel has five extra cells. Erase them on format changes.
    ldx #5
:
    lda #1
    jsr publish_editor_cell
    dex
    bne :-
    ldx #0
    ldy #MENU_MAP + 13 * 32 + 7
    sty VMADD
decimal_next_cursor:
    txa
    beq decimal_write_cursor
    and #3
    bne decimal_write_cursor
    lda #1
    jsr publish_editor_cell
decimal_write_cursor:
    txa
    cmp palette_code_digit
    jsr write_editor_cursor
    inx
    cpx #16
    bcc decimal_next_cursor
    rts
.endif

.segment "RODATA"
palette_hex_tiles:
    .repeat 10, digit
        .byte (hex_glyphs - menu_tiles) / 32 + digit
    .endrepeat
    .byte 3,4,5,6,7,(hex_glyphs - menu_tiles) / 32 + 10
.segment "CHART_DATA"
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
.ifdef LOCAL_PALETTE_PASSWORDS
    menu_label_row "R CODE MODE"
.else
    menu_label_row ""
.endif
    .res 14 * 32 * 2, 0
.assert * - palette_code_tilemap = MAP_SIZE, error, "palette code map has an invalid size"

.ifdef LOCAL_PALETTE_PASSWORDS
.segment "RODATA"
decimal_code_label:
    .byte 6,7,5,$1B,9,3,8,1,5,11,6,7,1 ; DECIMAL CODE
decimal_code_invalid:
    .byte 5,11,6,7,1,10,11,15,1,14,7,15,1 ; CODE NOT SET
.ifdef LOCAL_PALETTE_INDICES
palette_index_offsets:
    .word 0,2000,4000,6000
.segment "CHART_DATA"
palette_index_colors:
    .incbin "palette-indices.bin"
    .assert * - palette_index_colors = 8000, error, "invalid decimal palette index table"
.endif
.endif
.ifdef LOCAL_PALETTE_PASSWORD_OVERRIDES
.segment "CHART_DATA"
palette_passwords:
    .incbin "palette-passwords.bin"
palette_passwords_end:
    .assert (* - palette_passwords) .mod 14 = 0, error, "invalid palette mapping table"
.endif
