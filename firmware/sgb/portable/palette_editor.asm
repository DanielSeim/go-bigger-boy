; SPDX-License-Identifier: GPL-3.0-or-later
; Original RGB555 editor and four color swatches on the SNES settings layer.
.segment "CODE"

reset_palette_editor:
    stz palette_editor
    stz editor_dirty
    stz editor_cursor_dirty
    stz editor_color
    stz editor_component
    ldx #7
init_custom_colors:
    lda palette,x
    sta CUSTOM_PALETTE,x
    dex
    bpl init_custom_colors
    rts

open_palette_editor:
    lda icon_disable
    and #1
    beq palette_editor_enabled
    rts
palette_editor_enabled:
    lda #1
    sta palette_editor
    sta editor_dirty
    lda #CUSTOM_PALETTE_ID
    sta menu_palette
    sta menu_last_palette
    jmp mark_palette_dirty

close_palette_editor:
    stz palette_editor
    stz editor_cursor_dirty
    lda #1
    sta editor_dirty
    sta menu_dirty
    rts

read_palette_editor:
    lda menu_pad_edges+1
    bmi close_palette_editor    ; B returns to settings.
    and #$03                    ; Left and right select the shade.
    beq select_editor_component
    and #$02
    beq next_editor_color
    dec editor_color
    bra wrap_editor_color
next_editor_color:
    inc editor_color
wrap_editor_color:
    lda editor_color
    and #3
    sta editor_color
    bra editor_selection_changed
select_editor_component:
    lda menu_pad_edges+1
    and #$0C
    beq edit_rgb_value
    and #$08
    beq next_editor_component
    lda editor_component
    bne previous_editor_component
    lda #3
previous_editor_component:
    dec a
    bra save_editor_component
next_editor_component:
    lda editor_component
    inc a
    cmp #3
    bcc save_editor_component
    lda #0
save_editor_component:
    sta editor_component
editor_selection_changed:
    inc editor_cursor_dirty
    rts
edit_rgb_value:
    lda menu_pad_edges
    and #$C0                   ; A adds, X subtracts.
    beq editor_input_done
    rep #$20
.a16
    lda editor_component
    and #$00FF
    asl a
    tay
    lda editor_color
    and #$00FF
    asl a
    tax
    lda component_steps,y
    sta editor_step
    lda CUSTOM_PALETTE,x
    and component_masks,y
    sta editor_color_offset
    sep #$20
.a8
    lda menu_pad_edges
    bmi increase_component
    rep #$20
.a16
    lda editor_color_offset
    beq finish_edit
    lda CUSTOM_PALETTE,x
    sec
    sbc editor_step
    bra store_custom_color
.a8
increase_component:
    rep #$20
.a16
    lda editor_color_offset
    cmp component_masks,y
    beq finish_edit
    lda CUSTOM_PALETTE,x
    clc
    adc editor_step
store_custom_color:
    sta CUSTOM_PALETTE,x
finish_edit:
    sep #$20
.a8
    jmp mark_palette_dirty
editor_input_done:
    rts

draw_palette_editor:
    stz editor_dirty
    lda palette_editor
    bne show_editor_map
    jmp publish_menu_map
show_editor_map:
    inc editor_cursor_dirty
    ldx #editor_tilemap
    jmp publish_panel_map

draw_editor_selection:
    lda editor_cursor_dirty
    bne draw_editor_cursors
    rts
draw_editor_cursors:
    stz editor_cursor_dirty
    ldx #0
    ldy #MENU_MAP + 11 * 32 + 11
draw_shade_cursor:
    sty VMADD
    txa
    cmp editor_color
    jsr write_editor_cursor
    iny
    iny
    inx
    cpx #4
    bne draw_shade_cursor
    ldx #0
    ldy #MENU_MAP + 13 * 32 + 8
draw_component_cursor:
    sty VMADD
    txa
    cmp editor_component
    jsr write_editor_cursor
    rep #$20
.a16
    tya
    clc
    adc #32
    tay
    sep #$20
.a8
    inx
    cpx #3
    bne draw_component_cursor
    rts
write_editor_cursor:
    beq selected_editor_cell
    lda #1
    bra publish_editor_cell
selected_editor_cell:
    lda #2
publish_editor_cell:
    sta VMDATA
    lda #$3C
    sta VMDATA+1
    rts

apply_custom_palette:
    lda #0
    sta CGADD
    jsr publish_custom_colors
    jsr publish_custom_colors
    jsr publish_custom_colors
    jsr publish_custom_colors
    lda #116                   ; Panel palette, swatches use colors 4..7.
    sta CGADD
    jsr publish_custom_colors
    stz palette_dirty
    rts
publish_custom_colors:
    ldx #0
write_custom_byte:
    lda CUSTOM_PALETTE,x
    sta CGDATA
    inx
    cpx #8
    bne write_custom_byte
    rts

.segment "RODATA"
component_steps:
    .word $0001,$0020,$0400
component_masks:
    .word $001F,$03E0,$7C00
editor_tilemap:
    .res 8 * 32 * 2, 0
    menu_label_row "CUSTOM PALETTE"
    menu_label_row ""
    .res 7 * 2, 0
    .repeat 4
        .word $3C01
    .endrepeat
    .word $3C17,$3C01,$3C18,$3C01,$3C19,$3C01,$3C1A
    .res 7 * 2, $00
    .res 7 * 2, 0
    menu_label_row ""
    menu_label_row ""
    menu_label_row "RED A+ X-"
    menu_label_row "GREEN"
    menu_label_row "BLUE"
    menu_label_row ""
    menu_label_row "B TO RETURN"
    .res 14 * 32 * 2, 0
.assert * - editor_tilemap = MAP_SIZE, error, "editor tilemap has an invalid size"
