; SPDX-License-Identifier: GPL-3.0-or-later
; Echo is a song-wide control. Interpolate the raw DSP volume bytes in
; their unsigned command domain, then apply the signed master envelope.
; $10 is the remaining tick count. $08..$0F hold two four-byte records
; (destination, fraction, fractional step, whole step).
.org $1FE0
vendor_echo_slide:
    call vendor_duet_shared_control
    mov a, $49
    mov $10, a
    call vendor_read
    mov $08, a
    call vendor_read
    mov $0C, a
    mov a, $10
    beq local_echo_slide_continue
    .byte $cd,$08             ; MOV X,#$08
    mov a, $38
    call vendor_echo_slide_step
    .byte $cd,$0C             ; MOV X,#$0C
    mov a, $39
    call vendor_echo_slide_step
local_echo_slide_continue:
    jmp vendor_track

vendor_echo_slide_step:
    ; Divide an unsigned magnitude, then negate the 8.8 step if needed.
    mov $11, a
    .byte $f4,$00             ; MOV A,$00+X
    .byte $80,$a4,$11         ; SETC / SBC A,$11
    mov $11, #$00
    bcs local_echo_magnitude
    inc $11
    .byte $48,$FF
    clrc
    adc a, #$01
local_echo_magnitude:
    .byte $4d                 ; PUSH X
    mov x, $10
    .byte $8d,$00,$9e,$2d     ; MOV Y,#0 / DIV YA,X / PUSH A
    mov a, #$00
    .byte $9e                 ; Fraction from the division remainder.
    mov $12, a
    .byte $ae,$ce             ; POP A / POP X
    .byte $fd                 ; MOV Y,A
    mov a, $11
    beq local_echo_step_ready
    mov a, $12
    .byte $48,$FF
    clrc
    adc a, #$01
    mov $12, a
    .byte $dd,$48,$FF
    adc a, #$00
    .byte $fd
local_echo_step_ready:
    mov a, #$00
    .byte $d4,$01             ; MOV $01+X,A
    mov a, $12
    .byte $d4,$02
    .byte $dd,$d4,$03         ; MOV A,Y / MOV $03+X,A
    ret

vendor_echo_slide_tick:
    dec $10
    beq local_echo_slide_end
    .byte $cd,$08
    mov a, $38
    call vendor_echo_slide_add
    mov $38, a
    .byte $cd,$0C
    mov a, $39
    call vendor_echo_slide_add
    mov $39, a
    jmp vendor_echo_volume
local_echo_slide_end:
    .byte $fa,$08,$38,$fa,$0C,$39
    jmp vendor_echo_volume

vendor_echo_slide_add:
    .byte $fd                 ; MOV Y,A
    .byte $f4,$01             ; MOV A,$01+X
    clrc
    .byte $94,$02,$d4,$01     ; ADC A,$02+X / MOV $01+X,A
    .byte $dd,$94,$03         ; MOV A,Y / ADC A,$03+X
    ret

vendor_echo_off:
    call vendor_duet_shared_control
    mov $38, #$00
    mov $39, #$00
    mov a, $3d
    beq local_echo_off_done
    mov $f2, #$6C
    mov $f3, #$20
    call vendor_echo_volume
local_echo_off_done:
    jmp vendor_track
