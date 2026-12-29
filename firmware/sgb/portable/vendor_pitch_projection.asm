; SPDX-License-Identifier: GPL-3.0-or-later
; Only publish the final fractional phase of a hardware timer read.
; Countdown and the integer ramp position remain on the score clock.
vendor_maybe_project_pitch_slide:
    mov $1B, a
    mov a, $14
    or a, $3E
    bne local_projection_done
    .byte $BA,$17,$2D,$6D    ; Preserve current pitch on the call stack.
    call vendor_project_pitch_distance
    call vendor_step_pitch
    call vendor_publish_slide_pitch
vendor_restore_slide_position:
    .byte $EE,$AE,$DA,$17
local_projection_done:
    ret

; PITCH_PROJECTION_STEP
vendor_step_pitch:
    .byte $DA,$6B             ; MOVW $6B,YA.
    mov a, $1D
    lsr a
    bcs local_projection_down
    .byte $BA,$17
    .byte $7A,$6B
    bra local_store_pitch
local_projection_down:
    .byte $BA,$17,$9A,$6B
local_store_pitch:
    .byte $DA,$17
    ret

; PITCH_PROJECTION_DISTANCE
vendor_project_pitch_distance:
    mov a, $1C
    .byte $EB,$1B,$CF,$DD    ; Floor(low slope * phase / 256).
    mov $6B, a
    mov a, $13
    .byte $EB,$1B,$CF
    clrc
    adc a, $6B
    bcc local_projection_distance_done
    .byte $FC
local_projection_distance_done:
    ret
