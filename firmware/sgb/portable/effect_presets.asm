; SPDX-License-Identifier: GPL-3.0-or-later
; Original presets for the effect codes above the diagnostic driver's 01..05.
; Records contain signed pitch offsets, sample numbers and gain levels in
; parallel arrays. The hardware command pitch and volume remain independent.
.org $0800
    mov a, $15
    cmp a, #$06
    bcc extended_a_done
    cmp a, #$31
    bcs extended_a_done
    mov x, a
    mov a, a_samples+x
    mov $f2, #$64
    mov $f3, a
    mov a, a_pitches+x
    clrc
    adc a, $21
    mov $f2, #$63
    mov $f3, a
    mov a, a_gains+x
    mov $14, a
    mov $f2, #$67
    mov $f3, a
extended_a_done:
    ret

.org $0880
    mov a, $18
    cmp a, #$06
    bcc extended_b_done
    cmp a, #$1a
    bcs extended_b_done
    mov x, a
    mov a, b_samples+x
    mov $f2, #$54
    mov $f3, a
    mov a, b_pitches+x
    clrc
    adc a, $22
    mov $f2, #$53
    mov $f3, a
    mov a, b_gains+x
    mov $f2, #$57
    mov $f3, a
extended_b_done:
    ret

.org $0900
a_samples:
    .byte $00,$00,$00,$00,$00,$00
    .byte $01,$02,$01,$00,$01,$03,$03,$03,$03,$02,$02,$00,$00,$02,$03,$03
    .byte $01,$01,$01,$03,$03,$02,$03,$01,$01,$02,$03,$02,$03,$01,$01,$03
    .byte $00,$02,$03,$03,$01,$01,$02,$03,$01,$03,$03
a_pitches:
    .byte $00,$00,$00,$00,$00,$00
    .byte $03,$07,$0A,$FC,$0A,$02,$FC,$FD,$FE,$04,$08,$FE,$FF,$03,$01,$02
    .byte $06,$0D,$14,$FE,$FD,$11,$17,$08,$05,$01,$00,$FD,$F9,$F9,$02,$01
    .byte $FF,$FC,$FD,$02,$04,$FE,$18,$FA,$1B,$F9,$1E
a_gains:
    .byte $00,$00,$00,$00,$00,$00
    .byte $30,$28,$34,$38,$40,$44,$28,$40,$58,$38,$40,$28,$30,$48,$48,$38
    .byte $30,$40,$28,$58,$48,$30,$28,$54,$34,$30,$48,$78,$64,$28,$30,$3C
    .byte $24,$30,$48,$40,$48,$54,$40,$70,$44,$64,$2C
b_samples:
    .byte $00,$00,$00,$00,$00,$00
    .byte $03,$03,$03,$03,$03,$01,$01,$03,$02,$02
    .byte $00,$03,$03,$01,$02,$01,$03,$02,$01,$00
b_pitches:
    .byte $00,$00,$00,$00,$00,$00
    .byte $FD,$FC,$09,$FA,$F9,$FE,$03,$FF,$08,$02
    .byte $13,$FE,$02,$0B,$10,$1A,$00,$07,$03,$16
b_gains:
    .byte $00,$00,$00,$00,$00,$00
    .byte $50,$68,$60,$78,$60,$40,$48,$50,$38,$44
    .byte $60,$50,$60,$54,$38,$50,$38,$50,$54,$60
