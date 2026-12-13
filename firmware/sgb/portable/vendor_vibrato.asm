; SPDX-License-Identifier: GPL-3.0-or-later
; Vibrato uses a triangular phase interpolated on the SPC timer
; pulses. Delay and rate are in the score clock domain. Updating pitch
; leaves the active DSP voice and BRR stream running.
.org $29C0
vendor_reset_vibrato:
    mov $7D, #$00             ; Depth
    mov $69, #$00             ; Remaining delay
    mov a, #$00
    .byte $c5,$f8,$05,$c5,$f9,$05
    ret
vendor_vibrato_on:
    mov a, $49
    mov $7F, a               ; Initial delay
    call vendor_read
    mov $7E, a               ; Phase per score tick
    call vendor_read
    mov $7D, a
    jmp vendor_track
vendor_vibrato_off:
    mov $7D, #$00
    jmp vendor_track
vendor_begin_vibrato:
    mov a, $7D
    bne vendor_vibrato_start
    mov $69, #$00
    bra vendor_vibrato_latch
vendor_vibrato_start:
    mov a, $60
    mov $62, a               ; Base pitch
    mov a, $61
    mov $63, a
    mov a, $7F
    mov $69, a
    call vendor_begin_vibrato_fade
    mov $64, #$00             ; Fractional phase
    mov $65, #$00
    ; Approximate one semitone as pitch*15/256 and scale by depth/256.
    mov a, $62
    .byte $8d,$0f,$cf,$dd     ; MOV Y,#15 / MUL YA / MOV A,Y
    mov $66, a
    mov a, $63
    .byte $8d,$0f,$cf         ; MOV Y,#15 / MUL YA
    clrc
    adc a, $66
    mov $66, a
    .byte $dd                 ; MOV A,Y
    adc a, #$00
    mov $67, a
    mov a, $7D
    .byte $eb,$66,$cf,$dd
    mov $66, a
    mov a, $7D
    .byte $eb,$67,$cf
    clrc
    adc a, $66
    mov $68, a                ; Pitch excursion, low byte
    .byte $dd
    adc a, #$00
    mov $6A, a                ; Pitch excursion, high byte
vendor_vibrato_latch:
    mov a, $96
    beq vendor_vibrato_begin_done
    mov x, $9A
    mov a, $9E
    .byte $48,$FF
    and a, $5B
    mov $5B, a
    mov a, $7D
    beq vendor_vibrato_install
    mov a, $9E
    or a, $5B
    mov $5B, a
vendor_vibrato_install:
    jmp vendor_latch_vibrato_note
vendor_vibrato_begin_done:
vendor_vibrato_done:
    ret
vendor_vibrato_score_tick:
    mov a, $69
    beq vendor_vibrato_fade_tick
    dec $69
    ret
vendor_vibrato_pulse:
    mov a, $7D
    beq vendor_vibrato_done
    mov a, $69
    bne vendor_vibrato_done
    mov a, $42
    cmp a, #$C9
    beq vendor_vibrato_done
    mov a, $9E
    and a, $9F
    bne vendor_vibrato_done
    mov a, $7E
    .byte $eb,$32,$cf         ; MOV Y,$32 / MUL YA
    clrc
    adc a, $64
    mov $64, a
    .byte $dd                 ; MOV A,Y
    adc a, $65
    mov $65, a
    .byte $1c                 ; ASL A
    bpl vendor_vibrato_up
    .byte $48,$FF             ; EOR A,#$FF
vendor_vibrato_up:
    .byte $1c
    call vendor_vibrato_fade_position
    mov $66, a                ; Unsigned triangular position
    .byte $eb,$68,$cf,$dd
    mov $67, a
    mov a, $66
    .byte $eb,$6a,$cf
    clrc
    adc a, $67
    mov $66, a
    .byte $dd
    adc a, #$00
    mov $67, a
    mov a, $65
    bpl vendor_vibrato_offset
    mov a, $66
    .byte $48,$FF
    clrc
    adc a, #$01
    mov $66, a
    mov a, $67
    .byte $48,$FF
    adc a, #$00
    mov $67, a
vendor_vibrato_offset:
    mov a, $66
    clrc
    adc a, $62
    mov $66, a
    mov a, $67
    adc a, $63
    cmp a, #$40
    bcc vendor_vibrato_pitch
    mov $66, #$FF
    mov a, #$3F
vendor_vibrato_pitch:
    mov $67, a
    mov a, #$22
    call vendor_select_voice
    mov a, $66
    mov $f3, a
    mov a, #$23
    call vendor_select_voice
    mov a, $67
    mov $f3, a
    ret
