; SPDX-License-Identifier: GPL-3.0-or-later
; Run ready events in voice order up to the first ready terminator.
; A following starting note can replace the prepared pitch before KON.
.org $1200                   ; After catalog validation, before pitch helpers.
vendor_execute_boundary_prefix:
    mov a, $A0
    and a, $A9
    .byte $2D                 ; PUSH A: all ready terminators before filtering.
    .byte $48,$FF             ; EOR A,#$FF
    mov $A6, a
    .byte $48,$FF
    .byte $9C                 ; DEC A: (ends - 1) & ~ends gives the lower bits.
    and a, $A6
    and a, $A9
    ; Keep the terminating voice in a separate mask for its own tail.
    mov $A9, a
    beq vendor_boundary_tail
    call vendor_duet_prepare_due
vendor_boundary_tail:
    call vendor_rewind_voices
vendor_boundary_find_end:
    .byte $AE,$2D             ; POP A / PUSH A
    and a, $9E
    bne vendor_boundary_commit_end
    call vendor_next_pattern_voice
    bcs vendor_boundary_find_end
    .byte $AE
    ret
vendor_boundary_commit_end:
    .byte $AE
    call vendor_load_voice
    mov x, $9A
    jmp vendor_remember_voice_settings
