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
    mov a, $20
    mov $93, a
    mov a, $21
    mov $94, a
vendor_call_repeat:
    mov a, $91
    mov $20, a
    mov a, $92
    mov $21, a
    jmp vendor_track

vendor_call_return:
    mov a, $90
    beq vendor_pattern_done
    dec $90
    bne vendor_call_repeat
    mov a, $93
    mov $20, a
    mov a, $94
    mov $21, a
    jmp vendor_track
