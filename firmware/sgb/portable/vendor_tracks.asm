; SPDX-License-Identifier: GPL-3.0-or-later
; Read all eight table words before choosing the existing paired scheduler
; or the single-track renderer. The latter uses the actual DSP voice index.
.org $2400
vendor_portable_table:
    mov $47, #$00
    mov $9E, #$00
    mov $24, #$00
    mov $25, #$00
    mov $9C, #$00
    mov $9D, #$00
vendor_scan_voice:
    call vendor_word
    mov a, $43
    or a, $44
    beq vendor_next_voice
    mov x, $47
    mov a, vendor_voice_bits+x
    mov $AA, a
    mov a, $9E
    beq vendor_record_first
    cmp a, #$04
    bne vendor_bad
    mov a, $AA
    cmp a, #$08
    bne vendor_bad
    mov a, $43
    mov $9C, a
    mov a, $44
    mov $9D, a
    bra vendor_next_voice
vendor_record_first:
    mov a, $AA
    mov $9E, a
    mov a, $47
    xcn a
    mov $9A, a
    mov a, $43
    mov $24, a
    mov a, $44
    mov $25, a
vendor_next_voice:
    inc $47
    mov a, $47
    cmp a, #$08
    bne vendor_scan_voice
    mov a, $9C
    or a, $9D
    bne vendor_duet_begin
    jmp vendor_single_start
vendor_voice_bits:
    .byte $01,$02,$04,$08,$10,$20,$40,$80

vendor_score_key_off:
    call vendor_score_gate_off
    bcc vendor_score_gate_done
    jmp vendor_gate_clear
vendor_score_gate_off:
    mov a, $9E
    and a, $9F
    bne vendor_score_gate_busy
    mov a, $9E
    mov $f2, #$5c
    mov $f3, a
    .byte $80                 ; SETC
vendor_score_gate_done:
    ret
vendor_score_gate_busy:
    clrc
    ret
