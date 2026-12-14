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
    stz paint_mouse_steps
    stz paint_mouse_steps+1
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
    stz paint_mouse_steps
    stz paint_mouse_steps+1
    lda paint_active
    beq mouse_full_cell
    jsr paint_brush_step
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
    lda paint_active
    bne mouse_capture_stroke_axis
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

mouse_capture_stroke_axis:
    ; Decode sign and magnitude in a word so 127 pixels plus the
    ; fractional carry fit in either direction.
    rep #$20
    .a16
    lda mouse_serial
    and #$007F
    tay
    sep #$20
    .a8
    lda mouse_serial
    bpl mouse_stroke_positive
    rep #$20
    .a16
    tya
    eor #$FFFF
    inc a
    bra mouse_stroke_delta
    .a8
mouse_stroke_positive:
    rep #$20
    .a16
    tya
mouse_stroke_delta:
    sta paint_mouse_delta
    lda mouse_remainder,x
    and #$00FF
    bit #$0080
    beq mouse_stroke_add
    ora #$FF00
mouse_stroke_add:
    clc
    adc paint_mouse_delta
    bmi mouse_stroke_negative
    jsr mouse_split_cells
    .a8
    lda paint_mouse_delta
    sta mouse_remainder,x
    tya
    bra mouse_stroke_store
    .a16
mouse_stroke_negative:
    eor #$FFFF
    inc a
    jsr mouse_split_cells
    .a8
    lda paint_mouse_delta
    eor #$FF
    inc a
    sta mouse_remainder,x
    tya
    eor #$FF
    inc a
mouse_stroke_store:
    sta paint_mouse_steps,x
    inx
    cpx #2
    beq mouse_stroke_axes_done
    jmp mouse_axis
mouse_stroke_axes_done:
    rts

; A = absolute pixels, Y returns complete cells, scratch word the remainder.
mouse_split_cells:
    tay
    sep #$20
    .a8
    lda mouse_step_size
    dec a
    sta paint_mouse_delta
    tya
    and paint_mouse_delta
    sta paint_mouse_delta
    lda mouse_step_size
    cmp #1
    beq mouse_stroke_units_ready
    cmp #2
    beq mouse_split_detail
    cmp #4
    beq mouse_split_fine
    tya
    lsr a
    bra mouse_split_shift
mouse_split_fine:
    tya
mouse_split_shift:
    lsr a
    bra mouse_split_tail
mouse_split_detail:
    tya
mouse_split_tail:
    lsr a
    tay
mouse_stroke_units_ready:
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
    bne mouse_palette_tools
    lda menu_open
    cmp #MENU_MOUSE
    bne mouse_previous_setting
    lda menu_row
    beq mouse_open_editor
    cmp #1
    bne mouse_previous_setting
mouse_open_editor:
    lda menu_pad_edges+1
    ora #$40                  ; Right click opens the editor like Y.
    sta menu_pad_edges+1
    rts
mouse_previous_setting:
    ; In the settings panel, right click selects the previous choice.
    lda #2
    ora menu_pad_edges+1
    sta menu_pad_edges+1
    rts
mouse_palette_tools:
.ifdef LOCAL_PALETTE_PASSWORDS
    lda palette_code_open
    beq mouse_check_open_palette_tool
    lda mouse_motion
    bit #$04                   ; Right-click downward switches code format.
    bne mouse_editor_r
mouse_check_open_palette_tool:
.endif
    lda palette_chart_open
    ora palette_code_open
    beq mouse_check_tool_motion
    lda #$80                   ; Cancel a chart or code edit like B.
    bra mouse_editor_high_edge
mouse_check_tool_motion:
    lda menu_open
    cmp #MENU_MOUSE
    bne mouse_decrement_color
    lda mouse_motion
    bit #$08
    bne mouse_open_palette_chart
    bit #$04
    bne mouse_open_palette_code
mouse_decrement_color:
    lda #$40                    ; Right click subtracts in the RGB editor.
    ora menu_pad_edges
    sta menu_pad_edges
mouse_menu_done:
    rts

mouse_open_palette_chart:
mouse_editor_r:
    lda #$10                   ; R opens the chart or switches code format.
    bra mouse_editor_low_edge
mouse_open_palette_code:
    lda #$20                   ; L opens the code panel.
mouse_editor_low_edge:
    ora menu_pad_edges
    sta menu_pad_edges
    rts
mouse_editor_high_edge:
    ora menu_pad_edges+1
    sta menu_pad_edges+1
    rts

mouse_positive_bits:
    .byte $04,$01
mouse_negative_bits:
    .byte $08,$02
