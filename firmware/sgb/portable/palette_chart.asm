; SPDX-License-Identifier: GPL-3.0-or-later
; Four rows of 13 authored swatches. Show two rows at a time in BG2.
; CGRAM $12..1E and $21..2D are outside the viewport, mask and border
; colors. The first swatch row starts at palette 1 color 2 to keep
; palette 4 shade 1 of the 2bpp black mask intact.
.segment "CODE"

open_palette_chart:
    lda #1
    sta palette_chart_open
    sta editor_dirty
    stz palette_chart_x
    stz palette_chart_y
    rts

read_palette_chart:
    lda menu_pad_edges+1
    bpl check_chart_select
    jmp close_palette_chart
check_chart_select:
    lda menu_pad_edges
    bmi use_palette_swatch
    lda menu_pad_edges+1
    bit #$02
    bne previous_chart_column
    bit #$01
    beq check_chart_row
    inc palette_chart_x
    lda palette_chart_x
    cmp #13
    bcc chart_column_changed
    stz palette_chart_x
    bra chart_column_changed
previous_chart_column:
    lda palette_chart_x
    bne decrement_chart_column
    lda #13
decrement_chart_column:
    dec a
    sta palette_chart_x
chart_column_changed:
    inc palette_chart_dirty
    rts
check_chart_row:
    bit #$08
    bne previous_chart_row
    bit #$04
    beq chart_input_done
    lda palette_chart_y
    inc a
    bra store_chart_row
previous_chart_row:
    lda palette_chart_y
    dec a
store_chart_row:
    and #3
    tax
    eor palette_chart_y
    and #2
    beq same_chart_page
    inc editor_dirty
same_chart_page:
    txa
    sta palette_chart_y
    inc palette_chart_dirty
chart_input_done:
    rts

use_palette_swatch:
    rep #$20
    .a16
    lda palette_chart_y
    and #$00FF
    asl a
    tax
    lda palette_chart_rows,x
    sta editor_color_offset
    lda palette_chart_x
    and #$00FF
    asl a
    clc
    adc editor_color_offset
    pha
    lda editor_color
    and #$00FF
    asl a
    tay
    pla
    tax
    lda f:$020000 + palette_chart_colors,x
    tyx
    jsr store_custom_color
    .a8
close_palette_chart:
    stz palette_chart_open
    stz palette_chart_dirty
    lda #1
    sta editor_dirty
    rts

show_palette_chart:
    rep #$20
    .a16
    lda palette_chart_y
    and #$0002
    asl a
    tay
    ldx palette_chart_rows,y
    sep #$20
    .a8
    lda #$12
    sta CGADD
    ldy #26
    jsr write_chart_row_colors
    lda #$21
    sta CGADD
    ldy #26
    jsr write_chart_row_colors
    ldx #$FFFF
    stx palette_chart_cursor
    lda #1
    sta palette_chart_dirty
    ldx #palette_chart_tilemap
    stx A1T
    ldx #MENU_MAP
    stx VMADD
    ldx #MAP_SIZE
    stx DAS
    lda #2
    sta A1B
    jmp copy_vram
write_chart_row_colors:
    lda f:$020000 + palette_chart_colors,x
    sta CGDATA
    inx
    dey
    bne write_chart_row_colors
    rts

draw_palette_chart_cursor:
    lda palette_chart_dirty
    bne update_chart_cursor
    rts
update_chart_cursor:
    stz palette_chart_dirty
    ldx palette_chart_cursor
    bmi locate_chart_cursor
    stx VMADD
    lda #1
    jsr publish_editor_cell
locate_chart_cursor:
    rep #$20
    .a16
    lda palette_chart_x
    and #$00FF
    clc
    adc #MENU_MAP + 11 * 32 + 9
    sta editor_color_offset
    lda palette_chart_y
    and #1
    beq chart_cursor_address
    lda #2 * 32
chart_cursor_address:
    clc
    adc editor_color_offset
    sta palette_chart_cursor
    sta VMADD
    sep #$20
    .a8
    lda #2
    jmp publish_editor_cell

.segment "CODE"
palette_chart_rows:
    .word 0,26,52,78
.segment "CHART_DATA"
palette_chart_colors:
    .word $7FFF,$6739,$4210,$2108,$0000,$001F,$03E0,$7C00,$03FF,$7FE0,$7C1F,$021F,$401F
    .word $7F7F,$6F9F,$4B5F,$419F,$11BF,$1EDF,$57FE,$2FEE,$7EF1,$7E0C,$7CF8,$785B,$7C8F
    .word $5EF7,$4E73,$35AD,$2529,$14A5,$0014,$0280,$5000,$02B5,$56A0,$5415,$0155,$2815
    .word $5BDD,$4BBE,$329E,$293E,$0D1D,$167B,$3B5D,$1B4D,$5653,$5248,$50F8,$4C56,$546C
.assert * - palette_chart_colors = 4 * 13 * 2, error, "the chart requires four complete swatch rows"

.macro chart_swatch_row palette_bits, first_tile
    .res 7 * 2, 0
    .repeat 2
        .word $3C01
    .endrepeat
    .repeat 13, color
        .if first_tile + color < 12
            .word (palette_bits << 8) | ((paint_tiles - menu_tiles) / 32 + first_tile + color)
        .else
            .word (palette_bits << 8) | ((chart_extra_tiles - menu_tiles) / 32 + first_tile + color - 12)
        .endif
    .endrepeat
    .repeat 3
        .word $3C01
    .endrepeat
    .res 7 * 2, 0
.endmacro

palette_chart_tilemap:
    .res 8 * 32 * 2, 0
    menu_label_row "COLOR SET"
    menu_label_row ""
    chart_swatch_row $24,1
    menu_label_row ""
    chart_swatch_row $28,0
    menu_label_row ""
    menu_label_row "A USE B BACK"
    menu_label_row "SELECT TONE"
    .res MAP_SIZE - (* - palette_chart_tilemap), 0
.assert * - palette_chart_tilemap = MAP_SIZE, error, "the chart tilemap must fill one BG map"
