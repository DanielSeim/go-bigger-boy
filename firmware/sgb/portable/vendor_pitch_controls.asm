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
    mov a, $9C
    beq vendor_pitch_control_done
    mov a, $4C
    cmp a, #$47
    bcs vendor_pitch_control_done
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
    mov a, $6B
    clrc
    adc a, $60
    mov $60, a
    mov a, $61
    adc a, $6C
    mov $61, a
    ret
