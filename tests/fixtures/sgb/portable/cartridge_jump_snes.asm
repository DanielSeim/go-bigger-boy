; SPDX-License-Identifier: GPL-3.0-or-later
; Standalone JUMP client. Observe the return through a subsequent PAL01.
.setcpu "65816"
.smart

MARKER = $7F2040
NEAR_RETURN = $001840

.segment "CODE"
    sep #$20
    .if CHECK_NULL_NMI
    sei
    ; Deliberately enter NMI with a nonzero data bank and a 16-bit A.
    ; The zero pointer must stay zero and the handler must preserve A.
    lda #$81
    sta $4200
    lda #$7F
    pha
    plb
    rep #$20
    lda #$3CA5
    wai
    cmp #$3CA5
    bne return
    lda f:$7E00BB
    ora f:$7E00BC
    bne return
    sep #$20
    lda #$01
    sta f:$004200
    .endif
    lda #$A7
    sta f:MARKER
    ; Deliberately leave the accumulator 16-bit. The host owns the
    ; saved status and must restore it with either return convention.
    rep #$20
return:
    .if LONG_RETURN
    rtl
    .else
    jml NEAR_RETURN
    .endif

.segment "HOOK"
.a8
    ; Reject PAL01 until the uploaded JUMP target has executed. All
    ; other packets go through, including the packets that install us.
    lda $02C2
    bne accept
    lda f:MARKER
    cmp #$A7
    beq accept
    pla
    pla
accept:
    rts
