; SPDX-License-Identifier: GPL-3.0-or-later
; Delay zero applies the full-rate first triangle step at key-on.
; The temporary attenuation leaves the live pulse oscillator untouched.
vendor_publish_pitched_volume:
    mov a, $C1
    bne local_skip_tremolo_onset
    mov a, $96
    beq local_solo_onset_tremolo
    mov x, $9A
    mov a, $0102+x
    beq local_publish_steady_note
    .byte $fd                 ; MOV Y,A: depth.
    mov a, $0100+x
    bne local_publish_steady_note
    mov a, $0101+x
    bra local_tremolo_key_triangle
local_solo_onset_tremolo:
    mov a, $05FA
    bne local_publish_steady_note
    .byte $ec,$fc,$05         ; MOV Y,!$05FC.
    mov a, $05FB
local_tremolo_key_triangle:
    asl a
    bcc local_tremolo_key_magnitude
    .byte $48,$ff             ; Reflect the doubled unsigned phase.
local_tremolo_key_magnitude:
    .byte $cf,$dd             ; MUL YA / MOV A,Y.
    beq local_publish_steady_note
    .byte $48,$ff,$fd        ; Y = 255 - attenuation. Scale this before song gain.
    jmp vendor_scale_song_gain
local_publish_steady_note:
    jmp vendor_publish_volume
local_skip_tremolo_onset:
    ret
