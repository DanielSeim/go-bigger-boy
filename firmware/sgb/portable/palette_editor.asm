; SPDX-License-Identifier: GPL-3.0-or-later
; Original RGB555 editor and four color swatches on the SNES settings layer.
.segment "CODE"

reset_palette_editor:
    stz palette_chart_open
    stz palette_chart_dirty
    stz palette_code_open
    stz palette_code_dirty
    stz palette_editor
    stz editor_dirty
    stz editor_cursor_dirty
    stz editor_color
    stz editor_component
    stz editor_still
    lda #$FF
    sta editor_undo_index
    ldx #7
init_custom_colors:
    lda initial_custom_palette,x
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
    stz palette_chart_open
    stz palette_chart_dirty
    stz palette_editor
    stz palette_code_open
    stz palette_code_dirty
    stz editor_cursor_dirty
    stz editor_still
    lda #1
    sta editor_dirty
    sta menu_dirty
    rts

read_palette_editor:
    lda palette_chart_open
    beq palette_editor_check_code
    jmp read_palette_chart
palette_editor_check_code:
    lda palette_code_open
    beq palette_editor_controls
    jmp read_palette_code
palette_editor_controls:
    lda menu_pad_edges+1
    bmi close_palette_editor    ; B returns to settings.
    lda menu_pad_edges
    and #$20                    ; L+R still closes the entire settings panel.
    beq check_editor_chart
    jmp open_palette_code
check_editor_chart:
    lda menu_pad_edges
    and #$10
    beq check_editor_clear
    jmp open_palette_chart
check_editor_clear:
    lda menu_pad_edges+1
    bit #$40
    beq check_editor_still
    jmp clear_palette_edit
check_editor_still:
    lda menu_pad_edges+1
    bit #$10
    beq check_editor_undo
    jmp toggle_editor_still     ; Start previews a still picture.
check_editor_undo:
    bit #$20
    beq check_editor_shade
    jmp undo_palette_edit       ; Select recovers the last change.
check_editor_shade:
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
    lda #4
previous_editor_component:
    dec a
    bra save_editor_component
next_editor_component:
    lda editor_component
    inc a
    cmp #4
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
    lda editor_component
    cmp #3
    beq adjust_editor_lightness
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
    pha
    lda CUSTOM_PALETTE,x
    sta editor_undo_color
    pla
    sta CUSTOM_PALETTE,x
    sep #$20
    .a8
    txa
    sta editor_undo_index
    jmp mark_palette_dirty
finish_edit:
    sep #$20
.a8
editor_input_done:
    rts

adjust_editor_lightness:
    rep #$20
    .a16
    lda editor_color
    and #$00FF
    asl a
    tax
    lda CUSTOM_PALETTE,x
    sta editor_color_offset
    lda menu_pad_edges
    and #$0080
    beq darken_editor_shade
    ldy #4
lighten_component:
    lda editor_color_offset
    and component_masks,y
    cmp component_masks,y
    beq next_lighter_component
    lda editor_color_offset
    clc
    adc component_steps,y
    sta editor_color_offset
next_lighter_component:
    dey
    dey
    bpl lighten_component
    bra finish_lightness
darken_editor_shade:
    ldy #4
darken_component:
    lda editor_color_offset
    and component_masks,y
    beq next_darker_component
    lda editor_color_offset
    sec
    sbc component_steps,y
    sta editor_color_offset
next_darker_component:
    dey
    dey
    bpl darken_component
finish_lightness:
    lda editor_color_offset
    cmp CUSTOM_PALETTE,x
    bne store_custom_color
    bra finish_edit
    .a8

toggle_editor_still:
    lda editor_still
    eor #1
    sta editor_still
    ldx transfer_dest
    bne editor_input_done        ; An in-progress cartridge transfer retains ownership.
    jmp restart_capture

undo_palette_edit:
    lda editor_undo_index
    cmp #$FE
    beq restore_editor_palette
    bmi editor_input_done
    rep #$20
.a16
    and #$00FF
    tax
    lda editor_undo_color
    sta CUSTOM_PALETTE,x
    sep #$20
.a8
undo_editor_complete:
    lda #$FF
    sta editor_undo_index
    jmp mark_palette_dirty

clear_palette_edit:
    ldx #7
copy_game_to_custom:
    lda CUSTOM_PALETTE,x
    sta editor_undo_palette,x
    lda palettes,x              ; The game's current palette zero.
    sta CUSTOM_PALETTE,x
    dex
    bpl copy_game_to_custom
    lda #$FE
    sta editor_undo_index
    jmp mark_palette_dirty

restore_editor_palette:
    ldx #7
copy_editor_undo:
    lda editor_undo_palette,x
    sta CUSTOM_PALETTE,x
    dex
    bpl copy_editor_undo
    bra undo_editor_complete

draw_palette_editor:
    stz editor_dirty
    lda palette_editor
    bne show_editor_map
    jmp publish_menu_map
show_editor_map:
    lda palette_chart_open
    beq show_editor_code_or_rgb
    jmp show_palette_chart
show_editor_code_or_rgb:
    lda palette_code_open
    beq show_rgb_editor_map
    ldx #palette_code_tilemap
    lda #2
    jmp publish_editor_panel
show_rgb_editor_map:
    inc editor_cursor_dirty
    ldx #editor_tilemap
    lda #1
    jmp publish_editor_panel

draw_editor_selection:
    lda palette_chart_open
    beq draw_editor_rgb_selection
    jmp draw_palette_chart_cursor
draw_editor_rgb_selection:
    lda palette_code_open
    bne editor_selection_done
    lda editor_cursor_dirty
    bne draw_editor_cursors
    rts
editor_selection_done:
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
    ldy #MENU_MAP + 12 * 32 + 8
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
    cpx #4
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
    lda paint_palette_active
    bne custom_colors_done
    lda #116                   ; Panel palette, swatches use colors 4..7.
    sta CGADD
    jsr publish_custom_colors
custom_colors_done:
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
.segment "EDITOR_DATA"
editor_tilemap:
    .res 8 * 32 * 2, 0
    menu_label_row "CUSTOM PALETTE"
    menu_label_row "R COLOR SET"
    .res 7 * 2, 0
    .repeat 4
        .word $3C01
    .endrepeat
    .word $3C17,$3C01,$3C18,$3C01,$3C19,$3C01,$3C1A
    .res 7 * 2, $00
    .res 7 * 2, 0
    menu_label_row "L CODE SEL UNDO"
    menu_label_row "RED A+ X-"
    menu_label_row "GREEN"
    menu_label_row "BLUE"
    menu_label_row "TONE"
    menu_label_row "START STILL"
    menu_label_row "Y CLEAR B EXIT"
    .res 14 * 32 * 2, 0
.assert * - editor_tilemap = MAP_SIZE, error, "editor tilemap has an invalid size"
