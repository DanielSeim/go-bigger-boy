; SPDX-License-Identifier: GPL-3.0-or-later
; Standard pad edges also allow the Hori speed sequence without a macro pad.
.segment "CODE"

reset_commander:
    stz commander_speed_progress
    stz commander_speed_deadline
    stz commander_fast_allowed
    lda #1
    sta commander_boot_pad
    rts

read_commander_speed:
    lda commander_boot_pad
    beq commander_speed_edges
    stz commander_boot_pad
    lda menu_last_pad+1
    and #$08
    sta commander_fast_allowed
commander_speed_edges:
    lda menu_open
    ora paint_active
    ora menu_last_pad+1
    bne commander_speed_reset
    lda menu_last_pad
    and #$F0                  ; Reject A, X, or both shoulders together.
    cmp #$30
    beq commander_speed_reset
    cmp #$40
    bcs commander_speed_reset
    lda commander_speed_deadline
    beq commander_speed_input
    dec commander_speed_deadline
    bne commander_speed_input
    stz commander_speed_progress
commander_speed_input:
    lda menu_pad_edges
    and #$30
    beq commander_speed_done
    lda commander_speed_progress
    rep #$20
.a16
    and #$00FF
    tax
    sep #$20
.a8
    lda menu_pad_edges
    and #$30
    cmp commander_speed_sequence,x
    bne commander_speed_restart
    inc commander_speed_progress
    lda #12                  ; Up to eleven intervening SNES pad samples.
    sta commander_speed_deadline
    cpx #5
    bne commander_speed_done
    jsr commander_speed_reset
    lda controller_divider
    rep #$20
.a16
    and #$00FF
    tax
    sep #$20
.a8
    lda commander_speed_cycle,x
    cmp #0
    bne commander_speed_apply
    lda commander_fast_allowed
    beq commander_speed_normal
    lda #0
    bra commander_speed_apply
commander_speed_normal:
    lda #1
commander_speed_apply:
    sta controller_divider
    jmp apply_controller_mode
commander_speed_restart:
    jsr commander_speed_reset
    lda menu_pad_edges
    and #$30
    cmp #$20
    bne commander_speed_done
    inc commander_speed_progress
    lda #12
    sta commander_speed_deadline
commander_speed_done:
    rts
commander_speed_reset:
    stz commander_speed_progress
    stz commander_speed_deadline
    rts

.segment "RODATA"
commander_speed_sequence: .byte $20,$10,$10,$20,$20,$10
commander_speed_cycle: .byte 1,3,0,2
