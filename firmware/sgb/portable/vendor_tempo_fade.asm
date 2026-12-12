; SPDX-License-Identifier: GPL-3.0-or-later
; One fixed-point tempo update per score tick, independent of host polls.
; 6D count, 6E target, 6F fractional accumulator, 7B/7C signed 8.8 step.
.org $2900
vendor_tempo_fade:
    call vendor_duet_shared_control
    mov a, $49
    mov $6D, a
    call vendor_read
    beq vendor_bad
    mov $6E, a
    mov a, $6D
    beq vendor_tempo_fade_ignored
    mov a, $6E
    cmp a, $32
    bcc vendor_tempo_decreasing
    mov a, $32
    .byte $48,$FF             ; EOR A,#$FF
    .byte $80                 ; SETC
    adc a, $6E
    call vendor_tempo_divide
    bra vendor_tempo_step_ready
vendor_tempo_decreasing:
    mov a, $6E
    .byte $48,$FF
    .byte $80
    adc a, $32
    call vendor_tempo_divide
    mov a, $7B
    .byte $48,$FF
    clrc
    adc a, #$01
    mov $7B, a
    mov a, $7C
    .byte $48,$FF
    adc a, #$00
    mov $7C, a
vendor_tempo_step_ready:
    mov $6F, #$00
    jmp vendor_track
vendor_tempo_fade_ignored:
    jmp vendor_track

vendor_tempo_divide:
    ; Integer quotient first, fractional remainder divided on a second pass.
    mov x, $6D
    mov $7B, a
    mov a, #$00
    .byte $fd                 ; MOV Y,A
    mov a, $7B
    .byte $9e                 ; DIV YA,X
    mov $7C, a
    mov a, #$00
    .byte $9e
    mov $7B, a
    ret

vendor_tempo_fade_tick:
    mov a, $6D
    beq vendor_tempo_fade_done
    dec $6D
    beq vendor_tempo_fade_end
    mov a, $6F
    clrc
    adc a, $7B
    mov $6F, a
    mov a, $32
    adc a, $7C
    mov $32, a
    ret
vendor_tempo_fade_end:
    mov a, $6E
    mov $32, a
vendor_tempo_fade_done:
    ret
