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
    lda paint_active
    and paint_fine
    beq mouse_full_cell
    lda #4
    bra mouse_set_step
mouse_full_cell:
    lda #8
mouse_set_step:
    sta mouse_step_size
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
    ; Carry the unspent signed movement across reports. Bound it below
    ; one step so a large report cannot keep moving a stationary mouse.
    clc
    adc mouse_remainder,x
    bmi mouse_check_negative
    cmp mouse_step_size
    bcc mouse_save_remainder
    sec
    sbc mouse_step_size
    cmp mouse_step_size
    bcc mouse_positive_remainder
    lda mouse_step_size
    dec a
mouse_positive_remainder:
    pha
    lda mouse_positive_bits,x
    bra mouse_direction
mouse_check_negative:
    eor #$FF
    inc a
    cmp mouse_step_size
    bcs mouse_negative
    eor #$FF
    inc a
    bra mouse_save_remainder
mouse_negative:
    sec
    sbc mouse_step_size
    cmp mouse_step_size
    bcc mouse_negative_remainder
    lda mouse_step_size
    dec a
mouse_negative_remainder:
    eor #$FF
    inc a
    pha
    lda mouse_negative_bits,x
mouse_direction:
    ora mouse_motion
    sta mouse_motion
    pla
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
