; SPDX-License-Identifier: GPL-3.0-or-later
; Each $0480+voice*16 record separates queued pan writes (kind, duration,
; target) from the sounding voice's slide (time, target, fractional position,
; signed 8.8 step). Offset 8 retains the pre-fade assignment. Committed
; integer pan remains in the per-voice settings. Offsets 9–15 hold
; pitch envelope and vibrato fade settings.

vendor_advance_poly_pan:
    ; A completed fade stays pending until the last count can publish it.
    mov a, $0483+x
    beq local_finish_poly_pan
    .byte $fd
    mov a, $41
    clrc
    adc a, $32
    bcc local_pan_advance_done
    .byte $dd,$9c,$d5,$83,$04
    bne local_step_poly_pan
local_finish_poly_pan:
    mov a, $3e
    bne local_pan_advance_done
    mov a, $9E
    .byte $48,$FF
    and a, $5C
    mov $5C, a
    mov a, $0484+x
    bra local_store_poly_pan
local_step_poly_pan:
    call vendor_step_poly_pan
local_store_poly_pan:
    .byte $d5,$07,$27
local_pan_advance_done:
    ret

vendor_apply_poly_pan:
    mov a, $0480+x
    beq local_keep_live_pan
    .byte $fd                 ; MOV Y,A.
    mov a, #$00
    .byte $d5,$80,$04,$dd     ; Clear the pending kind and restore A from Y.
    mov $BE, a
    cmp a, #$01
    beq local_pan_done   ; E1 changes position while the ramp keeps running.
    mov a, $9E
    .byte $48,$FF
    and a, $5C
    mov $5C, a
    mov a, $BE
    bpl local_start_poly_pan
    lsr a
    bcs local_pan_done        ; Kind $81 cancels and applies the E1 position.
local_keep_live_pan:
    mov a, $2707+x
    mov $33, a
local_pan_done:
    ret
local_start_poly_pan:
    call vendor_start_pan_or_find_origin
    mov $BD, a
    mov a, $0481+x
    .byte $d5,$83,$04
    ; The one-tick path has already committed the target. Longer fades
    ; retain their deadline even if later assignments are their only motion.
    cmp a, #$01
    beq local_poly_pan_applied
    mov a, $0482+x
    .byte $d5,$84,$04
    mov $BF, #$00
    .byte $80,$a4,$BD         ; SETC / SBC A,$BD
    bcs local_poly_pan_distance
    inc $BF
    .byte $48,$FF,$bc        ; EOR A,#$FF / INC A
local_poly_pan_distance:
    mov $BD, a
    mov a, #$00
    .byte $d5,$85,$04,$fd
    mov a, $0481+x
    .byte $5d
    mov a, $BD
    .byte $9e                 ; Divide absolute distance by duration.
    mov $BD, a                ; Whole step.
    mov a, #$00
    .byte $9e                 ; Divide residual * 256 by the duration.
    mov $BE, a
    mov x, $9A
    mov a, $BF
    beq local_poly_pan_write_delta
    mov a, #$00
    .byte $80,$a4,$BE
    mov $BE, a
    mov a, #$00
    .byte $a4,$BD
    mov $BD, a
local_poly_pan_write_delta:
    mov a, $BE
    .byte $d5,$86,$04
    mov a, $BD
    .byte $d5,$87,$04
    jmp vendor_apply_poly_pan_onset
local_poly_pan_applied:
    ret

vendor_project_poly_pan:
    ; Project the render position without changing the saved integer step.
    mov a, $2707+x
    mov $33, a
    ; The shared mixer always clears $BB. A finished fade has zero fraction.
    mov a, $5C
    and a, $9E
    beq local_pan_poll_publish
    mov a, $41
    clrc
    adc a, $32
    bcc local_pan_poll_project
    mov a, $0485+x
    mov $BB, a
    bra local_pan_poll_publish
local_pan_poll_project:
    call vendor_project_pan_fraction
    mov a, $0485+x
    clrc
    adc a, $BE
    mov $BB, a
    mov a, $33
    adc a, $BF
    bpl local_pan_poll_bound
    mov $BB, #$00             ; A negative projected position clamps to zero.
local_pan_poll_bound:
    call vendor_bound_pan
    mov $33, a
local_pan_poll_publish:
    ; Echo filtering uses this scratch byte between mixer calls.
    mov $4D, #$80
    ret
