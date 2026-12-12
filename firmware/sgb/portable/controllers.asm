; SPDX-License-Identifier: GPL-3.0-or-later
.segment "CODE"

reset_controllers:
    stz controller_mode
    lda #$FF
    sta WRIO
    sta PAD1
    sta PAD1+1
    sta PAD1+2
    sta PAD1+3
    rts

receive_controller_mode:
    lda packet+1
    and #3
    cmp #2                    ; Reserved controller count
    beq controller_mode_done
    asl a
    asl a
    asl a
    asl a
    sta controller_mode
    ora #$81                  ; Preserve run and normal GB clock divider
    sta ICD_RUN
controller_mode_done:
    rts

forward_pads:
    ldx JOY1
    jsr translate_pad
    sta PAD1
    lda controller_mode
    beq pads_done
    ldx JOY2
    jsr translate_pad
    sta PAD1+1
    lda controller_mode
    cmp #$30
    bne pads_done

    ; While latch is high, a multitap presents a signature on D1.
    lda #1
    sta JOYSER0
    lda JOYSER1
    and #2
    sta multitap_present
    stz JOYSER0
    lda multitap_present
    beq release_extra_pads
    ldx JOY4                  ; Autoread sampled port 2, data line 1.
    jsr translate_pad
    sta PAD1+2

    ; Fresh latch above captured both tap banks. Select the second bank,
    ; read its first pad on D0, then restore the normal autoread selection.
    lda #$7F
    sta WRIO
    stz fourth_pad
    stz fourth_pad+1
    ldx #16
read_fourth_pad:
    lda JOYSER1
    lsr a
    rol fourth_pad
    rol fourth_pad+1
    dex
    bne read_fourth_pad
    lda #$FF
    sta WRIO
    ldx fourth_pad
    jsr translate_pad
    sta PAD1+3
    rts
release_extra_pads:
    lda #$FF
    sta PAD1+2
    sta PAD1+3
pads_done:
    rts

; X contains a standard SNES autoread word. Return an active-low ICD2 byte.
translate_pad:
    stx pad_buttons
    lda pad_buttons
    and #$0F                  ; Standard controller signature
    bne disconnected_pad
    lda pad_buttons+1
    and #$0F
    rep #$20
.a16
    and #$00FF
    tax
    sep #$20
.a8
    lda directions,x
    sta pad
    lda pad_buttons+1
    and #$20
    asl a
    ora pad
    sta pad
    lda pad_buttons+1
    and #$10
    asl a
    asl a
    asl a
    ora pad
    sta pad
    lda pad_buttons+1
    and #$80
    lsr a
    lsr a
    ora pad
    sta pad
    lda pad_buttons
    and #$80
    lsr a
    lsr a
    lsr a
    ora pad
    eor #$FF
    rts
disconnected_pad:
    lda #$FF
    rts

.segment "RODATA"
directions:
    .byte $00,$01,$02,$03,$08,$09,$0A,$0B
    .byte $04,$05,$06,$07,$0C,$0D,$0E,$0F
