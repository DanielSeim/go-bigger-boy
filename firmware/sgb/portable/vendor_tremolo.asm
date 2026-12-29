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
    mov a, #$00
    .byte $c5,$fe,$05
    mov a, $05FA
    .byte $c5,$fd,$05         ; Delay left for the sounding note
    ret
vendor_tremolo_score_tick:
    mov a, $05FD
    beq local_tremolo_delay_done
    .byte $9c,$c5,$fd,$05
local_tremolo_delay_done:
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
    mov a, $42
    cmp a, #$C9
    beq local_tremolo_pan_only
vendor_tremolo_oscillate:
    mov a, $05FB
    .byte $eb,$32,$cf,$dd     ; MOV Y,$32 / MUL YA / MOV A,Y
    clrc
    .byte $85,$fe,$05         ; ADC A,!$05FE
    .byte $c5,$fe,$05         ; Phase advances on each SPC timer pulse.
vendor_tremolo_render:
    bpl local_tremolo_triangle
    .byte $48,$ff
local_tremolo_triangle:
    .byte $1c,$ec,$fc,$05,$cf,$dd ; ASL A / MOV Y,!$05FC / MUL YA / MOV A,Y
    .byte $48,$ff,$fd       ; Apply attenuation before squaring total gain.
    mov a, $34
    .byte $2d                 ; PUSH A: keep the unmodulated channel volume.
    .byte $cf,$dd
    mov $34, a
    call vendor_publish_volume
    .byte $ae                 ; POP A
    mov $34, a
local_tremolo_done:
    ret
local_tremolo_pan_only:
    jmp vendor_tremolo_select_pan
