; SPDX-License-Identifier: GPL-3.0-or-later
; Calls retain duration/articulation and replace the voice's return record.
; A zero count enters the target without retaining a return. Its terminator
; ends the track. Reads remain bounded even when the target calls itself.
.org $1a40
vendor_call_enter:
    mov a, $49
    mov $91, a
    call vendor_read
    mov $92, a
    call vendor_read
    mov $90, a
    .byte $BA,$20,$DA,$93     ; Save the current cursor as the return address.
vendor_call_repeat:
    .byte $BA,$91,$DA,$20     ; Load the call target as the new cursor.
    jmp vendor_track

vendor_call_return:
    mov a, $90
    beq vendor_pattern_done
    dec $90
    bne local_repeat_call_admitted
    .byte $BA,$93,$DA,$20     ; Restore the cursor from the return address.
    jmp vendor_track

local_repeat_call_admitted:
    call vendor_allow_finite_call_reads
    bra vendor_call_repeat

vendor_allow_finite_call_reads:
    ; Only a completed callee that still has repetitions can unlock the
    ; extra allowance. One unlock per pass also bounds adversarial calls
    ; that keep replacing each other's countdowns.
    .byte $13,$EE,$01         ; BBC $EE.0, +1
    ret
    .byte $02,$EE             ; SET1 $EE.0
    ; A wide phrase traversal may already have the larger allowance.
    ; Set a floor and retain the low byte, with no overflow or refill
    ; beyond the first completed finite callee.
    .byte $E2,$29             ; SET1 $29.7: preserve any wide allowance.
    ret
