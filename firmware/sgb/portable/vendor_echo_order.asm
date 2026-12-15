; SPDX-License-Identifier: GPL-3.0-or-later
; A voice can assign new levels after starting a fade. Keep the two
; return bytes captured at F8 separate from the most recent F5 values.
; $4E1C is set for an explicit F8 source. $4E1D/$4E1E hold its levels.

.org $1485
vendor_load_echo_send_returns:
    mov a, $4E15+x
    mov $38, a
    mov a, $4E16+x
    mov $39, a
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

.org $0E5C
vendor_reset_echo_off_queue:
    mov a, #$00
    .byte $c5,$8b,$4f
    ret
; ECHO_ORDER_EXTENSION
vendor_queue_ordered_echo_slide:
    mov a, $B1
    .byte $05,$8b,$4f         ; OR A,!$4F8B.
    and a, $9E
    .byte $d5,$1c,$4e         ; Zero means to sample live levels when due.
    beq local_echo_queue_fade
    mov a, $4E1B+x
    bne local_echo_queue_zero
    mov a, $4E15+x
    .byte $d5,$1d,$4e
    mov a, $4E16+x
    bra local_echo_queue_right
local_echo_queue_zero:
    mov a, #$00
    .byte $d5,$1d,$4e
local_echo_queue_right:
    .byte $d5,$1e,$4e
local_echo_queue_fade:
    mov a, $AC
    or a, $9E
    mov $AC, a
    jmp vendor_track

vendor_apply_due_echo_slide:
    mov a, $AC
    and a, $9E
    beq local_echo_slide_not_due
    mov a, $AC
    .byte $44,$9E
    mov $AC, a
    .byte $ba,$38,$6d,$2d     ; MOVW YA,$38 / PUSH Y / PUSH A.
    mov a, $4E1C+x
    beq local_echo_slope_ready
    mov a, $4E1D+x
    mov $38, a
    mov a, $4E1E+x
    mov $39, a
local_echo_slope_ready:
    mov a, $4E11+x
    mov $10, a
    mov a, $4E12+x
    call vendor_echo_slide_targets
    .byte $ae,$ee,$da,$38     ; POP A / POP Y / MOVW $38,YA.
    mov x, $9A
local_echo_slide_not_due:
    ret
