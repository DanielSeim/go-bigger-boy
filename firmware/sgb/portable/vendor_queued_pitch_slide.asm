; SPDX-License-Identifier: GPL-3.0-or-later
; The following note slide is separate from the current ramp and the
; next event's lookahead. Compute its destination with the onset tuning.
; $270D–$270F+voice*16 hold duration, delay and target low. $4B9F+voice*16
; holds the target high byte. Zero duration means there is no queued slide.
vendor_clear_queued_slide:
    mov a, #$00
    .byte $D5,$0D,$27         ; Clear pending duration.
    ret
vendor_play_tie:
    mov x, $9A
    call vendor_start_queued_slide
    call vendor_continue_solo_slide
    call vendor_gate_length
    jmp vendor_wait_after_echo_parameters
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
    beq local_queue_envelope
local_queue_validate_envelope:
    mov a, $0489+x
    beq local_queue_plain
    mov a, $048B+x
    bne local_queue_both
local_queue_plain:
    call vendor_play_note_slide
    .byte $e2,$1D             ; SET1 $1D.7: allow fractional F9 rendering.
    ret
local_queue_both:
    .byte $BA,$14,$DA,$E0
    call vendor_queue_slide_target
local_queue_envelope:
    jmp vendor_prepare_pitch_envelope

vendor_start_queued_slide:
    ; Both natural completion and a tie can hand the sounding pitch to F9.
    ; X selects the voice. Leave an unqueued envelope or slide alone.
    mov a, $270D+x
    beq local_queue_idle
    jmp vendor_install_queued_slide
local_queue_idle:
    ret
