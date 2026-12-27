; SPDX-License-Identifier: GPL-3.0-or-later
; Called after resolving the gate cursor to a RAM span. X is already saved.
vendor_load_tie_base:
    mov x, a
    mov a, vendor_tie_bases_low+x
    mov $2C, a
    mov a, vendor_tie_bases_high+x
    mov $2D, a
    ret

vendor_mark_phrase_progress:
    mov a, $3D
    bne local_phrase_progress_done
    mov a, $45
    bra vendor_set_phrase_progress
vendor_clear_phrase_progress:
    mov a, #$00
    mov $71, a
    mov $72, a
    mov $73, a
vendor_set_phrase_progress:
    .byte $c5,$f5,$4f         ; Index of the most recent phrase with a timed event.
local_phrase_progress_done:
    ret
