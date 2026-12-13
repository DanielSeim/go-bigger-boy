; SPDX-License-Identifier: GPL-3.0-or-later
; F9 immediately following a solo note schedules an in-note pitch slide.
; The base pitch follows the selected instrument and tuning. The score
; clock accumulator is independent of the integer pitch step.
.org $0E64
vendor_prepare_pitch_slide:
    mov $15, #$00
    mov a, $21
    cmp a, $27
    bcc local_slide_peek
    bne vendor_prepare_pitch_envelope
    mov a, $20
    cmp a, $26
    bcs vendor_prepare_pitch_envelope
local_slide_peek:
    .byte $8d,$00,$f7,$20      ; MOV Y,#0 / MOV A,[$20]+Y
    cmp a, #$F9
    bne vendor_prepare_pitch_envelope
    call vendor_read           ; Consume the F9 seen by the peek.
    call vendor_read
    mov $14, a                 ; Delay in score ticks.
    call vendor_read
    mov $15, a                 ; Duration in score ticks.
    call vendor_read
    cmp a, #$80
    bcc vendor_bad
    cmp a, #$C8
    bcs vendor_bad
    mov $16, a                 ; Destination note.
    mov $5E, #$01
    mov a, $3d
    bne vendor_play_pitch_slide
    mov $15, #$00
    ret
vendor_play_pitch_slide:
    mov a, $15
    beq vendor_slide_done
    mov a, $60
    mov $17, a
    mov a, $61
    mov $18, a
    mov a, $42
    .byte $2d                 ; PUSH A
    mov a, $16
    mov $42, a
    call vendor_slide_pitch_value
    mov a, $60
    mov $19, a
    mov a, $61
    mov $1A, a
    .byte $ae                 ; POP A
    mov $42, a
    .byte $fa,$17,$60,$fa,$18,$61
    call vendor_begin_vibrato  ; Uploaded pitch multiplication uses its scratch.
    mov $1E, #$00             ; Fractional progress through a score tick.
    mov a, $19
    .byte $80,$a4,$17
    mov $1B, a
    mov a, $1A
    .byte $a4,$18
    .byte $fd
    mov $1D, #$00
    bcs vendor_slide_distance
    inc $1D
    mov a, #$00
    .byte $80,$a4,$1B
    mov $1B, a
    .byte $dd,$48,$FF
    adc a, #$00
    .byte $fd
vendor_slide_distance:
    mov x, $15
    .byte $dd                 ; Divide the high byte first.
    .byte $8d,$00,$9e         ; MOV Y,#0 / DIV YA,X
    mov $13, a
    mov a, $1B
    .byte $9e                 ; Divide the distance by its duration.
    mov $1C, a
vendor_slide_done:
    ret

vendor_pitch_slide_pulse:
    mov a, $15
    beq vendor_slide_done
    mov a, $14
    bne vendor_slide_wait
    ; Update on the note clock. The final tick snaps to the exact target.
    mov a, $32
    clrc
    adc a, $1E
    mov $1E, a
    bcc vendor_slide_done
vendor_slide_score_tick:
    dec $15
    beq vendor_slide_final
    mov a, $1D
    bne vendor_slide_down
    mov a, $17
    clrc
    adc a, $1C
    mov $17, a
    mov a, $18
    adc a, $13
    bra vendor_slide_high
vendor_slide_down:
    mov a, $17
    .byte $80,$a4,$1C
    mov $17, a
    mov a, $18
    .byte $a4,$13
vendor_slide_high:
    mov $18, a
    bra vendor_slide_publish
vendor_slide_final:
    .byte $fa,$19,$17,$fa,$1A,$18
vendor_slide_publish:
    mov a, $96
    bne vendor_publish_poly_envelope
    .byte $fa,$17,$62,$fa,$18,$63
    mov a, $9E
    and a, $9F
    bne vendor_slide_done
    mov a, $7D
    beq local_slide_dsp
    mov a, $69
    beq vendor_slide_done     ; The vibrato pulse publishes the combined pitch.
local_slide_dsp:
vendor_write_slide_pitch:
    mov a, #$22
    call vendor_select_voice
    mov a, $17
    mov $f3, a
    inc $f2
    mov a, $18
    mov $f3, a
    ret
vendor_slide_wait:
    mov a, $32
    clrc
    adc a, $1E
    mov $1E, a
    bcc vendor_slide_wait_done
    dec $14
vendor_slide_wait_done:
    ret

vendor_slide_pitch_value:
    call vendor_play_pitch_index
    mov $4C, a
    clrc
    adc a, $4C
    mov x, a
    mov a, vendor_pitch+x
    mov $60, a
    .byte $3d                 ; INC X
    mov a, vendor_pitch+x
    mov $61, a
    mov a, $54
    beq local_slide_resident
    call vendor_is_uploaded_instrument
    bcc local_slide_resident
    call vendor_uploaded_pitch
    .byte $fa,$66,$60,$fa,$67,$61
    ret
local_slide_resident:
    jmp vendor_apply_fine_pitch
