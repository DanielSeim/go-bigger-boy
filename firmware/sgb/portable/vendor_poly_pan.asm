; SPDX-License-Identifier: GPL-3.0-or-later
; Each $0480+voice*16 record separates queued pan writes (kind, duration,
; target) from the sounding voice's slide (time, target, fractional position,
; signed 8.8 step). Offset 8 retains the pre-fade assignment. Committed
; integer pan remains in the per-voice settings. Offsets 9–15 hold
; pitch envelope and vibrato fade settings.

vendor_poly_pan_pulse:
    mov a, $41
    clrc
    adc a, $32
    bcs local_poly_pan_tick
    ret
local_poly_pan_tick:
    .byte $cd,$00
    mov $BC, #$01             ; DSP voice bit
vendor_poly_pan_voice:
    mov a, $BC
    and a, $5C
    beq vendor_poly_pan_next
    mov a, $0483+x
    .byte $9c,$d5,$83,$04     ; DEC A / MOV !$0483+X,A
    bne vendor_poly_pan_step
    mov a, $BC
    .byte $48,$FF
    and a, $5C
    mov $5C, a
    mov a, $0484+x
    bra vendor_poly_pan_store
vendor_poly_pan_step:
    call vendor_step_poly_pan
vendor_poly_pan_store:
    .byte $75,$07,$27         ; CMP A,!$2707+X
    beq vendor_poly_pan_next
    .byte $d5,$07,$27
    mov a, $96
    and a, $BC
    beq vendor_poly_pan_next
    ; Gain registers are updated even when the score voice is keyed off.
    mov a, $BC
    and a, $9F
    bne vendor_poly_pan_next  ; Effect owns the DSP voice.
    mov a, $BC
    and a, $8F
    beq vendor_poly_pan_next
    .byte $d8,$BD,$d8,$9a     ; Save index for the mixer and select voice.
    mov a, $2707+x
    mov $33, a
    mov a, $2706+x
    mov $31, a
    mov a, $2708+x
    mov $34, a
    mov a, $2709+x
    mov $36, a
    mov a, $270C+x
    mov $B7, a
    call vendor_publish_volume
    mov x, $BD
vendor_poly_pan_next:
    mov a, $BC
    .byte $1c                 ; ASL A
    mov $BC, a
    beq vendor_poly_pan_done
    .byte $7d
    clrc
    adc a, #$10
    .byte $5d
    jmp vendor_poly_pan_voice
vendor_poly_pan_done:
    ret

vendor_apply_poly_pan:
    mov a, $0480+x
    beq vendor_keep_live_pan
    mov $BE, a
    mov a, #$00
    .byte $d5,$80,$04
    mov a, $BE
    cmp a, #$01
    beq vendor_poly_pan_done ; E1 changes position while the ramp keeps running.
    mov a, $9E
    .byte $48,$FF
    and a, $5C
    mov $5C, a
    mov a, $BE
    bpl vendor_start_poly_pan
    lsr a
    bcs local_pan_done        ; Kind $81 cancels and applies the E1 position.
vendor_keep_live_pan:
    mov a, $2707+x
    mov $33, a
local_pan_done:
    ret
vendor_start_poly_pan:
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
    bcs vendor_poly_pan_distance
    inc $BF
    .byte $48,$FF,$bc        ; EOR A,#$FF / INC A
vendor_poly_pan_distance:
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
    beq vendor_poly_pan_write_delta
    mov a, #$00
    .byte $80,$a4,$BE
    mov $BE, a
    mov a, #$00
    .byte $a4,$BD
    mov $BD, a
vendor_poly_pan_write_delta:
    mov a, $BE
    .byte $d5,$86,$04
    mov a, $BD
    .byte $d5,$87,$04
    jmp vendor_apply_poly_pan_onset
local_poly_pan_applied:
    ret
