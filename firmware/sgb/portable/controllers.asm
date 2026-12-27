; SPDX-License-Identifier: GPL-3.0-or-later
.segment "CODE"

; Once DMA leaves time for controllers, sample their latch in late VBlank.
; The S-PPU vertical counter distinguishes pre-latch from post-latch VBlank.
wait_pad_read:
    lda HVBJOY
    bpl pad_sample_missed
    and #1
    bne wait_pad_latch
    ; Read the latched vertical counter to distinguish early and late VBlank.
    lda SLHV
    lda STAT78
    lda OPVCT
    tax
    lda OPVCT
    lsr a                     ; Ninth bit of the non-overscan scanline counter
    bcs pad_sample_ready
    cpx #229                  ; Auto-read completed by line 229.
    bcs pad_sample_ready
wait_pad_start:
    lda HVBJOY
    bpl pad_sample_missed
    and #1
    beq wait_pad_start
wait_pad_latch:
    lda HVBJOY
    and #1
    bne wait_pad_latch
pad_sample_ready:
    sec
    rts
pad_sample_missed:
    clc
    rts

reset_controllers:
    stz controller_mode
    lda #1
    sta controller_divider
    jsr reset_mouse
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
    cmp #2
    bne store_controller_mode
    inc a                     ; The original programs also select four for 2.
store_controller_mode:
    asl a
    asl a
    asl a
    asl a
    sta controller_mode
apply_controller_mode:
    lda controller_mode
    ora controller_divider
    ora #$80
    sta ICD_RUN
    rts

forward_pads:
    lda menu_open
    cmp #MENU_PORT1
    beq mute_menu_pad
    ldx JOY1
    jsr translate_pad
    bra write_primary_pad
mute_menu_pad:
    lda #$FF
write_primary_pad:
    sta PAD1
    lda controller_mode
    beq pads_done
    lda menu_open
    cmp #MENU_PORT2
    beq release_second_pad
    lda mouse_connected
    bne release_second_pad
    ldx JOY2
    jsr translate_pad
    bra write_second_pad
release_second_pad:
    lda #$FF
write_second_pad:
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
    lda pad_buttons           ; SNES A remains a GB A input in both layouts.
    and #$80
    lsr a
    lsr a
    lsr a
    ora pad
    sta pad
    lda pad_buttons+1         ; SNES Y remains a GB B input in both layouts.
    and #$40
    lsr a
    ora pad
    sta pad
    lda menu_mapping
    bne alternate_b_action
    lda pad_buttons+1         ; Type A maps SNES B to GB B.
    and #$80
    lsr a
    lsr a
    bra translated_actions
alternate_b_action:
    lda pad_buttons+1         ; Type B maps SNES B to GB A.
    and #$80
    lsr a
    lsr a
    lsr a
translated_actions:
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
