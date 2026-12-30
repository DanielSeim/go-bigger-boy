; SPDX-License-Identifier: GPL-3.0-or-later
; Scale the duration by the articulation fraction in score ticks. The
; A one-tick event holds until its successor. Longer events reserve
; the last two ticks for release where the duration permits.
vendor_gate_length:
    mov a, $30
    .byte $9C                  ; DEC A: one tick has no scheduled key-off.
    beq local_store_gate
    .byte $9C                  ; Reserve two ticks for release.
    beq local_minimum_gate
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
    mov a, #$01
local_store_gate:
    mov $40, a
    ret

; Fractions fitted to independently authored articulation sweeps.
vendor_gate_fractions:
    .byte $30,$64,$7D,$98,$B0,$CA,$E4,$FC
