; SPDX-License-Identifier: GPL-3.0-or-later
; $4FF6 is the playing-mask. Each slot at $5CA0+voice*16 contains
; parser delay, rate and depth followed by live delay, rate, depth and phase.
; The upper eight bytes hold queued tempo and song gain parameters.
vendor_parse_poly_tremolo:
    mov x, $9A
    mov a, $49
    .byte $d5,$A0,$5c
    call vendor_read
    mov x, $9A
    .byte $d5,$A1,$5c
    call vendor_read
    mov x, $9A
    .byte $d5,$A2,$5c
    jmp vendor_track

vendor_stop_poly_tremolo:
    mov x, $9A
    mov a, #$00
    .byte $d5,$A2,$5c
    jmp vendor_track

vendor_reset_poly_tremolo:
    mov a, #$00
    .byte $c5,$f6,$4f
    .byte $cd,$00
local_clear_tremolo_slot:
    mov a, #$00
    .byte $d5,$A2,$5c
    mov a, x
    clrc
    adc a, #$10
    mov x, a
    bpl local_clear_tremolo_slot
    ret

vendor_latch_poly_tremolo:
    mov x, $9A
    mov a, $9E
    .byte $48,$ff,$25,$f6,$4f,$c5,$f6,$4f
    mov a, $5CA2+x
    beq local_poly_tremolo_latched
    .byte $d5,$A5,$5c
    mov a, $5CA1+x
    .byte $d5,$A4,$5c
    mov a, $5CA0+x
    .byte $d5,$A3,$5c
    mov a, #$00
    .byte $d5,$A6,$5c
    mov a, $4FF6
    or a, $9E
    .byte $c5,$f6,$4f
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
    mov a, $5CA3+x
    beq local_tick_tremolo_next
    .byte $9c,$d5,$A3,$5c
local_tick_tremolo_next:
    call vendor_next_pattern_voice
    bcs local_tick_tremolo_voice
    ret

vendor_poly_volume_pulse:
    mov a, $5C
    beq local_poly_tremolo_pulse
    call vendor_poly_pan_pulse
local_poly_tremolo_pulse:
    mov a, $4FF6
    beq local_poly_tremolo_latched
    call vendor_rewind_voices
local_poly_tremolo_voice:
    mov a, $4FF6
    and a, $9E
    and a, $8F
    beq local_poly_tremolo_next
    mov a, $9F
    or a, $A8
    and a, $9E
    bne local_poly_tremolo_next
    mov a, $5CA3+x
    cmp a, #$02               ; Same onset step as the solo delay.
    bcs local_poly_tremolo_next
    mov a, $5CA4+x
    .byte $c5,$fb,$05
    mov a, $5CA5+x
    .byte $c5,$fc,$05
    mov a, $5CA6+x
    .byte $c5,$fe,$05
    mov a, $2707+x
    mov $33, a
    mov a, $2706+x
    mov $31, a
    mov a, $2708+x
    mov $34, a
    mov a, $2709+x
    mov $36, a
    mov a, $270C+x
    mov $B7, a
    call vendor_tremolo_oscillate
    mov x, $9A
    mov a, $05FE
    .byte $d5,$A6,$5c
local_poly_tremolo_next:
    call vendor_next_pattern_voice
    bcs local_poly_tremolo_voice
    ret
