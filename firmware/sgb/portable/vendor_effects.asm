; SPDX-License-Identifier: GPL-3.0-or-later
; Effects allocate their board's A/B voice masks independently of the score.
; State resides outside the score decoder's scratch and per-voice records.
.org $1700
vendor_effects:
    mov $87, #$00             ; KON bits
    mov $88, #$00             ; KOF bits
    mov a, $f5
    beq vendor_repeat_a
    bmi vendor_stop_a
    cmp a, #$31
    bcs vendor_effect_b
    mov $80, a
vendor_repeat_a:
    mov a, $80
    beq vendor_effect_b
    mov x, a
    mov a, vendor_effect_a_masks+x
    call vendor_replace_a
    mov x, $80
    mov a, vendor_effect_a_samples+x
    mov $C4, a
    mov a, $86
    and a, #$03
    mov x, a
    mov a, vendor_effect_pitch+x
    mov $89, a
    mov x, $80
    mov a, vendor_effect_a_pitch+x
    clrc
    adc a, $89
    and a, #$3F
    mov $C5, a
    mov a, vendor_effect_a_gain+x
    mov $82, a
    mov $C6, a
    mov a, $86
    lsr a
    lsr a
    and a, #$03
    mov x, a
    mov a, vendor_effect_volume+x
    mov $C7, a
    mov a, $85
    call vendor_setup_effect_voices
    bra vendor_effect_b
vendor_stop_a:
    mov $80, #$00
    mov $82, #$00
    mov a, #$00
    call vendor_replace_a
vendor_effect_b:
    mov a, $f6
    beq vendor_repeat_b
    bmi vendor_stop_b
    cmp a, #$1A
    bcs vendor_effect_latch
    mov $81, a
vendor_repeat_b:
    mov a, $81
    beq vendor_effect_latch
    mov x, a
    mov a, vendor_effect_b_masks+x
    call vendor_replace_b
    mov x, $81
    mov a, vendor_effect_b_samples+x
    mov $C4, a
    mov a, $86
    xcn a
    and a, #$03
    mov x, a
    mov a, vendor_effect_pitch+x
    mov $89, a
    mov x, $81
    mov a, vendor_effect_b_pitch+x
    clrc
    adc a, $89
    and a, #$3F
    mov $C5, a
    mov a, vendor_effect_b_gain+x
    mov $C6, a
    mov a, $86
    xcn a
    lsr a
    lsr a
    and a, #$03
    mov x, a
    mov a, vendor_effect_volume+x
    mov $C7, a
    ; The active B mask is independent of the score-owned voices.
    mov a, $C8
    call vendor_setup_effect_voices
    bra vendor_effect_latch
vendor_stop_b:
    mov $81, #$00
    mov a, #$00
    call vendor_replace_b
vendor_effect_latch:
    mov a, $88
    mov $f2, #$5c
    mov $f3, a
    beq vendor_effect_keyon
    call vendor_gate_clear
vendor_effect_keyon:
    mov $f2, #$4c
    mov a, $87
    mov $f3, a
    ; A newer effect can interrupt the score on a shared DSP voice. It
    ; preserves ownership until stopped or retriggered by another effect.
    mov a, $87
    .byte $48,$FF             ; EOR A,#$FF
    and a, $8F
    mov $8F, a
    mov a, $88
    .byte $48,$FF
    and a, $9F
    or a, $87
    mov $9F, a
    ret

vendor_effect_tick:
    call vendor_fade_tick
    mov a, $82
    beq vendor_effect_tick_done
    inc $83
    mov a, $83
    and a, #$07
    bne vendor_effect_tick_done
    mov a, $82
    .byte $80, $a8, $04       ; SETC / SBC A,#$04
    bcs vendor_effect_decay
    mov a, #$00
vendor_effect_decay:
    mov $82, a
    bne vendor_effect_apply_decay
    mov a, $85
    .byte $48,$FF
    and a, $9F
    mov $9F, a
vendor_effect_apply_decay:
    mov a, $82
    mov $C6, a
    mov a, $85
    call vendor_effect_gain_all
    mov a, $82
    bne vendor_effect_tick_done
    mov $85, #$00             ; A's old slots may now belong to the score.
vendor_effect_tick_done:
    ret

; Two retail programs step by one at about 11900 SPC cycles. Use timer 2
; without sharing the score clock: five six-pulse waits and one five-pulse
; wait average 11947 clocks from the 2048-clock timer.
vendor_fade_tick:
    dec $8A
    bne vendor_fade_done
    mov $8A, #$06
    dec $8E
    bne vendor_fade_check
    mov $8E, #$06
    dec $8A
vendor_fade_check:
    mov a, $DF
    cmp a, $8B
    beq vendor_fade_done
    bcc vendor_fade_up
    .byte $9C                 ; DEC A
    bra vendor_fade_apply
vendor_fade_up:
    .byte $BC                 ; INC A
vendor_fade_apply:
    mov $DF, a
    mov $f2, #$0c
    mov $f3, a
    mov $f2, #$1c
    mov $f3, a
    call vendor_echo_volume_if_ready
vendor_fade_done:
    ret

; Scale signed echo returns by the unsigned 0..96 mute envelope.
vendor_scale_echo:
    cmp a, #$60
    beq vendor_echo_full
    .byte $2d                ; PUSH A
    mov a, $8C
    .byte $28,$80            ; AND A,#$80
    beq vendor_echo_magnitude
    mov a, $8C
    .byte $48,$FF            ; EOR A,#$FF
    clrc
    adc a, #$01
    bra vendor_echo_scale
vendor_echo_magnitude:
    mov a, $8C
vendor_echo_scale:
    ; The unsigned product fits in YA and Y is below the divisor.
    .byte $fd,$ae,$cf,$cd,$60,$9e ; MOV Y,A / POP A / MUL YA / MOV X,#96 / DIV YA,X
    mov $8D, a
    mov a, $8C
    and a, #$80
    beq vendor_echo_scaled_positive
    mov a, $8D
    .byte $48,$FF           ; EOR A,#$FF
    clrc
    adc a, #$01
    ret
vendor_echo_scaled_positive:
    mov a, $8D
    ret
vendor_echo_full:
    mov a, $8C
    ret

vendor_fade_target:
    mov $8B, #$60
    mov a, $f5
    and a, #$0C
    cmp a, #$0C
    bne vendor_fade_target_done
    mov $8B, #$00
vendor_fade_target_done:
    ret

vendor_effect_clock:
    mov a, $ff
    beq vendor_effect_clock_done
    mov $84, a
vendor_effect_clock_tick:
    call vendor_echo_clock
    dec $84
    bne vendor_effect_clock_tick
vendor_effect_clock_done:
    ret

vendor_stop_music:
    call vendor_release
    mov $d1, #$00
    mov $d2, #$01
    mov $f6, #$01
    .byte $cd, $ef, $bd
    jmp vendor_poll

vendor_effect_clear:
    mov $80, #$00
    mov $81, #$00
    mov $82, #$00
    mov $83, #$00
    mov $85, #$00
    mov $C8, #$00
    mov $86, #$00
    mov $8F, #$00
    mov $9F, #$00
    ret

vendor_init_effect_dsp:
    mov $8A, #$06
    mov $8E, #$06
    mov $8B, #$60
    mov a, $DF
    cmp a, #$00
    bne vendor_fade_initial_target
    mov $8B, #$00
vendor_fade_initial_target:
    mov $f2, #$0c
    mov $f3, a
    mov $f2, #$1c
    mov $f3, a
    mov $f2, #$5d
    mov $f3, #$06
    mov $f2, #$6c
    ; A descriptor may install samples in the previous score's ring.
    ; Keep echo writes inhibited until the score has configured a safe ring.
    mov a, #$20
    call vendor_write_flg
    mov $f2, #$55
    mov $f3, #$00
    mov $f2, #$65
    mov $f3, #$00
    mov $fc, #$80
    mov $f1, #$84
    ret

vendor_effect_pitch:
    .byte $08,$0C,$10,$18
vendor_effect_volume:
    .byte $40,$28,$10,$00
vendor_effect_a_samples:
    .byte $10,$11,$12,$13,$13,$11
vendor_effect_b_samples:
    .byte $10,$11,$12,$13,$13,$10
vendor_effect_a_pitch:
    .byte $00,$00,$00,$00,$00,$00
vendor_effect_b_pitch:
    .byte $00,$00,$00,$00,$00,$00
vendor_effect_a_gain:
    .byte $60,$60,$60,$60,$60,$60
vendor_effect_b_gain:
    .byte $60,$60,$60,$60,$60,$60
