; SPDX-License-Identifier: GPL-3.0-or-later
; Test the packet registers from WRAM with the firmware poller paused.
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
    lda #$0F
    sta $2100

; Acknowledge the isolated marker, then allow both later packets to finish.
wait_marker:
    lda $6002
    and #1
    beq wait_marker
    lda $7000
    cmp #$79
    bne fail
    lda $7005
    cmp #$46
    bne fail
    ldy #3
wait_display:
    bit $4212
    bmi wait_display
wait_blank:
    bit $4212
    bpl wait_blank
    dey
    bne wait_display
    lda $6002
    and #1
    beq fail
    lda $6002
    and #1
    beq fail
    lda $7005
    cmp #$B2
    bne fail
    lda $6002
    and #1
    beq fail
    lda $7000
    cmp #$79
    bne fail
    lda $6002
    and #1
    bne fail
    lda $7005
    cmp #$B2
    bne fail
    ldx #$03E0
    bra result
fail:
    ldx #$001F
result:
    stz $2121
    txa
    sta $2122
    rep #$20
    xba
    sep #$20
    sta $2122
hold:
    bra hold
