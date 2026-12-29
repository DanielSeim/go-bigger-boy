; SPDX-License-Identifier: GPL-3.0-or-later
; Parse and interpolate a pitched note's persistent envelope and optional
; following F9. Pitch values include the current instrument's tuning.
; $1D bit 0 selects a descending ramp. Bit 6 selects semitone coordinates
; and bit 7 enables intermediate writes between committed score ticks.
; Bit 5 records the first solo projection of the timer batch.
.org $0E64
vendor_prepare_pitch_slide:
    call vendor_read_note_slide
    mov a, $3d
    beq local_validate_slide_done
    mov x, $9A
    call vendor_clear_queued_slide
    mov a, $5E
    beq local_note_slide_done
    jmp vendor_queue_slide_after_envelope
local_validate_slide_done:
    mov $15, #$00
local_note_slide_done:
    ret

; Shared by silent validation and both playback schedulers. A zero
; duration and an absent command both leave the envelope as the only ramp.
vendor_read_note_slide:
    mov $15, #$00
    .byte $BA,$20,$5A,$26     ; MOVW YA,$20 / CMPW YA,$26
    bcs local_note_slide_done
    .byte $8d,$00,$f7,$20     ; MOV Y,#0 / MOV A,[$20]+Y
    cmp a, #$F9
    bne local_note_slide_done
    call vendor_read
    call vendor_read
    mov $14, a
    call vendor_read
    mov $15, a
    call vendor_read
    cmp a, #$80
    bcc vendor_bad
    cmp a, #$C8
    bcs vendor_bad
    mov $16, a
    mov $5E, #$01
    ret

vendor_play_pitch_slide:
    call vendor_find_slide_target
    call vendor_begin_vibrato
    mov $1E, #$00
vendor_calculate_slide_step:
    .byte $BA,$19,$9A,$17     ; MOVW YA,$19 / SUBW YA,$17
    mov $1D, #$00
    bcs local_positive_slide
    inc $1D
    .byte $DA,$1B,$E8,$00,$8D,$00,$9A,$1B ; Negate the signed distance.
local_positive_slide:
    mov $1B, a
    mov x, $15
    .byte $DD,$8D,$00,$9E    ; MOV A,Y / MOV Y,#0 / DIV YA,X.
    mov $13, a
    mov a, $1B
    .byte $9E
    mov $1C, a
    ret

vendor_find_slide_target:
    .byte $BA,$60,$DA,$17     ; MOVW YA,$60 / MOVW $17,YA.
    call vendor_compute_slide_target
    .byte $DA,$19             ; MOVW $19,YA.
    .byte $BA,$17,$DA,$60     ; Keep the original note as the vibrato base.
    ret

vendor_compute_slide_target:
    mov a, $42
    .byte $2d                 ; PUSH A
    mov a, $16
    mov $42, a
    call vendor_slide_pitch_value
    .byte $ae                 ; POP A
    mov $42, a
    .byte $BA,$60             ; Return the target without changing the ramp.
    ret
local_slide_done:
    ret

vendor_pitch_slide_pulse:
    bbc5 $1D, local_solo_advance_phase
    .byte $B2,$1D            ; CLR1 $1D.5.
local_solo_project_phase:
    bbc7 $1D, local_slide_done
    mov a, $1E
    jmp vendor_maybe_project_pitch_slide
local_solo_advance_phase:
    mov a, $32
    clrc
    adc a, $1E
    mov $1E, a
    bcc local_solo_project_phase
local_solo_slide_carry:
    mov a, $14
    beq local_slide_score_tick
    dec $14
    ret
vendor_slide_score_tick:
local_slide_score_tick:
    dec $15
    beq local_slide_final
    mov a, $1C
    .byte $EB,$13
    jmp vendor_step_slide_pitch
local_slide_final:
    .byte $BA,$19,$DA,$17    ; Publish the endpoint before the next ramp.
    mov x, $9A
    call vendor_start_queued_slide
    jmp vendor_publish_slide_pitch
vendor_publish_slide_value:
    mov a, $96
    beq local_publish_solo_slide
    jmp vendor_publish_poly_envelope
local_publish_solo_slide:
    .byte $fa,$17,$62,$fa,$18,$63
    mov a, $9E
    and a, $9F
    bne local_slide_done
    mov a, $7D
    beq local_slide_dsp
    mov a, $69
    beq local_slide_done      ; The vibrato pulse publishes the combined pitch.
local_slide_dsp:
vendor_write_slide_pitch:
    mov a, #$22
    call vendor_select_voice
    mov a, $17
    mov $f3, a
    inc $f2
    mov a, $18
    mov $f3, a
    ret
vendor_slide_pitch_value:
    call vendor_base_pitch
    .byte $13,$54,$0F         ; BBC $54.0, +15: no uploaded instruments.
    call vendor_is_uploaded_instrument
    bcc local_slide_resident
    call vendor_tuned_pitch
    .byte $fa,$66,$60,$fa,$67,$61
    ret
local_slide_resident:
    ret
