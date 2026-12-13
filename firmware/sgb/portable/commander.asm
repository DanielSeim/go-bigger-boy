; SPDX-License-Identifier: GPL-3.0-or-later
; Standard pad edges allow both Hori sequences without a macro pad.
.segment "CODE"

reset_commander:
    stz commander_speed_progress
    stz commander_speed_deadline
    stz commander_fast_allowed
    stz commander_mute
    stz commander_mute_sequence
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
    bcc commander_check_deadline
commander_speed_reset:
    stz commander_speed_progress
    stz commander_speed_deadline
    rts
commander_check_deadline:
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
    bne commander_check_sequence
    lda menu_pad_edges
    and #$10
    sta commander_mute_sequence
    lda #0
commander_check_sequence:
    rep #$20
.a16
    and #$00FF
    tax
    sep #$20
.a8
    ; A Right-start sequence is the Left-start sequence with L/R exchanged.
    lda commander_mute_sequence
    beq commander_expect_speed
    lda commander_mute_buttons,x
    bra commander_check_edge
commander_expect_speed:
    lda commander_speed_sequence,x
commander_check_edge:
    eor menu_pad_edges
    and #$30
    bne commander_speed_restart
    inc commander_speed_progress
    lda #12                  ; Up to eleven intervening SNES pad samples.
    sta commander_speed_deadline
    cpx #5
    bne commander_speed_done
    lda commander_mute_sequence
    bne commander_toggle_mute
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
    and #$10
    sta commander_mute_sequence
    inc commander_speed_progress
    lda #12
    sta commander_speed_deadline
commander_speed_done:
    rts
commander_toggle_mute:
    jsr commander_speed_reset
    lda commander_mute
    eor #$40
    sta commander_mute
    jmp send_commander_mute

.segment "RODATA"
commander_speed_sequence: .byte $20,$10,$10,$20,$20,$10
commander_mute_buttons: .byte $10,$20,$20,$10,$10,$20
commander_speed_cycle: .byte 1,3,0,2
