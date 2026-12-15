; SPDX-License-Identifier: GPL-3.0-or-later
; Preserve the relative order of F5 and F8 for a due voice. F5 assigns
; the raw returns and send mask. F8 takes its slope from the returns
; current at its command, then keeps that slope if F5 assigns new levels.
; The voice slot at $4E1C records whether its pending F8 followed F5.

.org $0793
vendor_apply_following_echo_slide:
    mov a, $AC
    and a, $9E
    beq local_echo_after_send_done
    call vendor_clear_due_echo_motion
    jmp vendor_apply_echo_slide
local_echo_after_send_done:
    ret

.org $1485
vendor_clear_due_echo_motion:
    mov a, $9E
    .byte $48,$FF             ; EOR A,#$FF
    and a, $AC
    mov $AC, a
    ret

.org $1FB4
vendor_queue_echo_send_order:
    mov a, #$00
    .byte $d5,$1b,$4e
    jmp vendor_track

.org $2979
vendor_echo_slide_targets:
    mov $08, a
    mov a, $4E13+x
    mov $0C, a
    jmp vendor_start_echo_slide

; ECHO_ORDER_EXTENSION
vendor_queue_ordered_echo_slide:
    mov a, $B1
    and a, $9E
    .byte $d5,$1c,$4e
    mov a, #$F8
    jmp local_echo_queue

vendor_hold_fade_after_send:
    mov a, $B1
    and a, $9E
    beq local_ordered_echo_ready
    mov a, $4E1C+x
local_ordered_echo_ready:
    ret

vendor_apply_echo_slide:
    mov a, $4E11+x
    mov $10, a
    mov a, $4E12+x
    jmp vendor_echo_slide_targets
