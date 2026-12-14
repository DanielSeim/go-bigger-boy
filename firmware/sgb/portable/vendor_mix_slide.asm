; SPDX-License-Identifier: GPL-3.0-or-later
; Three independent solo mix slides with fractional level accumulation.
; Records at $2620 store rise/fall, remaining time, target, distance,
; remainder and original duration.
.org $24C0
vendor_pan_slide:
    mov a, $96
    beq vendor_solo_pan_slide
    jmp vendor_queue_poly_pan
vendor_solo_pan_slide:
    jmp vendor_begin_solo_pan
vendor_solo_song_volume_slide:
    .byte $cd,$06
    jmp vendor_begin_mix_slide
vendor_voice_volume_slide:
    mov a, $96
    beq local_solo_voice_fade
    jmp vendor_queue_voice_fade
local_solo_voice_fade:
    .byte $cd,$0C
vendor_begin_mix_slide:
    .byte $d8,$BE             ; MOV $BE,X
    call vendor_read
    mov x, $BE
    cmp x, #$00
    bne vendor_mix_target_ready
    cmp a, #$15
    bcs vendor_bad
vendor_mix_target_ready:
    mov $BD, a
    mov a, $49
    beq local_mix_cancel
    .byte $d5,$21,$26
    .byte $d5,$25,$26
    mov a, $BD
    .byte $d5,$22,$26         ; MOV !$2622+X,A
    call vendor_mix_origin
    mov x, $BE
    cmp a, $BD
    beq local_mix_cancel
    bcc vendor_mix_slide_increase
    .byte $80,$a4,$BD         ; SETC / SBC A,$BD
    mov $BF, #$FF
    bra vendor_mix_delta
vendor_mix_slide_increase:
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
    bra vendor_mix_slide_done
local_mix_cancel:
    call vendor_cancel_mix_slide
vendor_mix_slide_done:
    jmp vendor_track
vendor_cancel_mix_slide:
    mov a, #$00
    .byte $d5,$21,$26
    ret

vendor_reset_mix_slides:
    mov $BB, #$00
    mov $5C, #$00
    mov $BA, #$00
    mov a, #$00
    .byte $c5,$21,$26,$c5,$27,$26,$c5,$2d,$26
    .byte $c5,$80,$5d         ; No unconsumed solo pan command.
    ret

vendor_mix_slide_pulse:
    ; Pan uses the same phase carry as the note clock. Song and voice
    ; level still use their earlier two-pulse clock.
    mov a, $2621
    .byte $05,$27,$26         ; OR A,!$2627
    .byte $05,$2D,$26
    beq vendor_mix_tick_done
    mov $BE, #$00             ; Any level changed.
    call vendor_tick_solo_pan
    mov a, $2627
    .byte $05,$2D,$26
    beq vendor_publish_mix_changes
    inc $BB
    mov a, $BB
    cmp a, #$02
    bcc vendor_publish_mix_changes
    mov $BB, #$00
    .byte $cd,$06
    mov $BC, #$06
vendor_mix_tick_record:
    call vendor_mix_step_record
    bra vendor_mix_tick_next
vendor_mix_step_record:
    mov a, $2621+x
    beq local_mix_step_done
    .byte $9c,$d5,$21,$26
    bne vendor_mix_tick_step
    mov a, $2622+x            ; Snap the last tick to the target.
    bra vendor_mix_tick_store
vendor_mix_tick_step:
    ; Split integer and remainder against the original duration.
    mov a, $2624+x
    clrc
    adc a, $2623+x
    .byte $fd
    mov a, #$00
    adc a, #$00
    mov $BD, a
    .byte $dd                 ; MOV A,Y
    mov $BF, a
    mov a, $2625+x            ; Original length, bounded to 255
    .byte $5d                 ; MOV X,A
    mov a, $BD
    .byte $fd
    mov a, $BF
    .byte $9e                 ; DIV YA,X
    mov x, $BC
    mov $BD, a
    .byte $dd,$d5,$24,$26
    mov a, $BD
    beq local_mix_step_done
    mov a, $2620+x
    bpl vendor_mix_tick_increment
    mov a, $BD
    .byte $48,$FF
    clrc
    adc a, #$01
    mov $BD, a
vendor_mix_tick_increment:
    mov a, vendor_mix_fields+x
    .byte $5d,$f4,$00
    clrc
    adc a, $BD
    mov x, $BC
    bne vendor_mix_tick_store
    call vendor_bound_pan
vendor_mix_tick_store:
    mov $BF, a
    mov a, vendor_mix_fields+x
    .byte $5d
    mov a, $BF
    .byte $d4,$00             ; MOV $00+X,A
    jmp vendor_mark_mix_change
local_mix_step_done:
    ret
vendor_mix_tick_next:
    .byte $7d                 ; MOV A,X
    clrc
    adc a, #$06
    .byte $5d,$d8,$bc
    cmp x, #$12
    bne vendor_mix_tick_record
vendor_publish_mix_changes:
    mov a, $BE
    beq vendor_mix_tick_done
    jmp vendor_publish_mix_step
vendor_mix_tick_done:
    ret

vendor_mix_fields:
    .byte $33,$00,$00,$00,$00,$00,$35,$00,$00,$00,$00,$00,$34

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
