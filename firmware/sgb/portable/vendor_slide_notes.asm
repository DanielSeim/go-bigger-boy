; SPDX-License-Identifier: GPL-3.0-or-later
; An F9 attached to a pitched onset can start from an exact note.
; Keep that ramp in 8.8 semitone coordinates until the DSP write.
; An existing envelope or continuation still hands over a DSP pitch.
; SLIDE_NOTE_ONSET
vendor_play_note_slide:
    mov a, $42
    call vendor_checked_slide_index
    bcs local_note_slide_linear
    mov $18, a
    mov a, $16
    call vendor_checked_slide_index
    bcs local_note_slide_linear
    mov $1A, a
    mov a, #$00
    mov $17, a
    mov $19, a
    jmp vendor_set_note_slide
local_note_slide_linear:
    jmp vendor_play_pitch_slide

; SLIDE_NOTE_RENDER
vendor_step_slide_pitch:
    call vendor_step_pitch

vendor_publish_slide_pitch:
    .byte $C3,$1D,$03        ; BBS $1D.6, +3: convert semitone coordinates.
    jmp vendor_publish_slide_value
vendor_publish_note_slide:
    .byte $BA,$17,$2D,$6D    ; Preserve the trajectory position.
    call vendor_convert_slide_pitch
    call vendor_publish_slide_value
    jmp vendor_restore_slide_position

vendor_convert_slide_pitch:
    mov x, $9A
    mov a, $4E9A+x
    ; Only the note's integer/fractional position changes between writes.
    mov x, $18
    call vendor_offset_pitch_index
    clrc
    adc a, $17
    bcc local_slide_note_fraction
    .byte $3D                ; INC X
local_slide_note_fraction:
    jmp vendor_scale_note_slide

; SLIDE_NOTE_TUNING
; $4E9A–$4E9C+voice*16 hold this ramp's fine tune and tuning word.
vendor_latch_slide_tuning:
    .byte $E8,$00,$8D,$04,$DA,$56 ; MOVW $56,YA: unit tuning.
    .byte $13,$54,$03        ; BBC $54.0, +3: no uploaded instruments.
    call vendor_is_uploaded_instrument
    mov x, $9A
    mov a, $9C
    .byte $D5,$9A,$4E
    mov a, $56
    .byte $D5,$9B,$4E
    mov a, $57
    .byte $D5,$9C,$4E
    ret

; SLIDE_NOTE_BASE
vendor_base_pitch:
    call vendor_pitch_index
    mov x, a
    mov a, $9C
    call vendor_offset_pitch_index
    jmp vendor_pitch_at_fraction

vendor_checked_slide_index:
    call vendor_pitch_event_index
    and a, #$7F
    cmp a, #$54
    ret

; SLIDE_NOTE_SCALE
vendor_scale_note_slide:
    call vendor_pitch_at_fraction
    mov x, $9A
    mov a, $4E9B+x
    mov $56, a
    mov a, $4E9C+x
    mov $57, a
    call vendor_tuned_pitch
    jmp vendor_apply_slide_tuning

; SLIDE_NOTE_HANDOFF

vendor_install_queued_slide:
    mov $15, a
    .byte $D3,$1D,$05        ; BBC $1D.6, +5: already in DSP pitch units.
    call vendor_convert_slide_pitch
    mov x, $9A
    jmp vendor_install_queued_pitch

; SLIDE_NOTE_QUEUED_PITCH
vendor_install_queued_pitch:
    call vendor_clear_queued_slide
    mov a, $270E+x
    mov $14, a
    jmp vendor_load_queued_target

; SLIDE_NOTE_TARGET
vendor_load_queued_target:
    mov a, $270F+x
    mov $19, a
    mov a, $4B9F+x
    mov $1A, a
    jmp vendor_calculate_slide_step

; SLIDE_NOTE_APPLY
vendor_apply_slide_tuning:
    .byte $BA,$66,$DA,$17
    ret

; SLIDE_NOTE_START
vendor_set_note_slide:
    call vendor_calculate_slide_step
    .byte $C2,$1D            ; SET1 $1D.6: semitone coordinates.
    jmp vendor_reset_note_slide_phase

; SLIDE_NOTE_CLEAR
vendor_reset_note_slide_phase:
    jmp vendor_prepare_note_slide_phase

; SLIDE_NOTE_SOLO_PHASE
vendor_prepare_note_slide_phase:
    mov $1E, #$00
    mov a, $96
    bne local_note_slide_latch
    mov a, $41
    bbc1 $4F, local_note_slide_phase_ready
    mov a, $32
    asl a
    .byte $A2,$1D            ; SET1 $1D.5: publish this phase before stepping the ramp.
local_note_slide_phase_ready:
    mov $1E, a
local_note_slide_latch:
    jmp vendor_latch_slide_tuning
