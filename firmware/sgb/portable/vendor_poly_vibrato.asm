; SPDX-License-Identifier: GPL-3.0-or-later
; Per-voice settings are copied with the pending event. Live phase
; and delay remain separate so prefetch cannot alter a sounding note.
; These records span $0540–$05BF. Pitch envelopes and vibrato fade
; use the spare bytes of the pan records at $0480–$04FF.
.org $2810
vendor_save_vibrato_settings:
    mov a, $7E
    .byte $d5,$41,$05
    mov a, $7F
    .byte $d5,$42,$05
    ret
vendor_save_pending_vibrato:
    mov a, $7E
    .byte $d5,$4D,$05
    mov a, $7F
    .byte $d5,$4E,$05
    ret
vendor_load_pending_vibrato:
    mov a, $054D+x
    mov $7E, a
    mov a, $054E+x
    mov $7F, a
    ret
vendor_load_vibrato_settings:
    mov a, $0541+x
    mov $7E, a
    mov a, $0542+x
    mov $7F, a
    ret
vendor_save_vibrato_phase:
    mov x, $9A
    mov a, $62
    .byte $d5,$43,$05
    mov a, $63
    .byte $d5,$44,$05
    mov a, $64
    .byte $d5,$45,$05
    mov a, $65
    .byte $d5,$46,$05
    mov a, $68
    .byte $d5,$47,$05
    mov a, $6A
    .byte $d5,$48,$05
    ret
vendor_latch_vibrato_note:
    mov a, $7D
    .byte $d5,$49,$05
    mov a, $7E
    .byte $d5,$4a,$05
    mov a, $69
    .byte $d5,$4b,$05
    mov a, $05F8
    .byte $d5,$8e,$04
    call vendor_save_live_vibrato_fade
    jmp vendor_save_vibrato_phase
vendor_poly_vibrato_now:
    call vendor_rewind_voices
vendor_poly_vibrato_voice:
    mov a, $5B
    and a, $9E
    beq vendor_poly_vibrato_next
    mov a, $0549+x
    beq vendor_poly_vibrato_next
    mov $7D, a
    mov a, $054A+x
    mov $7E, a
    mov a, $054B+x
    mov $69, a
    call vendor_load_live_vibrato_fade
    mov a, $5A
    beq vendor_poly_vibrato_phase
    call vendor_vibrato_score_tick
    mov a, $69
    .byte $d5,$4b,$05
    call vendor_save_live_vibrato_fade
vendor_poly_vibrato_phase:
    mov a, $0543+x
    mov $62, a
    mov a, $0544+x
    mov $63, a
    mov a, $0545+x
    mov $64, a
    mov a, $0546+x
    mov $65, a
    mov a, $0547+x
    mov $68, a
    mov a, $0548+x
    mov $6A, a
    mov a, $A8
    and a, $9E
    bne vendor_poly_vibrato_next
    mov $42, #$00             ; Active note, never the prefetched event.
    call vendor_vibrato_pulse
    call vendor_save_vibrato_phase
vendor_poly_vibrato_next:
    call vendor_next_pattern_voice
    bcs vendor_poly_vibrato_voice
vendor_poly_vibrato_done:
    ret
