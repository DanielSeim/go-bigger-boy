; SPDX-License-Identifier: GPL-3.0-or-later
; Each sounding voice has its own pitch envelope trajectory. The parser
; can prefetch F1/F2/F3 without changing that trajectory.
; $4F87 holds the active mask. Sixteen-byte slots beginning at $4B90
; hold the fields from $13 through $1D used by the solo interpolator.
; Offsets 11–13 hold a prefetched F9 delay, duration and destination.
; Offset 14 distinguishes a zero-duration F9 from an absent event.
vendor_prepare_poly_envelope:
    mov a, $5E
    beq local_poly_envelope_idle
    mov a, $9E
    .byte $48,$ff
    .byte $25,$87,$4f         ; AND A,!$4F87
    .byte $c5,$87,$4f
    mov $15, #$00
    mov x, $9A
    mov a, $4B9E+x
    beq local_poly_use_envelope
    mov a, $4B9B+x
    mov $14, a
    mov a, $4B9C+x
    mov $15, a
    mov a, $4B9D+x
    mov $16, a
    call vendor_play_pitch_slide
    bra local_poly_envelope_prepared
local_poly_use_envelope:
    call vendor_prepare_pitch_envelope
local_poly_envelope_prepared:
    mov a, $15
    beq local_poly_envelope_idle
    mov a, $4F87
    or a, $9E
    .byte $c5,$87,$4f
vendor_save_poly_envelope:
    mov x, $9A
    ; Copy the contiguous working bytes into this voice's unchanged slot.
    .byte $8d,$13             ; MOV Y,#$13.
local_save_envelope_byte:
    .byte $f6,$00,$00          ; MOV A,!$0000+Y.
    .byte $d5,$90,$4b,$3d,$fc ; MOV !$4B90+X,A / INC X / INC Y.
    .byte $ad,$1e              ; CMP Y,#$1E.
    bne local_save_envelope_byte
    mov x, $9A
local_poly_envelope_idle:
    ret

vendor_poly_pitch_now:
    mov a, $5A
    beq local_poly_vibrato
    mov a, $4F87
    beq local_poly_vibrato
    call vendor_tick_poly_envelopes
local_poly_vibrato:
    mov a, $5B
    beq local_poly_envelope_idle
    jmp vendor_poly_vibrato_now

vendor_tick_poly_envelopes:
    call vendor_rewind_voices
local_poly_envelope_voice:
    mov a, $4F87
    and a, $9E
    beq local_poly_envelope_next
    mov a, $A8
    or a, $9F
    and a, $9E
    bne local_poly_envelope_stop
    .byte $8d,$13             ; MOV Y,#$13.
local_load_envelope_byte:
    mov a, $4B90+x
    .byte $d6,$00,$00,$3d,$fc ; MOV !$0000+Y,A / INC X / INC Y.
    .byte $ad,$1e              ; CMP Y,#$1E.
    bne local_load_envelope_byte
    mov x, $9A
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
    .byte $48,$ff,$25,$87,$4f,$c5,$87,$4f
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
    mov x, $9A
    mov a, #$00
    .byte $d5,$9e,$4b
    mov a, $21
    cmp a, $27
    bcc local_poly_slide_peek
    bne local_slide_idle
    mov a, $20
    cmp a, $26
    bcs local_slide_idle
local_poly_slide_peek:
    .byte $8d,$00,$f7,$20      ; MOV Y,#0 / MOV A,[$20]+Y
    cmp a, #$F9
    bne local_slide_idle
    call vendor_read
    call vendor_read
    mov x, $9A
    .byte $d5,$9b,$4b
    call vendor_read
    mov x, $9A
    .byte $d5,$9c,$4b
    call vendor_read
    cmp a, #$80
    bcc vendor_bad
    cmp a, #$C8
    bcs vendor_bad
    mov x, $9A
    .byte $d5,$9d,$4b
    mov a, #$01
    .byte $d5,$9e,$4b
    mov $5E, #$01
    ret
