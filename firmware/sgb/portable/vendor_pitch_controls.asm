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
