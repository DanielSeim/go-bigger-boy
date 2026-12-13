; SPDX-License-Identifier: GPL-3.0-or-later
resident_amplifier_mute:
    mov $f2, #$6C
    mov a, $f3
    and a, #$BF
    mov $87, a
    mov a, $f5
    and a, #$40
    or a, $87
    mov $f3, a
    mov a, $10
    mov $f4, a
    jmp poll

; The resident command decoder shares the portable effect voice allocator.
; $13 holds SOUND attributes. $15/$18 hold the most recent A/B requests.
resident_effects:
    mov $87, #$00             ; KON mask
    mov $88, #$00             ; KOF mask
    mov a, $13
    and a, #$0C
    cmp a, #$0C
    bne resident_unmute
    mov $17, #$00
    bra resident_request_a
resident_unmute:
    mov $17, #$60
resident_request_a:
    mov a, $F5
    beq resident_repeat_a
    bmi resident_stop_a
    mov $15, a
resident_repeat_a:
    mov a, $15
    beq resident_request_b
    mov x, a
    mov a, vendor_effect_a_masks+x
    call vendor_replace_a
    mov a, $13
    and a, #$03
    mov x, a
    mov a, $D0+x
    mov $21, a
    mov $26, a
    mov x, $15
    mov a, a_pitches+x
    clrc
    adc a, $21
    and a, #$3F
    mov $C5, a
    mov a, a_samples+x
    mov $C4, a
    mov a, a_gains+x
    mov $14, a
    mov $C6, a
    mov a, $13
    lsr a
    lsr a
    and a, #$03
    cmp a, #$03
    beq resident_a_level_ready
    mov x, a
    mov a, $D4+x
    mov $1A, a
resident_a_level_ready:
    mov a, $1A
    mov $C7, a
    mov a, $85
    call vendor_setup_effect_voices
    bra resident_request_b
resident_stop_a:
    mov $15, #$00
    mov $14, #$00
    mov a, #$00
    call vendor_replace_a

resident_request_b:
    mov a, $F6
    beq resident_repeat_b
    bmi resident_stop_b
    mov $18, a
resident_repeat_b:
    mov a, $18
    beq resident_apply
    mov x, a
    mov a, vendor_effect_b_masks+x
    call vendor_replace_b
    mov a, $13
    xcn a
    and a, #$03
    mov x, a
    mov a, $D0+x
    mov $22, a
    mov x, $18
    mov a, b_pitches+x
    clrc
    adc a, $22
    and a, #$3F
    mov $C5, a
    mov a, b_samples+x
    mov $C4, a
    mov a, b_gains+x
    mov $C6, a
    mov $27, #$00
    mov a, $13
    xcn a
    lsr a
    lsr a
    and a, #$03
    mov x, a
    mov a, $D4+x
    mov $C7, a
    mov a, $C8
    call vendor_setup_effect_voices
    bra resident_apply
resident_stop_b:
    mov $18, #$00
    mov a, #$00
    call vendor_replace_b
resident_apply:
    mov a, $88
    or a, $48
    mov $f2, #$5C
    mov $f3, a
    mov a, $87
    mov $f2, #$4C
    mov $f3, a
    mov a, $1E
    mov $1B, a
    mov $1E, #$00
    mov a, $10
    mov $f4, a
    ret

resident_effect_tick:
    mov a, $14
    beq resident_effect_done
    clrc
    adc a, #$FC
    mov $14, a
    mov $C6, a
    mov a, $85
    call vendor_effect_gain_all
    mov a, $14
    bne resident_effect_done
    mov $85, #$00
resident_effect_done:
    ret

resident_effect_modulation:
    ; The original authored A/B04 and B05 modulator still computes its
    ; pitch and gain in the old slots. Relay those updates to the groups.
    call $0640
    mov a, $14
    beq resident_b_modulation
    mov a, $15
    cmp a, #$04
    beq resident_a_modulation
    cmp a, #$05
    bne resident_b_modulation
resident_a_modulation:
    mov $f2, #$73
    mov a, $26
    mov $f3, a
resident_b_modulation:
    mov a, $18
    cmp a, #$04
    beq resident_b_pitch
    cmp a, #$05
    bne resident_effect_done
    ret                         ; B05 already updates its sole voice 5.
resident_b_pitch:
    mov $f2, #$53
    mov a, $f3
    mov $f2, #$43
    mov $f3, a
    ret

resident_music_tick:
    ; The resident score uses DSP voices 3/4. An effect on voice 4 takes
    ; precedence until it is stopped. Leave noncolliding scores alone.
    mov a, $C8
    and a, #$10
    bne resident_effect_done
    jmp $0700
