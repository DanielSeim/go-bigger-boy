; SPDX-License-Identifier: GPL-3.0-or-later
; $4FF6 is the playing-mask. Each slot at $0100+voice*16 contains
; parser delay, rate and depth followed by live delay, rate, depth and phase.
; The upper eight bytes hold queued tempo and song gain parameters.
vendor_parse_poly_tremolo:
    mov x, $9A
    mov a, $49
    .byte $d5,$00,$01
    call vendor_read
    mov x, $9A
    .byte $d5,$01,$01
    call vendor_read
    mov x, $9A
    .byte $d5,$02,$01
    jmp vendor_track

vendor_stop_poly_tremolo:
    mov x, $9A
    mov a, #$00
    .byte $d5,$02,$01
    jmp vendor_track

vendor_reset_poly_tremolo:
    mov a, #$00
    .byte $c5,$f6,$4f
    .byte $cd,$00
local_clear_tremolo_slot:
    mov a, #$00
    .byte $d5,$02,$01
    mov a, x
    clrc
    adc a, #$10
    mov x, a
    bpl local_clear_tremolo_slot
    ret

vendor_latch_poly_tremolo:
    mov x, $9A
    mov a, $9E
    .byte $4e,$f6,$4f         ; TCLR1 !$4FF6.
    mov a, $0102+x
    beq local_poly_tremolo_latched
    .byte $d5,$05,$01
    mov a, $0101+x
    .byte $d5,$04,$01
    mov a, $0100+x
    .byte $d5,$03,$01
    bne local_seed_delayed_tremolo
    mov a, $0101+x            ; Use the same opening phase already mixed at KON.
    bra local_save_tremolo_phase
local_seed_delayed_tremolo:
    mov a, #$00
local_save_tremolo_phase:
    .byte $d5,$06,$01
    mov a, $9E
    .byte $0e,$f6,$4f         ; TSET1 !$4FF6.
local_poly_tremolo_latched:
    ret

vendor_tick_poly_tremolo:
    mov a, $4FF6
    beq local_poly_tremolo_latched
    call vendor_rewind_voices
local_tick_tremolo_voice:
    mov a, $4FF6
    and a, $9E
    beq local_tick_tremolo_next
    mov a, $0103+x
    beq local_tick_tremolo_next
    .byte $9c,$d5,$03,$01
local_tick_tremolo_next:
    call vendor_next_pattern_voice
    bcs local_tick_tremolo_voice
    ret

vendor_poly_volume_pulse:
    ; Pan and tremolo share one publication per voice and timer read.
    mov a, $4FF6
    or a, $5C
    beq local_poly_tremolo_latched
    call vendor_rewind_voices
local_poly_tremolo_voice:
    mov a, $5C
    and a, $9E
    beq local_poly_tremolo_steady_pan
    call vendor_advance_poly_pan
    mov a, $3e
    bne local_poly_tremolo_steady_pan
    mov a, $9F
    .byte $48,$ff
    and a, $8F
    and a, $9E
    beq local_poly_tremolo_steady_pan
    call vendor_project_poly_pan
    bra local_poly_tremolo_apply
local_poly_tremolo_steady_pan:
    mov a, $2707+x
    mov $33, a
local_poly_tremolo_apply:
    mov a, $4FF6
    and a, $9E
    and a, $8F
    beq local_poly_tremolo_plain
    mov a, $9F
    or a, $A8
    and a, $9E
    bne local_poly_tremolo_plain
    mov a, $0103+x
    cmp a, #$02               ; Same onset step as the solo delay.
    bcs local_poly_tremolo_plain
    ; Commit the oscillator only on score carry. The last count can
    ; publish a projected phase without altering the voice's state.
    mov a, $41
    clrc
    adc a, $32
    .byte $fd
    mov a, $0104+x
    bcc local_poly_tremolo_fraction
    clrc
    .byte $95,$06,$01
    .byte $d5,$06,$01
    bra local_poly_tremolo_pending
local_poly_tremolo_fraction:
    .byte $cf,$dd
    clrc
    .byte $95,$06,$01
local_poly_tremolo_pending:
    mov $4C, a                ; Render-only scratch, shared with pitch setup.
    mov a, $3e
    beq local_poly_tremolo_publish
    mov a, $5C
    and a, $9E
    bne local_poly_tremolo_next
local_poly_tremolo_publish:
    call vendor_render_poly_tremolo
    bra local_poly_tremolo_next
local_poly_tremolo_plain:
    mov a, $4D
    bpl local_poly_tremolo_next
    call vendor_publish_pan_at_position
local_poly_tremolo_next:
    mov $4D, #$00
    call vendor_next_pattern_voice
    bcs local_poly_tremolo_voice
    ret

vendor_load_poly_mix:
    mov a, $2706+x
    mov $31, a
    mov a, $2708+x
    mov $34, a
    mov a, $2709+x
    mov $36, a
    mov a, $270C+x
    mov $B7, a
    ret

vendor_render_poly_tremolo:
    mov a, $0105+x
    .byte $c5,$fc,$05
    call vendor_load_poly_mix
    mov a, $4C
    jmp vendor_tremolo_render
