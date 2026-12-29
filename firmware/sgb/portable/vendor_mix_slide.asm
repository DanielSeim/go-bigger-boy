; SPDX-License-Identifier: GPL-3.0-or-later
; Three independent solo mix slides with fractional level accumulation.
; Records at $2620 store rise/fall, remaining time, target, distance,
; remainder and original duration.
.org $24C0
vendor_pan_slide:
    mov a, $96
    beq local_solo_pan_slide
    jmp vendor_queue_poly_pan
local_solo_pan_slide:
    jmp vendor_begin_solo_pan
vendor_solo_song_volume_slide:
    .byte $cd,$06
    jmp vendor_queue_solo_mix
vendor_voice_volume_slide:
    mov a, $96
    beq local_solo_voice_fade
    jmp vendor_queue_voice_fade
local_solo_voice_fade:
    jmp vendor_queue_solo_voice_fade
vendor_begin_mix_slide:
    .byte $d8,$BE             ; MOV $BE,X
    call vendor_read
    mov x, $BE
    cmp x, #$00
    bne local_mix_target_ready
    cmp a, #$15
    bcs vendor_bad
local_mix_target_ready:
    call vendor_start_mix_slide
    jmp vendor_track
vendor_start_mix_slide:
    mov $BD, a
    mov a, $49
    beq local_mix_cancel
    .byte $d5,$21,$26
    .byte $d5,$25,$26
    mov a, $BD
    .byte $d5,$22,$26         ; MOV !$2622+X,A
    call vendor_mix_origin
    mov x, $BE
    ; A positive E2 retains its deadline even when its slope is zero.
    ; An E1 in the meantime changes the position until that deadline.
    cmp a, $BD
    bne local_mix_direction
    cmp x, #$01
    bcs local_mix_cancel
local_mix_direction:
    bcc local_mix_slide_increase
    .byte $80,$a4,$BD         ; SETC / SBC A,$BD
    mov $BF, #$FF
    bra vendor_mix_delta
local_mix_slide_increase:
    .byte $48,$FF             ; EOR A,#$FF
    .byte $80
    adc a, $BD
    mov $BF, #$01
vendor_mix_delta:
    ; A Bresenham accumulator moves the integer level at each score tick.
    .byte $d5,$23,$26
    mov a, $BF
    .byte $d5,$20,$26
    mov a, #$00
    .byte $d5,$24,$26         ; Reset the fractional remainder for a new ramp.
    ret
local_mix_cancel:
    mov a, #$00
    .byte $d5,$21,$26
    ret

vendor_reset_mix_slides:
    mov $5C, #$00
    mov $BA, #$00
    mov a, #$00
    .byte $c5,$21,$26,$c5,$27,$26,$c5,$2d,$26
    .byte $c5,$e0,$4f,$c5,$e6,$4f,$c5,$ec,$4f
    jmp vendor_clear_solo_voice_fade

vendor_mix_slide_pulse:
    ; A completed pan can still owe its last write in a batched timer read.
    ; Reuse the note clock's carry before the scheduler consumes it.
    mov a, $41
    clrc
    adc a, $32
    .byte $cd,$00,$d8,$be     ; X = 0 and no level changes on this pulse.
    mov a, $2621
    beq local_no_solo_pan
    mov $BA, a
    bra local_solo_mix_tick
local_no_solo_pan:
    mov a, $BA
    .byte $05,$27,$26,$05,$2D,$26 ; Pending pan endpoint or either gain ramp.
    bne local_solo_mix_tick
    jmp vendor_tremolo_pulse
local_solo_mix_tick:
    bcc vendor_solo_pan_poll
    .byte $d8,$bc             ; MOV $BC,X.
local_mix_tick_record:
    call vendor_mix_step_record
    bra vendor_mix_tick_next
vendor_mix_step_record:
    mov a, $2621+x
    beq local_mix_step_done
    .byte $9c,$d5,$21,$26
    bne local_mix_tick_step
    mov a, $2622+x            ; Snap the last tick to the target.
    bra local_mix_tick_store
local_mix_tick_step:
    ; Split integer and remainder against the original duration.
    mov a, $2624+x
    clrc
    adc a, $2623+x
    .byte $2d,$8d,$00         ; PUSH A / MOV Y,#0.
    bcc local_mix_divide
    .byte $fc                 ; INC Y.
local_mix_divide:
    mov a, $2625+x            ; Original length, bounded to 255.
    .byte $5d,$ae             ; MOV X,A / POP A.
    .byte $9e                 ; DIV YA,X
    mov x, $BC
    mov $BD, a
    .byte $dd,$d5,$24,$26
    mov a, $BD
    beq local_mix_step_done
    mov a, $2620+x
    bpl local_mix_tick_increment
    mov a, $BD
    .byte $48,$FF,$bc         ; Negate the integer step.
    mov $BD, a
local_mix_tick_increment:
    mov a, vendor_mix_fields+x
    .byte $5d,$f4,$00
    clrc
    adc a, $BD
    mov x, $BC
    bne local_mix_tick_store
    call vendor_bound_pan
local_mix_tick_store:
    mov $BF, a
    mov a, vendor_mix_fields+x
    .byte $5d
    mov a, $BF
    .byte $d4,$00             ; MOV $00+X,A
    jmp vendor_mark_mix_change
local_mix_step_done:
    ret
vendor_mix_tick_next:
    .byte $7d                 ; MOV A,X.
    clrc
    adc a, #$06
    .byte $5d,$c4,$bc         ; MOV X,A / MOV $BC,A.
    cmp a, #$12
    bne local_mix_tick_record
    jmp vendor_solo_pan_poll

vendor_mix_fields:
    .byte $33,$00,$00,$00,$00,$00,$35,$00,$00,$00,$00,$00,$34

vendor_solo_poll_gain:
    .byte $38,$01,$be        ; AND $BE,#1: pan is handled only by the timer poll.
    jmp vendor_tremolo_pulse

vendor_apply_solo_projection:
    mov a, $2620
    bpl local_solo_poll_rising
    mov a, $33
    .byte $80,$a4,$bf         ; SETC / SBC A,$BF.
    jmp vendor_bound_solo_descent
local_solo_poll_rising:
    mov a, $33
    clrc
    adc a, $BF
    jmp vendor_finish_solo_projection

.org $2620                    ; First mutable mix record must stay clear of code.
.byte $00
.org $266A
vendor_mix_origin:
    mov a, vendor_mix_fields+x
    .byte $5d,$f4,$00         ; MOV X,A / MOV A,$00+X
    cmp x, #$33
    bne local_mix_origin_ready
    call vendor_bound_pan
    mov $33, a
local_mix_origin_ready:
    ret
