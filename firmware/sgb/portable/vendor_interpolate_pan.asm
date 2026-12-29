; SPDX-License-Identifier: GPL-3.0-or-later
; $BB holds a solo fraction or a request to read the paired voice's
; fraction at onset. During a timer-poll mix, $4D.7 selects the
; projected fraction already in $BB. Clear both before the next mix.
; The integer part stays in the mixer record. For a descending solo
; step, use the lower integer and its complementary fraction only
; during rendering.
.org $27B2
vendor_interpolate_pan_onset:
    mov a, $4D
    bmi local_read_solo_fraction
    mov a, $BB
    beq local_read_solo_fraction
    mov a, $96
    bne local_interpolate_paired
    jmp vendor_read_solo_fraction
local_interpolate_paired:
    mov x, $9A
    mov a, $0485+x
    mov $BB, a
local_read_solo_fraction:
    mov x, $33
    cmp x, #$14
    bcc local_pan_fraction_in_range
    mov $BB, #$00             ; The last curve entry has no successor.
local_pan_fraction_in_range:
    call local_interpolate_gain
    mov $79, a
    mov a, #$14
    .byte $80,$a4,$33
    mov x, a
    mov a, $BB
    beq local_note_pan_left
    .byte $48,$ff,$bc
    mov $BB, a
    .byte $1d
local_note_pan_left:
    call local_interpolate_gain
    mov $7a, a
    mov $BB, #$00
    ret
local_interpolate_gain:
    mov a, vendor_pan_right+x
    mov $BF, a
    mov a, $BB
    beq local_note_pan_scale
    .byte $3d
    mov a, vendor_pan_right+x
    .byte $80,$a4,$bf,$eb,$bb,$cf,$dd
    clrc
    adc a, $BF
    bra local_scale_pan_coefficient
local_note_pan_scale:
    mov a, $BF
local_scale_pan_coefficient:
    .byte $eb,$4b,$cf,$dd
    ret

.org $0DB3
vendor_read_solo_fraction:
    mov a, $4C00
    bpl local_positive_solo_fraction
    mov a, $33
    beq local_positive_solo_fraction
    .byte $2d
    dec $33
    mov a, $BB
    .byte $48,$ff,$bc
    mov $BB, a
    call local_read_solo_fraction
    .byte $ae
    mov $33, a
    ret
local_positive_solo_fraction:
    jmp local_read_solo_fraction

vendor_next_pan_voice:
    mov $BB, #$00
    jmp vendor_next_pattern_voice

vendor_step_onset_pan:
    mov $BB, #$01             ; Interpolate only the owning onset.
    jmp vendor_step_poly_pan

vendor_clear_solo_pan_onset:
    mov $BB, #$00
    jmp vendor_start_pending_solo_voice_fade

vendor_scale_solo_pan_fraction:
    .byte $e9,$05,$4C         ; MOV X,!$4C05.
    .byte $ec,$04,$4C         ; MOV Y,!$4C04.
    mov a, #$00
    .byte $9e
    mov $BB, a
    .byte $cd,$00
    ret

vendor_service_after_pan:
    mov $BB, #$00
    jmp vendor_service

.org $0FD8
vendor_set_solo_pan_fraction:
    call vendor_mix_step_record
vendor_restore_solo_fraction:
    ; Later timed events keep the existing remainder until the fade ends.
    mov a, $4C01
    beq local_solo_pan_fraction_complete
    jmp vendor_scale_solo_pan_fraction
local_solo_pan_fraction_complete:
    ret

vendor_project_pan_fraction:
    ; $BF:$BE = floor(signed 8.8 slope * unsigned phase / 256).
    ; First multiply both slope bytes, then correct the signed high byte.
    mov $4E, a
    mov a, $0486+x
    .byte $eb,$4e,$cf,$dd     ; MOV Y,$4E / MUL YA / MOV A,Y.
    mov $BE, a
    mov a, $0487+x
    .byte $eb,$4e,$cf         ; MOV Y,$4E / MUL YA.
    clrc
    adc a, $BE
    mov $BE, a
    .byte $dd
    adc a, #$00
    mov $BF, a
    mov a, $0487+x
    bpl local_project_pan_unsigned
    mov a, $BF
    .byte $80,$a4,$4e         ; SETC / SBC A,$4E.
    mov $BF, a
local_project_pan_unsigned:
    ret
