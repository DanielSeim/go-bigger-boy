; SPDX-License-Identifier: GPL-3.0-or-later
; A finished subroutine retains duration/articulation for its caller. The
; bounded interpreter supports one call level. All reads and repetitions use
; the existing traversal budgets, including the validation pass.
.org $1a40
vendor_call_enter:
    mov a, $90
    bne vendor_bad
    mov a, $49
    mov $91, a
    call vendor_read
    mov $92, a
    call vendor_read
    beq vendor_bad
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
