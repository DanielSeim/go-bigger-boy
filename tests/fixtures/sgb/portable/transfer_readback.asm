; SPDX-License-Identifier: GPL-3.0-or-later
; Test cartridge reporter. Run only after the timed transfer is complete.
.setcpu "65816"
.smart
.segment "CODE"
    sei
    rep #$10
    sep #$20
    stz $4200
    lda #$80
    sta $2100
    stz $212C
    stz $212D
    stz $2133
    stz $2121
    lda f:$7F2FFF
    cmp #$A6
    bne no_follow_up
    lda f:$7F3000
    cmp #$3C
    bne no_follow_up
    lda f:$7F2000
    beq accepted
    cmp #$76
    beq overwritten
    ldx #$7C00               ; Blue: unexpected transfer result.
    bra show
accepted:
    ldx #$03E0               ; Green: $00/A6/3C.
    bra show
overwritten:
    ldx #$001F               ; Red: $76/A6/3C.
    bra show
no_follow_up:
    ldx #$7C1F               ; Magenta: the follow-up markers are missing.
show:
    rep #$20
    txa
    sep #$20
    sta $2122
    xba
    sta $2122
    lda #$0F
    sta $2100
hold:
    bra hold
