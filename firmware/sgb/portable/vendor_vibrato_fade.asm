; SPDX-License-Identifier: GPL-3.0-or-later
; The last eight bytes after the envelope records hold solo modulation state.
.org $07A0
vendor_vibrato_fade:
    mov a, $96
    bne vendor_bad
    mov a, $49
    .byte $c5,$f8,$05         ; MOV !$05F8,A: requested fade duration
    jmp vendor_track
vendor_reset_vibrato_fade:
    mov a, #$00
    .byte $c5,$f8,$05
    .byte $c5,$f9,$05         ; Remaining fade ticks
    ret
vendor_begin_vibrato_fade:
    mov a, $05F8
    .byte $c5,$f9,$05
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
