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
resident_border_chime:
    mov a, $C8
    and a, #$02
    bne resident_chime_ack          ; Leave an active game effect on voice 1.
    mov $F2, #$10
    mov $F3, #$28
    mov $F2, #$11
    mov $F3, #$28
    mov $F2, #$12
    mov $F3, #$00
    mov $F2, #$13
    mov a, $F5                      ; Host selects the cue pitch high byte.
    mov $F3, a
    mov $F2, #$14
    mov $F3, #$01                   ; The resident's authored triangle wave.
    mov $F2, #$15
    mov $F3, #$FF                   ; Fast attack and decay to the lowest sustain.
    mov $F2, #$16
    mov $F3, #$1C                   ; The DSP envelope falls to silence itself.
    mov $F2, #$5C
    mov a, $F3
    and a, #$FD
    mov $F3, a
    mov $F2, #$4C
    mov $F3, #$02
resident_chime_ack:
    mov a, $10
    mov $F4, a
    jmp poll

resident_start_gain:
    mov $16, #$00
    mov $8A, #$00
    mov $F2, #$0C
    mov $F3, #$00
    mov $F2, #$1C
    mov $F3, #$00
    jmp resident_chime_ack

; Install the copier's timer routine before enabling the resident timers.
; Its source is in the resident image and its destination survives IPL.
resident_install_promotion_clock:
    .byte $CD,promotion_clock_last ; MOV X,#last byte.
resident_copy_promotion_clock:
    mov a, promotion_clock_source+x
    .byte $D5,$40,$4F,$1D         ; MOV !$4F40+X,A / DEC X.
    bpl resident_copy_promotion_clock
    ret

; The master level and target are shared with the resident SOUND decoder.
; Keep the fractional phase running between requests so a new target can
; reverse a live ramp without discontinuity.
resident_master_clock:
    mov a, $ff
    beq resident_gain_done
    mov $84, a
resident_gain_pulse:
    mov a, $8A
    clrc
    adc a, #$2C
    mov $8A, a
    bcc resident_gain_next
    mov a, $16
    cmp a, $17
    beq resident_gain_next
    bcc resident_gain_up
    .byte $9C                 ; DEC A
    bra resident_gain_apply
resident_gain_up:
    .byte $BC                 ; INC A
resident_gain_apply:
    mov $16, a
    mov $F2, #$0C
    mov $F3, a
    mov $F2, #$1C
    mov $F3, a
resident_gain_next:
    dec $84
    bne resident_gain_pulse
resident_gain_done:
    ret

; The IPL clears direct page. Keep resident gain in the retired boot
; workspace until promotion completes. The program copy covers $0508.
resident_save_master:
    mov a, $8a
    .byte $c5,$7d,$4f         ; MOV !$4F7D,A: fractional fade phase.
    mov a, $16
    .byte $c5,$7e,$4f         ; MOV !$4F7E,A: last audible gain.
    mov a, $17
    .byte $c5,$7f,$4f         ; MOV !$4F7F,A: current target.
    ret

resident_load_master:
    mov a, $86
    bne resident_restore_master
    mov $16, #$60
    mov $17, #$60
    mov $8a, #$00
    ret
resident_restore_master:
    mov $86, #$00
    mov a, $4F7D
    mov $8a, a
    mov a, $4F7E
    mov $16, a
    mov a, $4F7F
    mov $17, a
    ret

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
    mov a, $30
    beq resident_builtin_music
    jmp $0700
resident_builtin_music:
    mov a, $1B
    bmi resident_music_stop
    beq resident_music_advance
    ; The host admits IDs 1..15. Each identifies an eight-note row.
    clrc
    adc a, #$FF
    asl a
    asl a
    asl a
    mov $20, a
    mov $1B, #$00
    mov $1F, #$01
    mov $1C, #$00
    mov $1D, #$00
resident_music_advance:
    mov a, $C8
    and a, #$10
    bne resident_music_done
    mov a, $1F
    beq resident_music_done
    mov a, $1C
    beq resident_music_note
    dec $1C
resident_music_done:
    ret
resident_music_note:
    mov a, $1D
    clrc
    adc a, $20
    mov x, a
    mov $F2, #$5C
    mov $F3, #$10
    mov $F2, #$47
    mov $F3, #$50
    cmp x, #$10
    bcc resident_music_patchable_note
    mov a, resident_music_pitches+x
    bra resident_music_publish_pitch
resident_music_patchable_note:
    mov a, $07D0+x            ; Preserve the two score rows writable by SOU_TRN.
resident_music_publish_pitch:
    mov $F2, #$43
    mov $F3, a
    mov $F2, #$5C
    mov $F3, #$00             ; KON must not inherit the previous note's KOF.
    mov $F2, #$4C
    mov $F3, #$10
    mov a, $1D
    clrc
    adc a, #$01
    and a, #$07
    mov $1D, a
    mov $1C, #$0F
    ret
resident_music_stop:
    mov $1B, #$00
    mov $1F, #$00
    mov a, $C8
    and a, #$10
    bne resident_music_done
    mov $F2, #$47
    mov $F3, #$00
    mov a, $48
    or a, #$10
    mov $F2, #$5C
    mov $F3, a
    ret
resident_music_pitches:
    ; Offset the new phrases by the two rows in the established patchable table.
    .byte $00,$00,$00,$00,$00,$00,$00,$00
    .byte $00,$00,$00,$00,$00,$00,$00,$00
    ; The rows are newly composed phrases in author-defined pitch units.
    .byte $05,$07,$0D,$0A,$09,$0B,$06,$07
    .byte $06,$09,$0B,$0D,$0F,$09,$0C,$07
    .byte $07,$0B,$0E,$11,$0C,$0B,$09,$05
    .byte $09,$0C,$10,$0E,$0D,$07,$08,$05
    .byte $0A,$0E,$0C,$14,$10,$0E,$12,$07
    .byte $0B,$10,$15,$12,$14,$17,$0F,$09
    .byte $0C,$12,$10,$16,$0F,$10,$15,$0A
    .byte $0D,$13,$19,$17,$20,$1A,$1B,$11
    .byte $0E,$15,$13,$11,$18,$16,$14,$10
    .byte $0F,$17,$16,$1A,$1F,$19,$12,$0D
    .byte $10,$19,$22,$18,$20,$24,$1C,$16
    .byte $11,$1B,$13,$16,$0F,$1A,$1D,$14
    .byte $12,$1D,$26,$24,$23,$19,$1E,$16
