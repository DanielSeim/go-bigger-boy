; SPDX-License-Identifier: GPL-3.0-or-later
; Original settings panel, rendered as a Mode 1 BG2 overlay.
.segment "CODE"

reset_menu:
    stz menu_open
    stz menu_dirty
    stz menu_row
    stz menu_last_pad
    stz menu_last_pad+1
    stz menu_last_secondary
    stz menu_last_secondary+1
    stz menu_palette
    stz menu_hide_border
    stz menu_mapping
    stz icon_disable
    stz palette_priority
    jsr reset_palette_editor
    jsr reset_paint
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
    lda #2
    sta A1B
    jsr copy_vram
    jsr publish_menu_map
    jsr restore_menu_colors
    jmp draw_menu_cursor

restore_menu_colors:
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
    rts

publish_menu_map:
    ldx #menu_tilemap
publish_panel_map:
    lda #0
publish_editor_panel:
    sta A1B
    stx A1T
    ldx #MENU_MAP
    stx VMADD
    ldx #MAP_SIZE
    stx DAS
    jmp copy_vram

read_menu_pad:
    rep #$20
.a16
    lda JOY1
    tax
    eor menu_last_pad
    and JOY1
    sta menu_pad_edges
    stx menu_last_pad
    lda JOY2
    tax
    eor menu_last_secondary
    and JOY2
    sta menu_secondary_edges
    stx menu_last_secondary
    sep #$20
.a8
    lda credits_active
    beq menu_attraction
    rts
menu_attraction:
    jsr read_commander_speed
    lda startup_visible
    bne menu_startup_wait
    jsr read_credits_sequence
    jsr read_attraction_pad
    jsr sample_menu_mouse
    lda menu_open
    cmp #MENU_MOUSE
    beq read_mouse_panel
    cmp #MENU_PORT2
    bne check_mouse_chord
    ldx menu_secondary_edges
    stx menu_pad_edges
    ldx menu_last_secondary
    bra check_menu_chord
menu_startup_wait:
    rts
check_mouse_chord:
    ldx menu_last_pad
    lda mouse_buttons
    cmp #$C0
    bne check_menu_chord
    lda mouse_edges
    beq check_menu_chord
    lda menu_open
    bne handle_menu_chord
    lda #MENU_MOUSE
    sta menu_open
    jmp play_menu_open_cue
read_mouse_panel:
    lda mouse_connected
    beq handle_menu_chord       ; Unplugging the owner closes its panel.
    lda mouse_buttons
    cmp #$C0
    bne mouse_panel_input
    lda mouse_edges
    bne handle_menu_chord
mouse_panel_input:
    ldx #0
    stx menu_pad_edges         ; Port 1's buttons belong to the game.
    bra open_menu_input
check_menu_chord:
    rep #$20
.a16
    lda menu_pad_edges
    and #$0030
    beq menu_no_chord
    txa
    and #$0030
    cmp #$0030
    bne menu_no_chord
    sep #$20
.a8
handle_menu_chord:
    lda paint_active
    beq check_palette_close_chord
    jsr close_paint
    jmp play_menu_close_cue
check_palette_close_chord:
    lda palette_editor
    beq toggle_menu
    jsr close_palette_editor
    jmp close_menu
toggle_menu:
    lda menu_open
    beq open_primary_menu
    jmp close_menu
open_primary_menu:
    lda #MENU_PORT1
    sta menu_open
play_menu_open_cue:
    lda #$11
    jmp play_firmware_cue
.a16
menu_no_chord:
    sep #$20
.a8
    lda menu_open
    bne open_menu_input
    rep #$20
.a16
    ; A standard port-2 pad can open its own panel. Ignore a mouse
    ; signature or other devices and require a new shoulder edge.
    lda menu_last_secondary
    and #$003F
    cmp #$0030
    bne menu_gameplay_input
    lda menu_secondary_edges
    and #$0030
    beq menu_gameplay_input
    sep #$20
.a8
    lda #MENU_PORT2
    sta menu_open
    bra play_menu_open_cue
.a16
menu_gameplay_input:
    sep #$20
.a8
    lda menu_pad_edges
    and #$40                  ; X toggles the user palette.
    bne toggle_palette_from_game
    rts
toggle_palette_from_game:
    jmp toggle_unmasked_palette
open_menu_input:
    jsr merge_mouse_menu_input
    lda paint_active
    beq check_palette_input
    jsr read_paint
    lda menu_open
    beq paint_menu_closed
    rts
paint_menu_closed:
    jmp play_menu_close_cue
check_palette_input:
    lda palette_editor
    beq read_settings_input
    jmp read_palette_editor
read_settings_input:
    lda menu_pad_edges+1
    and #$80                  ; B closes the panel.
    beq :+
    jmp close_menu
:
    lda menu_open
    cmp #MENU_MOUSE
    bne settings_direction
    lda menu_row
    cmp #1
    bne settings_direction
    lda mouse_edges
    bpl settings_direction
    lda mouse_motion
    bit #$08
    beq settings_direction
    jmp open_pixel_paint
settings_direction:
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
    lda menu_row
    cmp #1
    bne check_palette_menu_row
    lda menu_pad_edges+1
    and #$40                    ; Y opens the drawing surface.
    beq check_border_direction
    jmp open_paint
check_border_direction:
    lda menu_pad_edges+1
    and #3
    beq check_drawing_visibility
    jmp select_user_border
check_drawing_visibility:
    lda menu_pad_edges
    and #$40                    ; X selects the saved drawing without opening the editor.
    beq standard_menu_select
    lda paint_visible
    eor #1
    sta paint_visible
    rts
check_palette_menu_row:
    cmp #0
    bne standard_menu_select
    lda menu_pad_edges+1
    and #$40                  ; Y opens the custom palette editor.
    beq palette_step_back
    jmp open_palette_editor
palette_step_back:
    lda menu_pad_edges+1
    and #$10                    ; Start advances one group of eight presets.
    bne advance_palette_group
    lda menu_pad_edges+1
    and #2
    bne previous_user_palette
standard_menu_select:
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
play_menu_close_cue:
    lda #$09
    jmp play_firmware_cue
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
    cmp #CUSTOM_PALETTE_ID + 1
    bcc remember_menu_palette
    lda #0
    bra remember_menu_palette
previous_user_palette:
    lda icon_disable
    and #1
    bne menu_input_done
    lda menu_palette
    bne decrement_palette
    lda #CUSTOM_PALETTE_ID + 1
decrement_palette:
    dec a
    bra remember_menu_palette
advance_palette_group:
    lda icon_disable
    and #1
    bne menu_input_done
    lda menu_palette
    beq select_first_palette_group
    cmp #CUSTOM_PALETTE_ID
    beq select_first_palette_group
    dec a
    clc
    adc #8
    and #31
    inc a
    bra remember_menu_palette
select_first_palette_group:
    lda #1
remember_menu_palette:
    sta menu_palette
    beq mark_palette_dirty
    sta menu_last_palette
    bra mark_palette_dirty
.segment "LATE_CODE"
toggle_unmasked_palette:
    lda mask_mode
    beq toggle_user_palette
toggle_palette_done:
    rts
toggle_user_palette:
    lda icon_disable
    and #1
    bne toggle_palette_done
    lda menu_palette
    beq restore_user_palette
    stz menu_palette
    jmp mark_palette_dirty
restore_user_palette:
    lda menu_last_palette
    sta menu_palette
    jmp mark_palette_dirty
.segment "CODE"

game_palette_changed:
    lda mask_mode
    beq game_palette_visible
    lda #1
    sta masked_game_palette_pending
    rts
game_palette_visible:
    stz masked_game_palette_pending
    lda palette_editor
    bne mark_palette_dirty
    lda palette_priority
    beq mark_palette_dirty
    stz menu_palette
mark_palette_dirty:
    lda #1
    sta palette_dirty
    rts

.segment "LATE_CODE"
disable_menu_icons:
    ; A lock prevents new user selections and leaves the active color
    ; source intact. Dismiss an editor already open on the other pad.
    sta icon_disable
    and #1
    beq menu_icons_done
    lda palette_editor
    beq menu_icons_done
    jmp close_palette_editor
menu_icons_done:
    rts
.segment "CODE"

apply_user_palette:
    cmp #CUSTOM_PALETTE_ID
    bne apply_preset_palette
    jmp apply_custom_palette
apply_preset_palette:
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
        .if .defined(LOCAL_PALETTE_PASSWORD_OVERRIDES)
            lda f:$020000+user_palettes,x
        .else
            lda user_palettes,x
        .endif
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

; Optional decimal overrides need room for their search code in bank zero.
.if .defined(LOCAL_PALETTE_PASSWORD_OVERRIDES)
.segment "CHART_DATA"
.else
.segment "RODATA"
.endif
user_palettes:
.if .defined(LOCAL_PALETTE_PRESETS)
    .incbin "palette-presets.bin"
.else
    .word $7FFF,$03FF,$03E0,$001F
    .word $7FFF,$7FE0,$7C1F,$7C00
    .word $03FF,$7FFF,$4210,$0000
    .word $7FFF,$6B5A,$35AD,$0421
    .word $7FFE,$67B7,$3ECB,$0903
    .word $7BFF,$4F5F,$2D5A,$1C89
    .word $7FFF,$7F13,$614A,$2803
    .word $77DD,$4F13,$326B,$10C4
    .word $7BDE,$5AD5,$354B,$1803
    .word $77FF,$5EFF,$7CB3,$3C0C
    .word $7FDD,$7AF4,$7518,$4009
    .word $7FBE,$6F31,$396E,$21A8
    .word $6BFE,$46F7,$2D89,$18C3
    .word $7BFF,$5E9B,$3C8D,$1806
    .word $7FFF,$7E4B,$3945,$2124
    .word $7BFE,$6FF0,$2A4B,$090B
    .word $7BDD,$71DE,$4CD5,$2868
    .word $7FFF,$5FF8,$31D7,$1CAE
    .word $7FFF,$53DB,$32D0,$1208
    .word $73FF,$571B,$2CEC,$1C45
    .word $7FBB,$6AB5,$49D4,$202B
    .word $7FFB,$6FB0,$56C9,$29C6
    .word $7FFF,$7DD7,$6514,$40CE
    .word $73FF,$575D,$1514,$0829
    .word $7FFE,$7EB1,$4533,$2CB1
    .word $7FBD,$7EDD,$5D76,$2C89
    .word $73FF,$5F31,$3A89,$1203
    .word $7FBC,$7A52,$6570,$3865
    .word $7FFE,$5359,$25B2,$082C
    .word $7FFF,$79F6,$44CE,$2487
    .word $7FFF,$46F7,$1134,$0841
    .word $7FFB,$6FD6,$4D0A,$2883
.endif
.assert * - user_palettes = USER_PALETTE_COUNT * 8, error, "preset table size"
.segment "RODATA"
menu_cursor_addresses:
    .repeat 4, item
        .word MENU_MAP + (10 + 2 * item) * 32 + 8
    .endrepeat
.segment "CHART_DATA"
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
    glyph $3C,$40,$40,$4C,$44,$44,$38 ; G
    glyph $44,$44,$44,$44,$54,$6C,$44 ; W
    glyph 0,$10,$10,$7C,$10,$10,0    ; +
    glyph 0,0,0,$7C,0,0,0           ; -
    glyph $44,$44,$28,$10,$28,$44,$44 ; X
    .repeat 4, color
        .repeat 8
            .byte $FF * (color & 1), $FF * (color >> 1)
        .endrepeat
        .repeat 8
            .byte $FF,0          ; Palette 7 colors 4 through 7
        .endrepeat
    .endrepeat
    glyph $10,$10,$10,$10,$10,$10,$10 ; I
paint_tiles:
.macro solid_menu_tiles count, first_color
    .repeat count, color
        .repeat 8
            .byte $FF * ((color + first_color) & 1), $FF * (((color + first_color) >> 1) & 1)
        .endrepeat
        .repeat 8
            .byte $FF * (((color + first_color) >> 2) & 1), $FF * (((color + first_color) >> 3) & 1)
        .endrepeat
    .endrepeat
.endmacro
    solid_menu_tiles 12,1
    .repeat 2
        .byte $FF,$FF,$81,$81,$81,$81,$81,$81,$81,$81,$81,$81,$81,$81,$FF,$FF
    .endrepeat
hex_glyphs:
    glyph $38,$44,$4C,$54,$64,$44,$38 ; 0
    glyph $10,$30,$10,$10,$10,$10,$38 ; 1
    glyph $38,$44,$04,$08,$10,$20,$7C ; 2
    glyph $78,$04,$04,$38,$04,$04,$78 ; 3
    glyph $08,$18,$28,$48,$7C,$08,$08 ; 4
    glyph $7C,$40,$40,$78,$04,$04,$78 ; 5
    glyph $38,$40,$40,$78,$44,$44,$38 ; 6
    glyph $7C,$04,$08,$10,$20,$20,$20 ; 7
    glyph $38,$44,$44,$38,$44,$44,$38 ; 8
    glyph $38,$44,$44,$3C,$04,$04,$38 ; 9
    glyph $7C,$40,$40,$78,$40,$40,$40 ; F
chart_extra_tiles:
    solid_menu_tiles 2,13
menu_tiles_end:

.segment "RODATA"
.macro print_menu_text row_text
    .repeat .strlen(row_text), letter
        .repeat .strlen("ABCDELMNOPRSTUYGW+-X"), index
            .if .strat(row_text, letter) = .strat("ABCDELMNOPRSTUYGW+-X", index)
                .word $3C03 + index
            .endif
        .endrepeat
        .if .strat(row_text, letter) = 'I'
            .word $3C1B
        .endif
        .if .strat(row_text, letter) = ' '
            .word $3C01
        .endif
    .endrepeat
.endmacro
.macro menu_label_row row_text
    .res 7 * 2, 0
    .word $3C01,$3C01,$3C01
    print_menu_text row_text
    .repeat 15 - .strlen(row_text)
        .word $3C01
    .endrepeat
    .res 7 * 2, 0
.endmacro
menu_tilemap:
    .res 8 * 32 * 2, 0
    menu_label_row "SYSTEM"
    menu_label_row "START PAL SET"
    menu_label_row "PALETTE"
    menu_label_row ""
    menu_label_row "BORDER X Y DRAW"
    menu_label_row ""
    menu_label_row "BUTTONS"
    menu_label_row ""
    menu_label_row "CLOSE"
    menu_label_row ""
    .res 14 * 32 * 2, 0
.assert * - menu_tilemap = MAP_SIZE, error, "menu tilemap has an invalid size"
