; SPDX-License-Identifier: GPL-3.0-or-later
; Parse and validate every command, but publish only when the timed event
; is due. Bit 0 retains E1 before the final E2, bit 1 starts a positive
; E2, bit 2 assigns E1 after it, and bit 7 cancels a fade. An E1 on
; both sides of E2 separates the slope's origin from the final position.
.org $2300
vendor_queue_static_pan:
    mov a, $3d
    beq vendor_queue_static_done
    mov a, $5D
    and a, #$02
    beq local_queue_pan_assignment
    mov a, $5D
    or a, #$04
    bra local_store_pan_assignment
local_queue_pan_assignment:
    mov a, $5D
    and a, #$80               ; A pending cancellation survives E1.
    or a, #$01
local_store_pan_assignment:
    mov $5D, a
vendor_queue_static_done:
    ret
vendor_queue_poly_pan:
    call vendor_read
    cmp a, #$15
    bcs vendor_bad
    mov $4A, a
    mov a, $3d
    beq vendor_queue_pan_done
    mov $BA, #$01
    mov a, $49
    beq vendor_queue_pan_cancel
    mov $B8, a
    mov a, $4A
    mov $B9, a
    mov a, $5D
    and a, #$05
    beq local_queue_unassigned_pan
    mov x, $9A
    mov a, $33
    .byte $d5,$88,$04         ; MOV !$0488+X,A: position at the start of E2.
    mov a, #$03
    bra local_store_pan_fade
local_queue_unassigned_pan:
    mov a, #$02
local_store_pan_fade:
    mov $5D, a
vendor_queue_pan_done:
    jmp vendor_track

.org $16EC
vendor_queue_pan_cancel:
    mov a, $5D
    and a, #$05
    beq local_cancel_without_pan
    mov a, #$81
    bne local_store_pan_cancel
local_cancel_without_pan:
    mov a, #$80
local_store_pan_cancel:
    mov $5D, a
    jmp vendor_track
