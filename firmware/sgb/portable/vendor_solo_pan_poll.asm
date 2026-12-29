; SPDX-License-Identifier: GPL-3.0-or-later
; Publish the solo pan once per hardware timer read, after any whole step.
; $BA records a fade that owned this batch, including a finished endpoint.
; The temporary pan used by the shared mixer is separate from the score.
vendor_solo_pan_poll:
    mov a, $3e
    bne local_solo_pan_wait
    mov a, $BA
    beq local_solo_pan_wait
    mov $BA, #$00
    mov a, $33
    .byte $2d                 ; PUSH A: keep the scheduler's integer pan.
    mov a, $4C01
    beq local_solo_pan_mix
    mov a, $41
    clrc
    adc a, $32
    bcc local_solo_poll_phase
    mov a, #$00              ; Whole score tick already advanced the pan.
local_solo_poll_phase:
    call vendor_project_solo_pan
local_solo_pan_mix:
    mov $BE, #$01             ; Publish even if tremolo is idle.
    call vendor_tremolo_pulse
    .byte $ae
    mov $33, a
    ret
local_solo_pan_wait:
    jmp vendor_solo_poll_gain

vendor_tremolo_select_pan:
    mov a, $BE
    beq local_solo_pan_rest
    jmp vendor_publish_volume
local_solo_pan_rest:
    ret

vendor_project_solo_pan:
    ; Project (distance * phase + remainder * 256) / duration without
    ; changing the slide record. Divide the high byte first for steep
    ; ramps whose projected step can cross more than one pan position.
    .byte $ec,$03,$4C,$cf     ; MOV Y,!distance / MUL YA.
    mov $BE, a
    .byte $dd                 ; MOV A,Y.
    clrc
    .byte $85,$04,$4C         ; ADC A,!remainder.
    .byte $8d,$00             ; MOV Y,#0 (retains carry).
    bcc local_solo_pan_divide
    .byte $fc                 ; INC Y.
local_solo_pan_divide:
    .byte $e9,$05,$4C,$9e     ; MOV X,!duration / DIV YA,X.
    mov $BF, a
    mov a, $BE
    .byte $9e                 ; Divide the retained fractional byte.
    mov $BB, a
    jmp vendor_apply_solo_projection

.org $2228
vendor_finish_solo_projection:
    call vendor_bound_pan
    mov $33, a
    ret

.org $22A8
vendor_bound_solo_descent:
    bne local_solo_descent_nonzero
    mov $BB, a              ; No negative fraction at pan zero.
local_solo_descent_nonzero:
    jmp vendor_finish_solo_projection

.org $1AF9
vendor_clear_solo_pan_tail:
    mov a, #$00
    mov $BA, a
    jmp vendor_drop_pending_solo_pan_value
