; SPDX-License-Identifier: GPL-3.0-or-later
; Read the eight table words before choosing the single-track renderer
; or the shared-clock sequencer.
.org $2400
vendor_portable_table:
    mov $47, #$00
    mov $96, #$00
    mov $9E, #$00
    mov $24, #$00
    mov $25, #$00
    mov $AA, #$00             ; Number of populated voice slots
vendor_scan_voice:
    call vendor_word
    mov a, $47
    xcn a
    .byte $5d                 ; MOV X,A
    mov a, $43
    .byte $d5,$80,$26         ; MOV !$2680+X,A
    mov a, $44
    .byte $d5,$81,$26         ; MOV !$2681+X,A
    mov a, $43
    or a, $44
    beq vendor_empty_voice
    .byte $d8,$a6             ; MOV $A6,X
    mov x, $47
    mov a, vendor_voice_bits+x
    mov x, $A6
    mov $9E, a
    or a, $96
    mov $96, a
    .byte $d8,$9a             ; MOV $9A,X
    inc $AA
    mov a, $43
    mov $24, a
    mov a, $44
    mov $25, a
    mov a, $9E
vendor_empty_voice:
    .byte $d5,$8f,$26         ; MOV !$268F+X,A
vendor_next_voice:
    inc $47
    mov a, $47
    cmp a, #$08
    bne vendor_scan_voice
    mov a, $AA
    cmp a, #$02
    bcs vendor_duet_begin
    mov $96, #$00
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
