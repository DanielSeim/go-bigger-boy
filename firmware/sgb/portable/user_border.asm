; SPDX-License-Identifier: GPL-3.0-or-later
; Original frame and color themes. The game retains ownership of its BG1 map,
; tile sets and palettes while a user frame is selected.
.segment "CODE"

attract_column = $05D6         ; Column of the moving border marks, $FF if hidden.
border_pattern = $05D7         ; Offset of the selected frame's tile data.

.if REGION = 2
ATTRACTION_IDLE_FRAMES = 7 * 60 * 50
.else
ATTRACTION_IDLE_FRAMES = 7 * 60 * 60
.endif

reset_user_border:
    stz attract_running
    stz attract_disabled
    stz attract_combo
    lda #$FF
    sta attract_column
.if SGB2
    lda #$80
    sta border_pattern
    stz default_border_theme
    ; Publishing the colors loads this index as a 16-bit word before
    ; masking the high byte. Initialize the adjacent byte for that read.
    stz default_border_theme+1
.else
    stz border_pattern
.endif
    ldx #0
    stx border_idle
    stx border_phase_clock
    stz user_border
    lda #1
    sta user_border_dirty
    stz classic_border_set
    stz game_border_base
    ldx #USER_BORDER_TILES
    stx VMADD
    ldx #user_border_tiles
    stx A1T
    ldx #user_border_tiles_end - user_border_tiles
    stx DAS
    stz A1B
    jsr copy_vram
    ldx #USER_BORDER_MAP
    stx VMADD
    ldx #user_border_map
    stx A1T
    ldx #MAP_SIZE
    stx DAS
    stz A1B
    jmp copy_vram

select_user_border:
    stz paint_visible
    stz menu_hide_border
    stz attract_running
    ldx #0
    stx border_idle
    lda menu_pad_edges+1
    and #1
    beq select_previous_border
    lda user_border
    inc a
    cmp #PLAIN_BORDER + 1
    bcc update_border_choice
    lda #0
    bra update_border_choice
select_previous_border:
    lda user_border
    bne previous_border
    lda #PLAIN_BORDER + 1
previous_border:
    dec a
update_border_choice:
    sta user_border
    lda #1
    sta user_border_dirty
    rts

receive_attraction:
    lda packet+1
    and #1
    sta attract_disabled
    beq attraction_command_done
    stz attract_running
    stz attract_combo
    lda #1
    sta user_border_dirty
attraction_command_done:
    rts

read_attraction_pad:
    ldx menu_last_pad
    beq check_attraction_allowed
    ldx #0
    stx border_idle
    lda attract_running
    beq check_attraction_allowed
    ; A completed manual chord leaves R held for part of the current
    ; input sample. Only a new edge should immediately dismiss it.
    ldx menu_pad_edges
    beq check_attraction_allowed
    stz attract_running
    lda #1
    sta user_border_dirty
check_attraction_allowed:
    lda menu_hide_border
    ora menu_open
    ora attract_disabled
    bne clear_attraction_combo
    lda user_border
    bne attraction_available
.if SGB2
    lda border_active          ; The shortcut only recolors the built-in frame.
    bne clear_attraction_combo
    bra read_attraction_combo
.else
    bra clear_attraction_combo
.endif
attraction_available:
    ldx menu_last_pad
    bne read_attraction_combo
    lda user_border
    cmp #PLAIN_BORDER
    beq attraction_command_done
    ldx border_idle
    inx
    cpx #ATTRACTION_IDLE_FRAMES + 1
    bcs attraction_command_done
    stx border_idle
    cpx #ATTRACTION_IDLE_FRAMES
    beq begin_attraction
    rts
read_attraction_combo:
    lda menu_pad_edges+1
    bne clear_attraction_combo
    lda menu_pad_edges
    and #$30
    beq attraction_command_done
    rep #$20
.a16
    lda attract_combo
    and #$00FF
    tax
    sep #$20
.a8
    lda menu_pad_edges
    and #$30
    cmp attraction_chord,x
    bne clear_attraction_combo
    inc attract_combo
    cpx #4
    beq begin_attraction
    rts
clear_attraction_combo:
    stz attract_combo
    rts
begin_attraction:
    stz attract_combo
    lda user_border
.if SGB2
    beq cycle_default_border
.endif
    cmp #PLAIN_BORDER
    bne animate_user_border
.if SGB2
    lda classic_border_set
    eor #1
    sta classic_border_set
    jmp play_attraction_chime
.endif
    rts
.if SGB2
cycle_default_border:
    lda default_border_theme
    clc
    adc #6
    cmp #default_border_colors_end - default_border_colors
    bcc set_default_border_theme
    lda #0
set_default_border_theme:
    sta default_border_theme
    lda #1
    sta user_border_dirty
    jmp play_attraction_chime
.endif
animate_user_border:
    ldx #0
    stx border_phase_clock
    lda #1
    sta attract_running
    sta user_border_dirty
play_attraction_chime:
    lda #$0C
play_firmware_cue:
    pha
    lda audio_state
    cmp #1
    bne firmware_cue_skipped
    lda audio_version
    cmp #$C4                   ; The resident driver can borrow one voice.
    bne firmware_cue_skipped
    pla
    sta APU1
    lda #5
    sta APU3
    jsr send_audio_command
    bcc attraction_chime_offline
attraction_chime_done:
    rts
attraction_chime_offline:
    jmp audio_offline
firmware_cue_skipped:
    pla
    rts

update_user_border:
    lda user_border
    bne update_selected_border
    lda border_active
    bne show_game_border_map
    bra show_builtin_border
update_selected_border:
    cmp #PLAIN_BORDER
    beq show_plain_border
show_builtin_border:
    lda #>USER_BORDER_MAP
    sta BG1SC
    jsr align_user_border
    lda #(MENU_TILES / $1000) << 4 | (USER_BORDER_TILES / $1000)
    sta BG12NBA
    lda attract_running
    beq idle_border_marks
    ldx border_phase_clock
    inx
    stx border_phase_clock
    txa
    and #$1F
    bne move_border_marks
    inc user_border_dirty
move_border_marks:
    txa
    lsr a
    lsr a
    lsr a
    and #31
    jsr update_border_marks
    bra select_color_theme
idle_border_marks:
    lda #$FF
    jsr update_border_marks
select_color_theme:
    lda user_border_dirty
    beq border_theme_unchanged
    jsr publish_border_pattern
    lda user_border
    bne publish_user_theme
    jmp publish_default_border_colors
publish_user_theme:
    jmp publish_user_border_colors
border_theme_unchanged:
    rts
show_plain_border:
    lda #>USER_BORDER_MAP
    sta BG1SC
    jsr align_user_border
    lda #(MENU_TILES / $1000) << 4 | (USER_BORDER_TILES / $1000)
    sta BG12NBA
    lda #$FF
    jsr update_border_marks
    lda user_border_dirty
    beq plain_border_done
    stz user_border_dirty
    lda #49
    sta CGADD
    .repeat 6
        stz CGDATA
    .endrepeat
plain_border_done:
    rts
show_game_border_map:
    stz user_border_dirty
    lda #>BORDER_MAP
    sta BG1SC
    stz BG1VOFS
    stz BG1VOFS
    lda game_border_base
    ora #(MENU_TILES / $1000) << 4
    sta BG12NBA
    rts
align_user_border:
    lda #$FF                  ; The owned borders align with the viewport.
    sta BG1VOFS
    sta BG1VOFS
    rts

; These two lanes are outside the Game Boy viewport. Only update their
; old and new cells when a mark moves, leaving the cartridge map intact.
update_border_marks:
    cmp attract_column
    beq border_marks_done
    pha
    lda attract_column
    bmi set_border_marks
    ldx #$0C01
    jsr write_border_marks
set_border_marks:
    pla
    sta attract_column
    bmi border_marks_done
    ldx #$0C03
write_border_marks:
    rep #$20
.a16
    and #31
    ora #USER_BORDER_MAP + 2 * 32
    sta VMADD
    stx VMDATA
    eor #31                    ; Travel in the opposite direction below.
    clc
    adc #(25 - 2) * 32
    sta VMADD
    stx VMDATA
    sep #$20
.a8
border_marks_done:
    rts

; The background tile uses the chosen motif while the accent positions
; only replace their own map entries. Selection changes upload one tile.
publish_border_pattern:
    lda user_border
    beq border_pattern_index
    dec a
border_pattern_index:
    .repeat 4
        asl a
    .endrepeat
.if SGB2
    ; Bit 7 selects the table after the eight classic patterns.
    pha
    lda classic_border_set
    bne classic_border_pattern
    pla
    ora #$80
    bra border_pattern_selected
classic_border_pattern:
    pla
border_pattern_selected:
.endif
    cmp border_pattern
    beq border_marks_done
    sta border_pattern
    rep #$20
.a16
    and #$00FF
    clc
    adc #user_border_patterns
    sta A1T
    sep #$20
.a8
    ldx #USER_BORDER_TILES + 16
    stx VMADD
    ldx #16
    stx DAS
    stz A1B
    jmp copy_vram

publish_default_border_colors:
    stz user_border_dirty
    lda #49                    ; Opaque colors independent of the game palettes.
    sta CGADD
.if SGB2
    rep #$20
    .a16
    lda default_border_theme
    and #$00FF
    tax
    sep #$20
    .a8
    .repeat 6, byte
        lda default_border_colors + byte,x
        sta CGDATA
    .endrepeat
.else
    ldx #0
default_border_color_byte:
    lda default_border_colors,x
    sta CGDATA
    inx
    cpx #6
    bne default_border_color_byte
.endif
    rts

publish_user_border_colors:
    stz user_border_dirty
    rep #$20
.a16
    lda user_border
    and #$00FF
    dec a
    tax
    lda attract_running
    and #$00FF
    beq user_border_theme_ready
    lda border_phase_clock
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    clc
    adc #1
    and #USER_BORDER_THEMES - 1
    tax
user_border_theme_ready:
.if SGB2
    lda classic_border_set
    and #$00FF
    bne classic_border_palette
    txa
    clc
    adc #USER_BORDER_THEMES
    bra user_border_palette_ready
classic_border_palette:
    txa
user_border_palette_ready:
.else
    txa
.endif
    asl a
    asl a
    asl a
    tax
    sep #$20
.a8
    lda #48                     ; BG1 palette 3, independent of game border 4–6.
    sta CGADD
    .repeat 8
        lda user_border_colors,x
        sta CGDATA
        inx
    .endrepeat
    rts

.segment "RODATA"
attraction_chord:
    .byte $20,$20,$20,$20,$10 ; L four times, R.
default_border_colors:
.if SGB2
    .word $6739,$4A52,$35AD
    ; Original color choices for the six positions in the retail shortcut.
    .word $627D,$3CB2,$2447
    .word $23BF,$1E92,$1607
    .word $4B90,$2689,$1924
    .word $7ED1,$5169,$2846
    .word $365F,$2533,$14A9
    .word $4E73,$35AD,$2108
.else
    .word $6B5A,$56B5,$3DEF
.endif
default_border_colors_end:
user_border_colors:
    .word 0,$52EA,$3585,$2142
    .word 0,$47BE,$2677,$1D08
    .word 0,$6F1F,$4DB7,$284C
    .word 0,$5FF1,$3B89,$1A04
    .word 0,$6EDE,$59B1,$4089
    .word 0,$631F,$40D5,$282C
    .word 0,$7BB7,$5ED0,$3D8C
    .word 0,$777B,$5651,$35EB
.if SGB2
    .word 0,$739F,$5089,$2804
    .word 0,$2FF6,$1E8F,$0D07
    .word 0,$6FEC,$49A4,$2526
    .word 0,$2BEF,$1589,$08C4
    .word 0,$737F,$6155,$346E
    .word 0,$3F3F,$19F6,$0D11
    .word 0,$6FFF,$56F8,$2D2D
    .word 0,$7BD6,$6650,$3C89
.endif
user_border_tiles:
    .res 32, 0
.if SGB2
    .byte $DD,$22,$BB,$44,$77,$88,$EE,$11,$DD,$22,$BB,$44,$77,$88,$EE,$11
.else
    .byte $AA,$55,$55,$AA,$AA,$55,$55,$AA,$AA,$55,$55,$AA,$AA,$55,$55,$AA
.endif
    .res 16, 0
    .repeat 8
        .byte $FF,$FF
    .endrepeat
    .res 16, 0
    ; Color 3 forms a diamond over the same alternating frame.
    .byte $BA,$5D,$7D,$BE,$FE,$7F,$FF,$FF
    .byte $FF,$FF,$7F,$FE,$BE,$7D,$5D,$BA
    .res 16, 0
user_border_tiles_end:
user_border_patterns:
    ; Independent repeated two-color patterns. The first is also the
    ; initial frame loaded by reset, before any choice is made.
    .byte $AA,$55,$55,$AA,$AA,$55,$55,$AA,$AA,$55,$55,$AA,$AA,$55,$55,$AA
    .byte $99,$66,$CC,$33,$66,$99,$33,$CC,$99,$66,$CC,$33,$66,$99,$33,$CC
    .byte $EE,$11,$BB,$44,$BB,$44,$EE,$11,$EE,$11,$BB,$44,$BB,$44,$EE,$11
    .byte $18,$E7,$3C,$C3,$66,$99,$C3,$3C,$C3,$3C,$66,$99,$3C,$C3,$18,$E7
    .byte $81,$7E,$42,$BD,$24,$DB,$18,$E7,$18,$E7,$24,$DB,$42,$BD,$81,$7E
    .byte $CC,$33,$CC,$33,$33,$CC,$33,$CC,$CC,$33,$CC,$33,$33,$CC,$33,$CC
    .byte $FF,$00,$81,$7E,$BD,$42,$A5,$5A,$A5,$5A,$BD,$42,$81,$7E,$FF,$00
    .byte $77,$88,$EE,$11,$DD,$22,$BB,$44,$77,$88,$EE,$11,$DD,$22,$BB,$44
.assert * - user_border_patterns = USER_BORDER_THEMES * 16, error, "user border pattern count"
.if SGB2
user_border_patterns_pocket:
    .byte $DD,$22,$BB,$44,$77,$88,$EE,$11,$DD,$22,$BB,$44,$77,$88,$EE,$11
    .byte $88,$77,$22,$DD,$88,$77,$22,$DD,$88,$77,$22,$DD,$88,$77,$22,$DD
    .byte $FF,$00,$00,$FF,$FF,$00,$FF,$00,$00,$FF,$00,$FF,$FF,$00,$00,$FF
    .byte $77,$88,$77,$88,$77,$88,$88,$77,$DD,$22,$DD,$22,$DD,$22,$22,$DD
    .byte $24,$DB,$66,$99,$E7,$18,$FF,$00,$FF,$00,$E7,$18,$66,$99,$24,$DB
    .byte $3C,$C3,$66,$99,$C3,$3C,$99,$66,$99,$66,$C3,$3C,$66,$99,$3C,$C3
    .byte $EB,$14,$D5,$2A,$AE,$51,$5D,$A2,$BA,$45,$75,$8A,$AB,$54,$D7,$28
    .byte $1E,$E1,$30,$CF,$60,$9F,$C3,$3C,$C3,$3C,$06,$F9,$0C,$F3,$78,$87
.assert * - user_border_patterns_pocket = USER_BORDER_THEMES * 16, error, "SGB2 border pattern count"
.endif
user_border_map:
    .repeat 32, row
        .repeat 32, col
            .if (row >= 5) && (row < 23) && (col >= 6) && (col < 26)
                .word 0
            .elseif (row >= 4) && (row <= 23) && (col >= 5) && (col <= 26)
                .word $0C02
            .else
                .word $0C01
            .endif
        .endrepeat
    .endrepeat
.assert * - user_border_map = MAP_SIZE, error, "user border map size"
