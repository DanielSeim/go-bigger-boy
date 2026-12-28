; SPDX-License-Identifier: GPL-3.0-or-later
; Unsigned pitch * tuning / 1024. Send the low word of the result.
; The DSP uses only the low 14 bits when advancing the sample.
vendor_tuned_pitch:
    mov a, $60
    .byte $eb,$56,$cf          ; MOV Y,$56 / MUL YA
    .byte $dd                 ; MOV A,Y
    mov $62, a
    mov a, $60
    .byte $eb,$57,$cf
    .byte $da,$63             ; MOVW $63,YA
    clrc
    adc a, $62
    mov $63, a
    bcc tuned_cross_product
    inc $64
tuned_cross_product:
    mov a, $61
    .byte $eb,$56,$cf
    clrc
    adc a, $63
    mov $63, a
    .byte $dd
    adc a, $64
    mov $64, a
    mov a, #$00
    adc a, #$00
    mov $65, a
    mov a, $61
    .byte $eb,$57,$cf
    clrc
    adc a, $64
    mov $64, a
    .byte $dd
    adc a, $65
    mov $65, a
    mov a, $63
    ; Shift the high three product bytes together, retaining their low word.
    .byte $4b,$65,$6b,$64,$7c,$4b,$65,$6b,$64,$7c ; LSR $65 / ROR $64 / ROR A twice
    mov $66, a
    mov a, $64
    mov $67, a
    ret
