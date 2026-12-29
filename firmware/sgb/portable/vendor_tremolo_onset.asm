; SPDX-License-Identifier: GPL-3.0-or-later
; Delay zero applies the full-rate first triangle step at key-on.
; The temporary attenuation leaves the live pulse oscillator untouched.
vendor_publish_pitched_volume:
    mov a, $C1
    bne local_skip_tremolo_onset
    mov a, $96
    beq local_solo_onset_tremolo
    mov x, $9A
    mov a, $5D22+x
    beq local_publish_steady_note
    .byte $fd                 ; MOV Y,A: depth.
    mov a, $5D20+x
    bne local_publish_steady_note
    mov a, $5D21+x
    bra local_tremolo_key_triangle
local_solo_onset_tremolo:
    mov a, $05FA
    bne local_publish_steady_note
    .byte $ec,$fc,$05         ; MOV Y,!$05FC.
    mov a, $05FB
local_tremolo_key_triangle:
    bpl local_tremolo_key_magnitude
    .byte $48,$ff
local_tremolo_key_magnitude:
    .byte $1c,$cf,$dd         ; ASL A / MUL YA / MOV A,Y.
    beq local_publish_steady_note
    .byte $48,$ff,$bc,$fd     ; Y = 256 - nonzero attenuation.
    mov a, $34
    .byte $2d,$cf,$dd         ; Save base voice level, multiply and take high byte.
    mov $34, a
    call vendor_publish_volume
    .byte $ae
    mov $34, a
    ret
local_publish_steady_note:
    jmp vendor_publish_volume
local_skip_tremolo_onset:
    ret
