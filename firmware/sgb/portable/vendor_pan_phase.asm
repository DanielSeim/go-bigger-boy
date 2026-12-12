; SPDX-License-Identifier: GPL-3.0-or-later
; DSP voice gains are signed. Apply pan polarity after level calculation
; so phase shifts leave the normal range and balance of each side intact.
.org $1620
vendor_pan_phase:
    mov a, $B7
    bpl vendor_pan_right_phase
    mov a, $79
    .byte $48,$FF             ; EOR A,#$FF
    clrc
    adc a, #$01
    mov $79, a
vendor_pan_right_phase:
    mov a, $B7
    and a, #$40
    beq vendor_pan_phase_done
    mov a, $7A
    .byte $48,$FF
    clrc
    adc a, #$01
    mov $7A, a
vendor_pan_phase_done:
    ret
