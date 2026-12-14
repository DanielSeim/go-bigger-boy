; SPDX-License-Identifier: GPL-3.0-or-later
; Parse and validate every command, but publish only when the timed event
; is due. Zero duration cancels the ramp and retains the current pan.
.org $2300
vendor_queue_static_pan:
    mov a, $3d
    beq vendor_queue_static_done
    mov $5D, #$01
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
    cmp a, #$01
    beq vendor_queue_pan_after_static
    cmp a, #$03
    beq vendor_queue_pan_done
    mov $5D, #$02
    bra vendor_queue_pan_done
vendor_queue_pan_after_static:
    mov $5D, #$03
vendor_queue_pan_done:
    jmp vendor_track

vendor_save_pending_pan:
    mov a, $5D
    .byte $d5,$80,$04
    mov a, $B8
    .byte $d5,$81,$04
    mov a, $B9
    .byte $d5,$82,$04
    jmp vendor_store_pending_vibrato

.org $16EC                    ; Unused tail before the player at $1700.
vendor_queue_pan_cancel:
    mov a, $5D
    and a, #$01               ; Preserve a pending E1 in kind 1 or 3.
    bne local_queue_pan_cancel
    mov a, #$80
local_queue_pan_cancel:
    mov $5D, a
    jmp vendor_track
