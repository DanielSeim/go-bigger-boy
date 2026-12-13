; SPDX-License-Identifier: GPL-3.0-or-later
; DSP routing measured through retail SOUND packets. The sounds programmed
; on these voices use the replacement's existing independently authored BRR.
vendor_replace_a:
    .byte $2d                ; PUSH A
    mov a, $85
    or a, $88
    mov $88, a
    .byte $ae
    mov $85, a
    bra vendor_add_effect_mask
vendor_replace_b:
    .byte $2d
    mov a, $C8
    or a, $88
    mov $88, a
    .byte $ae
    mov $C8, a
vendor_add_effect_mask:
    mov $CB, a
    .byte $48,$FF             ; Release old voices which the new effect drops.
    and a, $88
    mov $88, a
    mov a, $CB
    or a, $87
    mov $87, a
    ret

vendor_setup_effect_voices:
    mov $C9, a
    mov $CA, #$00
vendor_setup_effect_voice:
    mov a, $C9
    lsr a
    mov $C9, a
    bcc vendor_setup_effect_next
    mov a, $CA
    mov $f2, a
    mov a, $C7
    ; Spread identical authored waveforms across the group's voices
    ; without multiplying the peak volume by the number of layers.
    mov x, $C9
    cmp x, #$00
    beq vendor_effect_level
    lsr a
vendor_effect_level:
    mov $f3, a
    inc $f2
    mov $f3, a
    inc $f2
    mov $f3, #$00
    inc $f2
    mov a, $C5
    mov $f3, a
    inc $f2
    mov a, $C4
    mov $f3, a
    inc $f2
    mov $f3, #$00           ; Use direct GAIN, including after score ADSR.
    inc $f2
    inc $f2
    mov a, $C6
    mov $f3, a
vendor_setup_effect_next:
    mov a, $CA
    clrc
    adc a, #$10
    mov $CA, a
    mov a, $C9
    bne vendor_setup_effect_voice
    ret

vendor_effect_gain_all:
    mov $C9, a
    mov $CA, #$07
vendor_effect_gain_voice:
    mov a, $C9
    lsr a
    mov $C9, a
    bcc vendor_effect_gain_next
    mov a, $CA
    mov $f2, a
    mov a, $C6
    mov $f3, a
vendor_effect_gain_next:
    mov a, $CA
    clrc
    adc a, #$10
    mov $CA, a
    mov a, $C9
    bne vendor_effect_gain_voice
    ret

vendor_effect_a_masks:
    .byte $00,$C0,$C0,$80,$C0,$C0,$C0,$C0,$C0,$80,$C0,$C0,$C0,$C0,$C0,$80
    .byte $C0,$C0,$C0,$C0,$C0,$C0,$80,$80,$80,$80,$80,$C0,$C0,$C0,$C0,$80
    .byte $80,$80,$C0,$C0,$C0,$C0,$C0,$C0,$C0,$C0,$C0,$C0,$C0,$80,$C0,$C0
    .byte $C0

vendor_effect_b_masks:
    .byte $00,$20,$30,$33,$30,$20,$32,$33,$30,$30,$30,$20,$30,$30,$20,$20
    .byte $20,$20,$20,$20,$20,$20,$20,$33,$20,$20
