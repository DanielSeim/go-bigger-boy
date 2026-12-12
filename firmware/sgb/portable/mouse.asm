; SPDX-License-Identifier: GPL-3.0-or-later
; Use the first 16 bits from the automatic latch, then clock Y and X from
; port 2. A normal pad or multitap word cannot match the low nibble signature.
.segment "CODE"

reset_mouse:
    stz mouse_connected
    stz mouse_buttons
    stz mouse_remainder
    stz mouse_remainder+1
    stz mouse_edges
    stz mouse_motion
    rts

sample_menu_mouse:
    lda JOY2+1
    bne reset_mouse
    lda JOY2
    and #$0F
    cmp #1
    bne reset_mouse
    lda #1
    sta mouse_connected
    lda JOY2
    and #$C0
    tay
    eor mouse_buttons
    and JOY2
    and #$C0
    sta mouse_edges
    tya
    sta mouse_buttons
    stz mouse_motion
    ; Allow at least 336 master clocks from the end of the automatic latch
    ; to the next serial clock. Waiting also accommodates a fast-ROM caller.
    ldy #12
mouse_latch_delay:
    dey
    bne mouse_latch_delay
    ldx #0
mouse_axis:
    stz mouse_serial
    ldy #8
mouse_read_axis:
    lda JOYSER1
    lsr a
    rol mouse_serial
    dey
    bne mouse_read_axis
    lda mouse_serial
    and #$7F
    cmp #16
    bcc mouse_magnitude_ready
    lda #16
mouse_magnitude_ready:
    tay
    lda mouse_serial
    bpl mouse_positive_delta
    tya
    eor #$FF
    inc a
    bra mouse_delta_ready
mouse_positive_delta:
    tya
mouse_delta_ready:
    clc
    adc mouse_remainder,x
    cmp #$F8
    beq mouse_negative
    bcs mouse_save_remainder
    cmp #$80
    bcs mouse_negative
    cmp #8
    bcc mouse_save_remainder
    lda mouse_positive_bits,x
    bra mouse_direction
mouse_negative:
    lda mouse_negative_bits,x
mouse_direction:
    ora mouse_motion
    sta mouse_motion
    lda #0
mouse_save_remainder:
    sta mouse_remainder,x
    inx
    cpx #2
    bne mouse_axis
    rts

merge_mouse_menu_input:
    lda menu_pad_edges+1
    ora mouse_motion
    sta menu_pad_edges+1
    lda mouse_edges
    asl a                      ; Left mouse button selects like SNES A.
    ora menu_pad_edges
    sta menu_pad_edges
    lda mouse_edges
    bpl mouse_menu_done
    lda paint_active
    bne mouse_menu_done        ; Right button erases at the drawing cursor.
    lda palette_editor
    bne mouse_decrement_color
    ; In the settings panel, right click selects the previous choice.
    lda #2
    ora menu_pad_edges+1
    sta menu_pad_edges+1
    rts
mouse_decrement_color:
    lda #$40                    ; Right click subtracts in the RGB editor.
    ora menu_pad_edges
    sta menu_pad_edges
mouse_menu_done:
    rts

mouse_positive_bits:
    .byte $04,$01
mouse_negative_bits:
    .byte $08,$02
