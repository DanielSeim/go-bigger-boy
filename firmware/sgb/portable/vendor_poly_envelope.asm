; SPDX-License-Identifier: GPL-3.0-or-later
; Each sounding voice has its own pitch envelope trajectory. The parser
; can prefetch F1/F2/F3 without changing that trajectory.
; $4F87 holds the active mask. Sixteen-byte slots beginning at $4B90
; hold the fields from $13 through $1D used by the solo interpolator.
; Offsets 11–13 hold a prefetched F9 delay, duration and destination.
; Offset 15 holds the queued target high byte after note setup.
vendor_prepare_poly_envelope:
    mov a, $9E
    .byte $4e,$87,$4f         ; TCLR1 !$4F87: clear this voice's bit.
    mov x, $9A
    call vendor_clear_queued_slide
    mov a, $5E
    beq local_poly_envelope_idle
    mov a, $4B9B+x
    mov $14, a
    mov a, $4B9C+x
    mov $15, a
    mov a, $4B9D+x
    mov $16, a
    call vendor_queue_slide_after_envelope
    mov a, $15
    beq local_poly_envelope_idle
vendor_save_active_slide:
    mov a, $9E
    .byte $0e,$87,$4f         ; TSET1 !$4F87: activate this voice's ramp.
    jmp vendor_save_poly_envelope

vendor_poly_pitch_now:
    mov a, $4F87
    beq local_poly_vibrato
    call vendor_tick_poly_envelopes
local_poly_vibrato:
    mov a, $5B
    beq local_poly_envelope_idle
    jmp vendor_poly_vibrato_now
local_poly_envelope_idle:
    ret

vendor_tick_poly_envelopes:
    call vendor_rewind_voices
local_poly_envelope_voice:
    mov a, $4F87
    and a, $9E
    beq local_poly_envelope_next
    mov a, $9F
    and a, $9E
    bne local_poly_envelope_stop
    ; A gate release leaves the pitch trajectory running. Only a
    ; resident effect's ownership suppresses the score's DSP writes.
    call vendor_load_poly_envelope
    mov a, $5A
    beq local_poly_project_envelope
    mov a, $14
    beq local_poly_envelope_step
    dec $14
    bra local_poly_envelope_save
local_poly_envelope_step:
    call vendor_slide_score_tick
    bra local_poly_envelope_save
local_poly_project_envelope:
    mov a, $1D
    bpl local_poly_envelope_next
    mov a, $41
    call vendor_maybe_project_pitch_slide
    bra local_poly_envelope_next
local_poly_envelope_save:
    mov a, $15
    beq local_poly_envelope_stop
    call vendor_save_poly_envelope
    bra local_poly_envelope_next
local_poly_envelope_stop:
    mov a, $9E
    .byte $4e,$87,$4f         ; TCLR1 !$4F87.
local_poly_envelope_next:
    call vendor_next_pattern_voice
    bcs local_poly_envelope_voice
    ret

vendor_publish_poly_envelope:
    mov x, $9A
    mov a, $17
    .byte $d5,$43,$05         ; Pitch underneath the active vibrato
    mov a, $18
    .byte $d5,$44,$05
    mov a, $0549+x
    beq local_poly_envelope_publish
    mov a, $054B+x
    beq local_slide_idle
local_poly_envelope_publish:
    jmp vendor_write_slide_pitch

local_slide_idle:
    ret
vendor_prefetch_poly_slide:
    call vendor_read_note_slide
    mov x, $9A
    mov a, $15
    .byte $D5,$9C,$4B
    beq local_slide_idle
    mov a, $14
    .byte $D5,$9B,$4B
    mov a, $16
    .byte $D5,$9D,$4B
    ret

vendor_load_poly_envelope:
    .byte $8d,$13             ; MOV Y,#$13.
local_load_envelope_byte:
    mov a, $4B90+x
    .byte $d6,$00,$00,$3d,$fc ; MOV !$0000+Y,A / INC X / INC Y.
    .byte $ad,$1e              ; CMP Y,#$1E.
    bne local_load_envelope_byte
    ret

; Leave room to service live pitch ramps between score carries. A
; duration expiry needs the next event and a gate expiry needs to know
; whether the next event ties the current note. Check every populated
; slot so events due together still reach the same key-on.
vendor_prefetch_on_due_edge:
    mov a, $A9
    beq local_prefetch_no_time
    mov a, $4F87
    beq local_prefetch_carry_batch
    call vendor_rewind_voices
local_seek_carry_deadline:
    mov a, $268D+x
    cmp a, #$02
    bcc local_prefetch_carry_batch
    mov a, $268E+x
    cmp a, #$01
    beq local_prefetch_carry_batch
    call vendor_next_pattern_voice
    bcs local_seek_carry_deadline
    ; No gate or duration expires during this carry. Advance the live
    ; mixer without waiting for the deferred parser work.
    call vendor_tick_live_mix
    call vendor_tick_poly_pattern
    clrc                     ; $A9 still identifies unparsed successors.
    ret
local_prefetch_carry_batch:
    call vendor_duet_prefetch
local_prefetch_no_time:
    call vendor_tick_poly_pattern
    ; The due mask now distinguishes cancellations eligible on this carry
    ; from prefetched effects for later events.
    call vendor_tick_ready_mix
    .byte $80                ; SETC: $A9 identifies ready events.
    ret

; SERVICE_OPENING_VOICE
vendor_service_due_voice:
    ; Advance the iterator first. The last voice goes straight to key-on.
    ; A resident opening has no running score clock yet and can accrue
    ; multiple Timer 2 periods during voice setup. Once armed, keep the
    ; normal mixer service points so live echo fades keep their phase.
    call vendor_next_pan_voice
    bcc local_due_voice_return
    bbs0 $4F, local_due_voice_return
    call vendor_effect_clock
    .byte $80                ; SETC: advancing the iterator found a voice.
local_due_voice_return:
    ret

; SAVE_POLY_ENVELOPE
vendor_save_poly_envelope:
    mov x, $9A
    ; Copy the contiguous working bytes into this voice's unchanged slot.
    .byte $8d,$13             ; MOV Y,#$13.
local_save_envelope_byte:
    .byte $f6,$00,$00          ; MOV A,!$0000+Y.
    .byte $d5,$90,$4b,$3d,$fc ; MOV !$4B90+X,A / INC X / INC Y.
    .byte $ad,$1e              ; CMP Y,#$1E.
    bne local_save_envelope_byte
    ret
