; SPDX-License-Identifier: GPL-3.0-or-later
; Standalone caller for the public cartridge-side SGB entry points.
.setcpu "65816"
.smart

STAGE = $1828
BUFFER = $182A                  ; Observed source pointer, then failed offset/value.
POSITION = $182C
OBSERVED = $182E
CAPTURE = $C58D + ENTRY_ALIAS * 3
POLL = $BBED + ENTRY_ALIAS * 3

.segment "CODE"
    sep #$20
    rep #$10
    lda #$11
    sta STAGE
    lda #$5B
    sta f:$7F0000

.if LCD_DISABLED
    ; A nonzero staging image distinguishes clearing from silent failure.
    ldx $0284
    stx BUFFER
    cpx #$F001
    bcs finish
    ldy #$0800
    rep #$20
    lda #$5AA5
seed:
    sta f:$7E0000,x
    inx
    inx
    dey
    bne seed
    sep #$20
.endif
    jsr CAPTURE
    sep #$20
    rep #$10
    lda #$22
    sta STAGE
    ldx $0284
    stx BUFFER
    cpx #$F001
    bcs finish
    ldy #0
    rep #$20
read_word:
    lda f:$7E0000,x
    sta OBSERVED
    sty POSITION
.if LCD_DISABLED
    cmp #0
.else
    tya
    eor #$A69C
    cmp OBSERVED
.endif
    bne invalid_word
    inx
    inx
    iny
    iny
    cpy #$1000
    bne read_word
    sep #$20
    lda #$33
    sta STAGE
    lda f:$7F0000
    cmp #$5B
    bne finish
.if !LCD_DISABLED
    lda #$44
    sta STAGE
    ldx #0
    stx POSITION
poll_packet:
    jsr POLL
    sep #$20
    rep #$10
    lda $02C2
    cmp #$19                    ; PAL_PRI, sent by the GB *after* JUMP.
    bne next_poll
    lda $0600
    cmp #$C9
    bne finish
    lda $060F
    cmp #$48
    bne finish
    bra complete
next_poll:
    rep #$20
    inc POSITION
    sep #$20
    bne poll_packet
    bra finish
.endif
complete:
    lda #$A7
    sta STAGE
    bra finish
invalid_word:
    sep #$20
finish:
    ; Communicate the completed check on the SNES, even with the GB LCD off.
    lda #$80
    sta $2100
    stz $212C
    stz $212D
    stz $2130
    stz $2131
    stz $2121
    lda STAGE
    cmp #$A7
    bne red
    lda #$E0
    sta $2122
    lda #$03
    bra color_high
red:
    lda #$1F
    sta $2122
    lda #0
color_high:
    sta $2122
    lda #$0F
    sta $2100
wait:
    bra wait
