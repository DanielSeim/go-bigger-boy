; SPDX-License-Identifier: GPL-3.0-or-later
; Unsigned pitch * tuning / 1024. Send the low word of the result.
; The DSP uses only the low 14 bits when advancing the sample.
; A continuation can calculate a destination during live vibrato.
; Keep its pitch, excursion and phase at $62–$65 and $68 intact.
vendor_tuned_pitch:
    mov a, $60
    .byte $eb,$56,$cf          ; MOV Y,$56 / MUL YA
    .byte $dd                 ; MOV A,Y
    mov $66, a
    mov a, $60
    .byte $eb,$57,$cf
    .byte $da,$6b             ; MOVW $6b,YA
    clrc
    adc a, $66
    mov $6b, a
    bcc tuned_cross_product
    inc $6c
tuned_cross_product:
    mov a, $61
    .byte $eb,$56,$cf
    clrc
    adc a, $6b
    mov $6b, a
    .byte $dd
    adc a, $6c
    mov $6c, a
    mov a, #$00
    adc a, #$00
    mov $67, a
    mov a, $61
    .byte $eb,$57,$cf
    clrc
    adc a, $6c
    mov $6c, a
    .byte $dd
    adc a, $67
    mov $67, a
    mov a, $6b
    ; Shift the high three product bytes together, retaining their low word.
    .byte $4b,$67,$6b,$6c,$7c,$4b,$67,$6b,$6c,$7c ; LSR $67 / ROR $6c / ROR A twice
    mov $66, a
    mov a, $6c
    mov $67, a
    ret
