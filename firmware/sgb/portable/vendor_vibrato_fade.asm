; SPDX-License-Identifier: GPL-3.0-or-later
; Each voice retains its configured duration even while its vibrato is off.
; Record offsets 13–15 at $0480+voice*16 hold the configured duration,
; the sounding note's duration and its remaining ticks.
.org $07A0
vendor_vibrato_fade:
    mov x, $9A
    mov a, $49
    .byte $d5,$8d,$04         ; MOV !$048D+X,A: configured fade duration
    jmp vendor_track
vendor_begin_vibrato_fade:
    mov x, $9A
    mov a, $048D+x
    .byte $c5,$f8,$05,$c5,$f9,$05
    ret
vendor_vibrato_fade_tick:
    mov a, $05F9
    beq local_fade_idle
    .byte $9c,$c5,$f9,$05     ; DEC A / MOV !$05F9,A
local_fade_idle:
    ret
vendor_vibrato_fade_position:
    ; Scale the triangle by elapsed / duration. A zero duration uses the
    ; full triangle, as does a fade that has reached its final depth.
    mov $66, a
    mov a, $05F9
    beq local_fade_full_depth
    mov $67, a
    mov a, $05F8
    .byte $5d,$80,$a4,$67     ; MOV X,A / SETC / SBC A,$67
    .byte $eb,$66,$cf,$9e     ; MOV Y,$66 / MUL YA / DIV YA,X
    ret
local_fade_full_depth:
    mov a, $66
    ret

.org $2984
vendor_save_live_vibrato_fade:
    mov a, $05F9
    .byte $d5,$8f,$04
    ret
vendor_load_live_vibrato_fade:
    mov a, $048E+x
    .byte $c5,$f8,$05
    mov a, $048F+x
    .byte $c5,$f9,$05
    ret
