; SPDX-License-Identifier: GPL-3.0-or-later
; Original credits, reached through the retail shoulder sequence.
.segment "CODE"

reset_credits:
    stz credits_progress
    stz credits_active
    stz credits_map_pending
    rts

read_credits_sequence:
    lda menu_open
    ora menu_pad_edges+1
    bne reset_credits_sequence
    lda menu_pad_edges
    and #$30
    beq credits_input_done
    tay
    rep #$20
.a16
    lda credits_progress
    and #$00FF
    tax
    sep #$20
.a8
    tya
    cmp credits_sequence,x
    bne credits_wrong_edge
    inc credits_progress
    cpx #credits_sequence_end - credits_sequence - 1
    bne credits_input_done
    stz credits_progress
    ldx #0
    stx credits_ticks
    lda #1
    sta credits_active
    sta credits_map_pending
credits_input_done:
    rts
credits_wrong_edge:
    ; A stray R resets the sequence. A stray L can begin it again.
    stz credits_progress
    cmp #$20
    bne credits_input_done
    inc credits_progress
    rts
reset_credits_sequence:
    stz credits_progress
    rts

.segment "LATE_CODE"

publish_credits:
    lda credits_map_pending
    beq credits_scroll
    stz credits_map_pending
    ldx #CREDITS_MAP
    stx VMADD
    ldx #credits_tilemap
    stx A1T
    lda #1
    sta A1B
    ldx #MAP_SIZE
    stx DAS
    jsr copy_vram
    lda #>CREDITS_MAP
    sta BG2SC
    jsr restore_menu_colors
    ; Use black behind authored text. The game palette is republished
    ; after the final row scrolls offscreen.
credits_scroll:
    lda credits_ticks
    and #15
    bne credits_scroll_text
    lda credits_ticks
    lsr a
    lsr a
    lsr a
    lsr a
    rep #$20
.a16
    and #$000F
    tax
    sep #$20
.a8
    lda credits_pitches,x
    jsr play_firmware_cue
credits_scroll_text:
    stz CGADD
    stz CGDATA
    stz CGDATA
    lda #2
    sta TM
    rep #$20
.a16
    lda credits_ticks
    inc a
    sta credits_ticks
    cmp #4 * 264
    bcs close_credits
    lsr a
    lsr a
    sec
    sbc #18
    sep #$20
.a8
    sta BG2VOFS
    xba
    sta BG2VOFS
    xba
    rts
close_credits:
    sep #$20
.a8
    stz credits_active
    lda #$FF
    sta BG2VOFS
    sta BG2VOFS
    jmp mark_palette_dirty

.segment "RODATA"
credits_pitches:
    ; An authored two-bar motif for the independent credits roll.
    .byte $0C,$10,$12,$10,$0E,$12,$16,$12
    .byte $10,$13,$18,$13,$0E,$12,$10,$0C
credits_sequence:
    .byte $20,$20,$20,$10,$10,$10,$20,$20,$20
    .repeat 7
        .byte $10
    .endrepeat
credits_sequence_end:

.segment "CREDITS_DATA"
.macro credits_row content
    .res (32 - .strlen(content)) / 2 * 2, 0
    print_menu_text content
    .res (32 - .strlen(content) - (32 - .strlen(content)) / 2) * 2, 0
.endmacro
credits_tilemap:
    .res 26 * 64, 0
    credits_row "GO BIGGER BOY"
    .res 64, 0
    credits_row "SGB REPLACEMENT"
    .res 64, 0
    credits_row "OPEN SOURCE"
    credits_row "AND CONTRIBUTORS"
.assert * - credits_tilemap = MAP_SIZE, error, "credits map size"
.assert CREDITS_MAP + MAP_SIZE / 2 <= PAINT_MAP, error, "credits and drawing maps overlap"
