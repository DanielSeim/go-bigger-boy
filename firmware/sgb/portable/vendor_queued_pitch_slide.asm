; SPDX-License-Identifier: GPL-3.0-or-later
; The following note slide is separate from the current ramp and the
; next event's lookahead. Compute its destination with the onset tuning.
; $270D–$270F+voice*16 hold duration, delay and target low. $4B9F+voice*16
; holds the target high byte. Zero duration means there is no queued slide.
vendor_clear_queued_slide:
    mov a, #$00
    .byte $D5,$0D,$27         ; Clear pending duration.
    ret
vendor_store_queued_target:
    mov a, $19
    .byte $D5,$0F,$27
    mov a, $1A
    .byte $D5,$9F,$4B
    mov $15, #$00
    jmp vendor_prepare_pitch_envelope
vendor_play_tie:
    mov x, $9A
    call vendor_start_queued_slide
    call vendor_continue_solo_slide
    call vendor_gate_length
    jmp vendor_wait
vendor_prepare_poly_tie:
    jmp vendor_poly_tie_slide

; QUEUED_SLIDE_RESUME
vendor_resume_poly_slide:
    ; An inactive trajectory can have stale bytes from a departing track.
    mov a, $4F87
    and a, $9E
    beq local_poly_tie_gate
    jmp vendor_restore_tied_pitch
local_poly_tie_gate:
    ret

; QUEUED_SLIDE_RESUME_END
vendor_restore_tied_pitch:
    call vendor_load_poly_envelope
    mov x, $9A
    call vendor_start_queued_slide
    jmp vendor_save_poly_envelope
; QUEUED_SLIDE_EXTENSION
vendor_queue_slide_after_envelope:
    mov a, $15
    bne local_queue_validate_envelope
    jmp vendor_prepare_pitch_envelope
local_queue_validate_envelope:
    mov a, $0489+x
    beq local_queue_plain
    mov a, $048B+x
    bne local_queue_both
local_queue_plain:
    call vendor_play_pitch_slide
    .byte $e2,$1D             ; SET1 $1D.7: allow fractional F9 rendering.
    ret
local_queue_both:
    mov a, $15
    .byte $D5,$0D,$27
    mov a, $14
    .byte $D5,$0E,$27
    call vendor_find_slide_target
    mov x, $9A
    jmp vendor_store_queued_target

vendor_start_queued_slide:
    ; Both natural completion and a tie can hand the sounding pitch to F9.
    ; X selects the voice. Leave an unqueued envelope or slide alone.
    mov a, $270D+x
    beq local_queue_idle
    mov $15, a
    call vendor_clear_queued_slide
    mov a, $270E+x
    mov $14, a
    mov a, $270F+x
    mov $19, a
    mov a, $4B9F+x
    mov $1A, a
    jmp vendor_calculate_slide_step
local_queue_idle:
    ret
