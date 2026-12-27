; SPDX-License-Identifier: GPL-3.0-or-later
vendor_mark_phrase_progress:
    mov a, $3D
    bne local_phrase_progress_done
    call vendor_record_timed_end
    mov a, $45
    bra vendor_set_phrase_progress
vendor_reset_phrase_progress:
    mov a, #$00
    mov $71, a
vendor_set_phrase_progress:
    .byte $c5,$f5,$4f         ; Index of the most recent phrase with a timed event.
local_phrase_progress_done:
    ret

.org $146C
vendor_record_timed_end:
    ; The phrase dispatcher stores the address just past the current word.
    .byte $FA,$22,$2A          ; MOV $2A,$22
    .byte $FA,$23,$2B          ; MOV $2B,$23
    ret
