; SPDX-License-Identifier: GPL-3.0-or-later
; Solo tremolo state at $05FA..05FE follows the envelope and vibrato records.
.org $15A0
vendor_tremolo_on:
    mov a, $96
    bne vendor_parse_poly_tremolo
    mov a, $49
    .byte $c5,$fa,$05         ; Delay before modulation
    call vendor_read
    .byte $c5,$fb,$05         ; Phase step per score tick
    call vendor_read
    .byte $c5,$fc,$05         ; Attenuation depth
    jmp vendor_track
vendor_tremolo_off:
    mov a, $96
    bne vendor_stop_poly_tremolo
    mov a, #$00
    .byte $c5,$fc,$05
    jmp vendor_track
vendor_reset_tremolo:
    mov a, #$00
    .byte $c5,$fc,$05,$c5,$fd,$05
    jmp vendor_reset_poly_mixer
vendor_begin_tremolo_note:
    mov a, $05FC
    beq local_tremolo_delay_done
    mov a, $42
    cmp a, #$C8
    bcs local_tremolo_delay_done
    jmp vendor_seed_solo_tremolo
vendor_tremolo_score_tick:
    mov a, $05FD
    beq local_tremolo_delay_done
    .byte $9c,$c5,$fd,$05
local_tremolo_delay_done:
    ret

.org $06D4
vendor_seed_solo_tremolo:
    mov a, $05FA
    .byte $c5,$fd,$05         ; Delay left for the sounding note.
    beq local_solo_tremolo_seed_live
    mov a, #$00
    bra local_store_solo_tremolo_seed
local_solo_tremolo_seed_live:
    ; KON already rendered the first full-rate phase of a zero-delay note.
    mov a, $05FB
local_store_solo_tremolo_seed:
    .byte $c5,$fe,$05
    ret

.org $1A90
vendor_tremolo_pulse:
    mov a, $9E
    and a, $9F
    bne local_tremolo_done   ; A resident effect owns this DSP voice.
    mov a, $05FC
    beq local_tremolo_pan_only
    mov a, $05FD
    cmp a, #$02               ; Note onset counts as the first delay step.
    bcs local_tremolo_pan_only
    jmp vendor_tremolo_solo_note
vendor_tremolo_oscillate:
    ; Advance by one full rate on score carry. Otherwise project the
    ; fraction for this timer count without changing the saved phase.
    mov a, $41
    clrc
    adc a, $32
    bcc local_solo_tremolo_fraction
    mov a, $05FB
    clrc
    .byte $85,$fe,$05,$c5,$fe,$05
    bra vendor_tremolo_render
local_solo_tremolo_fraction:
    .byte $ec,$fb,$05,$cf,$dd
    clrc
    .byte $85,$fe,$05
vendor_tremolo_render:
    ; Use the same triangle and mixer input as the key-on gain.
    asl a
    bcc local_tremolo_triangle
    .byte $48,$ff
local_tremolo_triangle:
    .byte $ec,$fc,$05,$cf,$dd
    .byte $48,$ff,$fd
    jmp vendor_scale_song_gain
local_tremolo_done:
    ret
local_tremolo_pan_only:
    jmp vendor_tremolo_select_pan
vendor_tremolo_solo_note:
    mov a, $42
    cmp a, #$C9
    beq local_tremolo_stop_at_rest
    jmp vendor_tremolo_oscillate
local_tremolo_stop_at_rest:
    jmp vendor_tremolo_select_pan
