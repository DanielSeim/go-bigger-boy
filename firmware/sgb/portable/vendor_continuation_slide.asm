; SPDX-License-Identifier: GPL-3.0-or-later
; Ties and rests first hand over a queued ramp, then read the new
; attachment. If a ramp is already live, queue the new target.
; CONTINUATION_SLOT_AFTER_PAN_TABLE
.org $0D64
vendor_skip_detached_slide:
    call vendor_read
    call vendor_read
    jmp vendor_track

; CONTINUATION_SLOT_BEFORE_TRACK
vendor_continue_solo_slide:
    .byte $BA,$14,$DA,$DD     ; $DD/$DE hold the working delay and duration.
    call vendor_read_note_slide
    jmp vendor_route_solo_continuation

; CONTINUATION_SLOT_BEFORE_WIDE_TEMPO
vendor_restore_slide_base:
    .byte $BA,$DD,$DA,$60
    ret

; CONTINUATION_SLOT_BEFORE_ECHO_TARGETS
vendor_install_solo_continuation:
    .byte $BA,$62,$DA,$60
    jmp vendor_start_continuation_slide

; CONTINUATION_SLOT_BEFORE_TEMPO_KEY
vendor_restore_solo_slide:
    .byte $BA,$DD,$DA,$14
    ret

; CONTINUATION_SLOT_AFTER_PAN_TABLE
vendor_continue_poly_slide:
    call vendor_resume_poly_slide
    mov x, $9A
    mov a, $4B9C+x
    beq local_no_poly_slide
    jmp vendor_poly_continuation_target
local_no_poly_slide:
    ret

; CONTINUATION_SLOT_BEFORE_SONG_FADE
vendor_poly_continuation_target:
    mov $E1, a
    mov a, $4B9D+x
    mov $16, a
    jmp vendor_finish_poly_continuation

; CONTINUATION_SLOT_BEFORE_WIDE_COUNT
vendor_start_continuation_slide:
    call vendor_find_slide_target
    jmp vendor_calculate_slide_step

; CONTINUATION_SLOT_BEFORE_ECHO_ACTION
vendor_poly_tie_slide:
    call vendor_continue_poly_slide
    jmp vendor_publish_gain_then_gate

; CONTINUATION_SLOT_AFTER_SOLO_TRACK
.org $05EB
vendor_read_poly_continuation_pitch:
    mov a, $0543+x
    mov $60, a
    mov a, $0544+x
    mov $61, a
    jmp vendor_apply_continuation_slide

; CONTINUATION_SLOT_BEFORE_PAIR_START
vendor_apply_continuation_slide:
    call vendor_start_continuation_slide
    jmp vendor_save_active_slide

; CONTINUATION_SLOT_BEFORE_BOUNDARY_ECHO
.org $1A21
vendor_reset_voice_pitch:
    .byte $D5,$89,$04,$D5,$0D,$27 ; Clear envelope and pending duration.
    ret

; CONTINUATION_EXTENSION
vendor_route_solo_continuation:
    mov a, $15
    beq local_solo_restore_pitch
    mov a, $DE
    bne local_solo_queue_slide
    jmp vendor_install_solo_continuation
local_solo_queue_slide:
    .byte $BA,$14,$DA,$E0     ; Stage the new delay and duration in $E0/$E1.
    call vendor_restore_solo_slide
    bra vendor_queue_slide_target
local_solo_restore_pitch:
    jmp vendor_restore_solo_slide

vendor_finish_poly_continuation:
    mov a, $4B9B+x
    mov $E0, a
    mov a, $4F87
    and a, $9E
    bne local_poly_queue_continuation
    .byte $BA,$E0,$DA,$14
    jmp vendor_read_poly_continuation_pitch
local_poly_queue_continuation:
    ; The resume helper already restored and saved the current ramp.
vendor_queue_slide_target:
    ; Preserve the base used by a following envelope.
    .byte $BA,$60,$DA,$DD
    call vendor_compute_slide_target
    mov x, $9A
    .byte $D5,$0F,$27,$DD,$D5,$9F,$4B ; Store YA as target low and high.
    jmp vendor_finish_queued_slide

; CONTINUATION_SLOT_BEFORE_VOICE_HANDOFF
.org $0FA6
vendor_finish_queued_slide:
    mov a, $E0
    .byte $D5,$0E,$27
    mov a, $E1
    .byte $D5,$0D,$27
    jmp vendor_restore_slide_base
