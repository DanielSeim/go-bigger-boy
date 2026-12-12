; SPDX-License-Identifier: GPL-3.0-or-later
; Original settings panel, rendered as a Mode 1 BG2 overlay.
.segment "CODE"

reset_menu:
    stz menu_open
    stz menu_dirty
    stz menu_row
    stz menu_last_pad
    stz menu_last_pad+1
    stz menu_palette
    stz menu_hide_border
    stz menu_mapping
    stz icon_disable
    stz palette_priority
    lda #1
    sta menu_last_palette
    lda #>MENU_MAP
    sta BG2SC
    lda #(MENU_TILES / $1000) << 4
    sta BG12NBA
    stz BG2HOFS
    stz BG2HOFS
    lda #$FF
    sta BG2VOFS
    sta BG2VOFS

    ldx #MENU_TILES
    stx VMADD
    ldx #menu_tiles
    stx A1T
    ldx #menu_tiles_end - menu_tiles
    stx DAS
    stz A1B
    jsr copy_vram
    ldx #MENU_MAP
    stx VMADD
    ldx #menu_tilemap
    stx A1T
    ldx #MAP_SIZE
    stx DAS
    stz A1B
    jsr copy_vram
    lda #114                  ; Palette 7: plane 1 is the panel fill
    sta CGADD
    lda #$41
    sta CGDATA
    lda #$18
    sta CGDATA
    lda #$FF
    sta CGDATA
    lda #$7F
    sta CGDATA
    jsr draw_menu_cursor
    rts

read_menu_pad:
    rep #$20
.a16
    lda JOY1
    tax
    eor menu_last_pad
    and JOY1
    sta menu_pad_edges
    stx menu_last_pad
    and #$0030
    beq menu_no_chord
    txa
    and #$0030
    cmp #$0030
    bne menu_no_chord
    sep #$20
.a8
    lda menu_open
    eor #1
    sta menu_open
    rts
.a16
menu_no_chord:
    sep #$20
.a8
    lda menu_open
    bne open_menu_input
    lda menu_pad_edges
    and #$40                  ; X toggles the user palette.
    beq menu_input_done
    jmp toggle_user_palette
open_menu_input:
    lda menu_pad_edges+1
    and #$80                  ; B closes the panel.
    bne close_menu
    lda menu_pad_edges+1
    and #$0C
    beq menu_select_input
    and #$08
    bne menu_row_up
    inc menu_row
    lda menu_row
    and #3
    bra store_menu_row
menu_row_up:
    dec menu_row
    lda menu_row
    and #3
store_menu_row:
    sta menu_row
    lda #1
    sta menu_dirty
    rts
menu_select_input:
    lda menu_pad_edges
    and #$80
    bne activate_menu_item
    lda menu_pad_edges+1
    and #3
    beq menu_input_done
activate_menu_item:
    lda menu_row
    beq cycle_user_palette
    cmp #1
    beq toggle_menu_border
    cmp #2
    beq toggle_menu_mapping
close_menu:
    stz menu_open
menu_input_done:
    rts
toggle_menu_border:
    lda menu_hide_border
    eor #1
    sta menu_hide_border
    rts
toggle_menu_mapping:
    lda icon_disable
    and #2
    bne menu_input_done
    lda menu_mapping
    eor #1
    sta menu_mapping
    rts
cycle_user_palette:
    lda icon_disable
    and #1
    bne menu_input_done
    inc menu_palette
    lda menu_palette
    and #3
    sta menu_palette
    beq mark_palette_dirty
    sta menu_last_palette
    bra mark_palette_dirty
toggle_user_palette:
    lda icon_disable
    and #1
    bne menu_input_done
    lda menu_palette
    beq restore_user_palette
    stz menu_palette
    bra mark_palette_dirty
restore_user_palette:
    lda menu_last_palette
    sta menu_palette
    bra mark_palette_dirty

game_palette_changed:
    lda palette_priority
    beq mark_palette_dirty
    stz menu_palette
mark_palette_dirty:
    lda #1
    sta palette_dirty
    rts

disable_menu_icons:
    sta icon_disable
    and #1
    beq menu_input_done
    stz menu_palette
    bra mark_palette_dirty

apply_user_palette:
    ; A is 1..3. Publish the choice over all four Game Boy palettes.
    rep #$20
.a16
    and #$00FF
    dec a
    asl a
    asl a
    asl a
    tax
    sep #$20
.a8
    ldy #4
publish_user_palette:
    phx
    .repeat 8
        lda user_palettes,x
        sta CGDATA
        inx
    .endrepeat
    plx
    dey
    bne publish_user_palette
    stz palette_dirty
    rts

draw_menu_cursor:
    ldx #0
menu_cursor_cell:
    ldy menu_cursor_addresses,x
    sty VMADD
    txa
    lsr a
    cmp menu_row
    beq draw_selected_item
    lda #1
    bra write_cursor_cell
draw_selected_item:
    lda #2
write_cursor_cell:
    sta VMDATA
    lda #$3C                  ; Palette 7 and high BG2 priority
    sta VMDATA+1
    inx
    inx
    cpx #8
    bne menu_cursor_cell
    stz menu_dirty
    rts

.segment "RODATA"
user_palettes:
    .word $7FFF,$03FF,$03E0,$001F
    .word $7FFF,$7FE0,$7C1F,$7C00
    .word $03FF,$7FFF,$4210,$0000
menu_cursor_addresses:
    .repeat 4, item
        .word MENU_MAP + (10 + 2 * item) * 32 + 8
    .endrepeat
menu_tiles:
    .res 32, 0                 ; Transparent tile
.macro glyph row0, row1, row2, row3, row4, row5, row6
    .byte 0,$FF,row0,$FF,row1,$FF,row2,$FF,row3,$FF,row4,$FF,row5,$FF,row6,$FF
    .res 16, 0
.endmacro
    glyph 0,0,0,0,0,0,0        ; Panel fill
    glyph 0,$20,$30,$38,$30,$20,0
    glyph $38,$44,$44,$7C,$44,$44,$44 ; A
    glyph $78,$44,$44,$78,$44,$44,$78 ; B
    glyph $38,$44,$40,$40,$40,$44,$38 ; C
    glyph $78,$44,$44,$44,$44,$44,$78 ; D
    glyph $7C,$40,$40,$78,$40,$40,$7C ; E
    glyph $40,$40,$40,$40,$40,$40,$7C ; L
    glyph $44,$6C,$54,$54,$44,$44,$44 ; M
    glyph $44,$64,$54,$4C,$44,$44,$44 ; N
    glyph $38,$44,$44,$44,$44,$44,$38 ; O
    glyph $78,$44,$44,$78,$40,$40,$40 ; P
    glyph $78,$44,$44,$78,$50,$48,$44 ; R
    glyph $3C,$40,$40,$38,$04,$04,$78 ; S
    glyph $7C,$10,$10,$10,$10,$10,$10 ; T
    glyph $44,$44,$44,$44,$44,$44,$38 ; U
    glyph $44,$44,$28,$10,$10,$10,$10 ; Y
menu_tiles_end:

.macro menu_label_row row_text
    .res 7 * 2, 0
    .word $3C01,$3C01,$3C01
    .repeat .strlen(row_text), letter
        .repeat 15, index
            .if .strat(row_text, letter) = .strat("ABCDELMNOPRSTUY", index)
                .word $3C03 + index
            .endif
        .endrepeat
        .if .strat(row_text, letter) = ' '
            .word $3C01
        .endif
    .endrepeat
    .repeat 15 - .strlen(row_text)
        .word $3C01
    .endrepeat
    .res 7 * 2, 0
.endmacro
menu_tilemap:
    .res 8 * 32 * 2, 0
    menu_label_row "SYSTEM"
    menu_label_row ""
    menu_label_row "PALETTE"
    menu_label_row ""
    menu_label_row "BORDER"
    menu_label_row ""
    menu_label_row "BUTTONS"
    menu_label_row ""
    menu_label_row "CLOSE"
    menu_label_row ""
    .res 14 * 32 * 2, 0
.assert * - menu_tilemap = MAP_SIZE, error, "menu tilemap has an invalid size"
