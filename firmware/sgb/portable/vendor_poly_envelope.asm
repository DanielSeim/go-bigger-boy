; SPDX-License-Identifier: GPL-3.0-or-later
; Each sounding voice has its own pitch envelope trajectory. The parser
; can prefetch F1/F2/F3 without changing that trajectory.
; $5E00 holds the active mask. Sixteen-byte slots beginning at $5E10
; hold the fields from $13 through $1D used by the solo interpolator.
vendor_prepare_poly_envelope:
    mov a, $5E
    beq vendor_poly_envelope_idle
    mov a, $9E
    .byte $48,$ff
    .byte $25,$00,$5e         ; AND A,!$5E00
    .byte $c5,$00,$5e
    mov $15, #$00
    call vendor_prepare_pitch_envelope
    mov a, $15
    beq vendor_poly_envelope_idle
    mov a, $5E00
    or a, $9E
    .byte $c5,$00,$5e
vendor_save_poly_envelope:
    mov x, $9A
    ; STORE_FIELDS
vendor_poly_envelope_idle:
    ret

vendor_poly_pitch_now:
    mov a, $5A
    beq local_poly_vibrato
    mov a, $5E00
    beq local_poly_vibrato
    call vendor_tick_poly_envelopes
local_poly_vibrato:
    mov a, $5B
    beq vendor_poly_envelope_idle
    jmp vendor_poly_vibrato_now

vendor_tick_poly_envelopes:
    call vendor_rewind_voices
local_poly_envelope_voice:
    mov a, $5E00
    and a, $9E
    beq local_poly_envelope_next
    mov a, $A8
    or a, $9F
    and a, $9E
    bne local_poly_envelope_stop
    ; LOAD_FIELDS
    mov a, $14
    beq local_poly_envelope_step
    dec $14
    bra local_poly_envelope_save
local_poly_envelope_step:
    call vendor_slide_score_tick
local_poly_envelope_save:
    call vendor_save_poly_envelope
    mov a, $15
    bne local_poly_envelope_next
local_poly_envelope_stop:
    mov a, $9E
    .byte $48,$ff,$25,$00,$5e,$c5,$00,$5e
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
    beq vendor_poly_envelope_idle
local_poly_envelope_publish:
    jmp vendor_write_slide_pitch
