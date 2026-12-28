; SPDX-License-Identifier: GPL-3.0-or-later
; Per-voice transposition, fine tune, and pending global transposition
; occupy three bytes at each voice's register-offset slot.
.org $2700
    .byte $00
.org $2780
vendor_channel_transpose:
    mov a, $49
    mov $97, a
    jmp vendor_track
vendor_global_transpose:
    mov a, $49
    mov $95, a
    mov $98, #$01
    jmp vendor_track
vendor_fine_tune:
    mov a, $49
    mov $9C, a
    jmp vendor_track

vendor_commit_global_transpose:
    mov a, $2702+x
    beq local_pitch_no_global_change
    .byte $fa,$9D,$95         ; Publish this event's global offset.
local_pitch_no_global_change:
    ret

vendor_play_pitch_index:
    call vendor_pitch_index
    cmp a, #$48
    bcc vendor_pitch_control_done
    ; A multivoice offset may depend on another voice's future control.
    ; Bound the lookup in both passes. Wrapped negative indices are
    ; interpreted as negative semitones.
    bmi vendor_pitch_floor
    mov a, #$47
    ret
vendor_pitch_floor:
    mov a, #$00
vendor_pitch_control_done:
    ret
vendor_pitch_index:
    mov a, $42
    and a, #$7F
    clrc
    adc a, $97
    clrc
    adc a, $95
    ret

vendor_apply_fine_pitch:
    mov a, $4C
    beq vendor_low_note_fine_pitch
    mov a, $9C
    beq local_pitch_no_global_change
    mov a, $4C
    clrc
    adc a, $4C
    .byte $5d,$3d,$3d         ; MOV X,A / INC X / INC X
    mov a, $60
    .byte $48,$FF             ; EOR A,#$FF
    .byte $80                 ; SETC
    adc a, vendor_pitch+x
    mov $6B, a               ; Adjacent-note difference, low byte
    .byte $3d                 ; INC X
    mov a, $61
    .byte $48,$FF
    adc a, vendor_pitch+x
    mov $6C, a               ; Adjacent-note difference, high byte
    mov a, $9C
    .byte $eb,$6b,$cf,$dd     ; MOV Y,$6B / MUL YA / MOV A,Y
    mov $6B, a
    mov a, $9C
    .byte $eb,$6c,$cf         ; MOV Y,$6C / MUL YA
    clrc
    adc a, $6B
    mov $6B, a
    .byte $dd                 ; MOV A,Y
    adc a, #$00
    mov $6C, a
    ; Base pitch is quantized to four DSP units before instrument tuning.
    .byte $BA,$6B,$7A,$60     ; MOVW YA,$6B / ADDW YA,$60
    clrc
    adc a, #$02
    and a, #$FC
    mov $60, a
    .byte $DD                 ; MOV A,Y
    adc a, #$00
    mov $61, a
    ret

; LOW_PITCH
vendor_low_note_fine_pitch:
    mov a, $9C
    cmp a, #$26
    bcc local_low_note_silent
    ; Neutral pitch is gated until F4 reaches 26. Above that gate the
    ; measured pitch is 264 + 4 * floor((24 + floor(F4 * 254 / 256)) / 64).
    .byte $8D,$FE,$CF,$DD     ; MOV Y,#254 / MUL YA / MOV A,Y
    clrc
    adc a, #$98               ; Include the low byte of the 264 base pitch.
    .byte $7C                 ; ROR A, retaining the ninth sum bit
    lsr a
    lsr a
    lsr a
    and a, #$FC
    mov $60, a               ; Pitch high byte is still 01 from the table.
    ret
local_low_note_silent:
    mov $60, #$00
    dec $61                  ; The table starts at $0108.
    ret
