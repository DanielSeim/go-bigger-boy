; SPDX-License-Identifier: GPL-3.0-or-later
; Scale the duration by the articulation fraction in score ticks. The
; gate reserves the last two ticks for release where the duration permits.
vendor_gate_length:
    mov a, $30
    cmp a, #$03
    bcc local_minimum_gate
    .byte $80,$a8,$02          ; SETC / SBC A,#2
    mov $40, a                ; Latest gate release for this event.
    mov a, $31
    xcn a
    and a, #$07
    mov x, a
    mov a, vendor_gate_fractions+x
    .byte $eb,$30,$cf,$dd      ; MOV Y,$30 / MUL YA / MOV A,Y
    beq local_minimum_gate
    cmp a, $40
    bcs local_gate_length_done
    mov $40, a
local_gate_length_done:
    ret
local_minimum_gate:
    mov $40, #$01
    ret

; Fractions fitted to independently authored articulation sweeps.
vendor_gate_fractions:
    .byte $30,$64,$7D,$98,$B0,$CA,$E4,$FC
