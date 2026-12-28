; SPDX-License-Identifier: GPL-3.0-or-later
; Interpolate the balance of a new paired pan fade at its owning event.
; $BB is cleared between due voices. The mixer reuses it as the fraction
; while rendering each side.
.org $27B2
vendor_interpolate_note_pan:
    mov x, $9A
    mov a, $0485+x
    mov $BB, a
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
    mov $BF, a
local_note_pan_scale:
    mov a, $BF
    .byte $eb,$4b,$cf,$dd
    ret

vendor_next_pan_voice:
    mov $BB, #$00
    jmp vendor_next_pattern_voice

vendor_step_onset_pan:
    mov $BB, #$01             ; Interpolate only the owning onset.
    jmp vendor_step_poly_pan

vendor_clear_pan_and_voice_fade:
    mov $BB, #$00
    jmp vendor_clear_solo_voice_fade
