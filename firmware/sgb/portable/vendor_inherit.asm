; SPDX-License-Identifier: GPL-3.0-or-later
; Preserve only the setup actually reached by each voice. A short track
; can end the pattern before its peers reach their prefetched events.
.org $1640
vendor_reset_voice_settings:
    .byte $cd,$00
vendor_reset_voice_slot:
    mov $30, #$00
    mov $31, #$7F
    mov $33, #$0A
    mov $34, #$7F
    mov $36, #$02
    mov $97, #$00
    mov $9C, #$00
    mov $B7, #$00
    mov $7D, #$00
    mov $7E, #$00
    mov $7F, #$00
    call vendor_remember_voice_settings
    mov a, #$00
    .byte $d5,$80,$04          ; Clear uncommitted polyphonic pan updates.
    .byte $7d                 ; MOV A,X
    clrc
    adc a, #$10
    .byte $5d
    cmp x, #$80
    bne vendor_reset_voice_slot
    ret

vendor_remember_voice_settings:
    mov a, $30
    .byte $d5,$05,$27         ; MOV !$2705+X,A
    mov a, $31
    .byte $d5,$06,$27
    mov a, $33
    .byte $d5,$07,$27
    mov a, $34
    .byte $d5,$08,$27
    mov a, $36
    .byte $d5,$09,$27
    mov a, $97
    .byte $d5,$0a,$27
    mov a, $9C
    .byte $d5,$0b,$27
    mov a, $B7
    .byte $d5,$0c,$27
    mov a, $7D
    .byte $d5,$40,$05
    bne vendor_save_active_vibrato
    ret
vendor_save_active_vibrato:
    jmp vendor_save_vibrato_settings

vendor_restore_voice_settings:
    mov a, $2705+x
    mov $30, a
    mov a, $2706+x
    mov $31, a
    mov a, $2707+x
    mov $33, a
    mov a, $2708+x
    mov $34, a
    mov a, $2709+x
    mov $36, a
    mov a, $270A+x
    mov $97, a
    mov a, $270B+x
    mov $9C, a
    mov a, $270C+x
    mov $B7, a
    mov a, $0540+x
    mov $7D, a
    bne vendor_restore_active_vibrato
    ret
vendor_restore_active_vibrato:
    jmp vendor_load_vibrato_settings

vendor_end_solo_pattern:
    mov x, $9A
    call vendor_remember_voice_settings
    jmp vendor_pattern_done
