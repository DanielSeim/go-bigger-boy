; SPDX-License-Identifier: GPL-3.0-or-later
; F9 immediately after a tie or rest starts from the voice's current
; unmodulated pitch. A rest keys the voice off but keeps its DSP pitch.
; Bit 6 in $1D allows this new trajectory to advance while keyed off.
; CONTINUATION_SLOT_AFTER_PAN_TABLE
.org $0D62
vendor_skip_detached_slide:
    ; The command decoder already consumed the first operand.
    call vendor_read
    call vendor_read
    jmp vendor_track

; CONTINUATION_SLOT_BEFORE_TRACK
vendor_continue_solo_slide:
    ; A tie keeps its active trajectory if no slide was attached.
    .byte $BA,$14,$DA,$DD
    call vendor_read_note_slide
    mov a, $15
    bne vendor_install_solo_continuation
    jmp vendor_restore_solo_slide

; CONTINUATION_SLOT_BEFORE_ECHO_TARGETS
vendor_install_solo_continuation:
    .byte $BA,$62,$DA,$60
    jmp vendor_start_continuation_slide

; CONTINUATION_SLOT_BEFORE_TEMPO_KEY
vendor_restore_solo_slide:
    .byte $BA,$DD,$DA,$14
    ret

; CONTINUATION_SLOT_AFTER_PAN_TABLE
vendor_poly_tie_slide:
    call vendor_continue_poly_slide
    jmp vendor_publish_gain_then_gate

vendor_continue_poly_slide:
    mov x, $9A
    mov a, $4B9C+x
    beq local_no_poly_slide
    mov $15, a
    jmp vendor_install_poly_continuation
local_no_poly_slide:
    ret

; CONTINUATION_SLOT_BEFORE_SONG_FADE
vendor_install_poly_continuation:
    mov a, $4B9D+x
    mov $16, a
    jmp vendor_commit_poly_continuation

; CONTINUATION_EXTENSION
vendor_commit_poly_continuation:
    mov a, $4B9B+x
    mov $14, a

; CONTINUATION_SLOT_BEFORE_WIDE_COUNT
vendor_start_continuation_slide:
    call vendor_find_slide_target
    jmp vendor_calculate_slide_step

; CONTINUATION_SLOT_BEFORE_ECHO_ACTION
vendor_load_advancing_slide:
    call vendor_load_poly_envelope
    .byte $C3,$1D,$06         ; BBS $1D.6,local_slide_can_advance.
    mov a, $A8
    and a, $9E
    bne local_slide_must_stop
local_slide_can_advance:
    .byte $80
    ret
local_slide_must_stop:
    clrc
    ret

; CONTINUATION_EXTENSION
vendor_read_poly_continuation_pitch:
    mov a, $0543+x
    mov $60, a
    mov a, $0544+x
    mov $61, a
    jmp vendor_apply_continuation_slide

; CONTINUATION_SLOT_BEFORE_PAIR_START
vendor_apply_continuation_slide:
    call vendor_start_continuation_slide
    jmp vendor_save_continuation_slide

; CONTINUATION_SLOT_BEFORE_REPEAT_TRAP
vendor_save_continuation_slide:
    .byte $C2,$1D            ; SET1 $1D.6: keep moving during the rest.
    jmp vendor_save_active_slide
