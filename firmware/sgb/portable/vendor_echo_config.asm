; SPDX-License-Identifier: GPL-3.0-or-later
; An F5 after the first voice event belongs to that voice's lookahead
; event. Its return levels and send mask become live after key-on.
.org $5000                   ; Above the uploaded instruments and voice data.
vendor_dispatch_echo_send:
    mov a, $96
    beq local_echo_send_initial
    mov a, $A5
    and a, $9E
    beq local_echo_send_initial
    mov x, $9A
    mov a, $49
    .byte $d5,$14,$4e         ; MOV !$4E14+X,A
    call vendor_read
    mov x, $9A
    .byte $d5,$15,$4e
    call vendor_read
    mov x, $9A
    .byte $d5,$16,$4e
    mov a, $B1
    or a, $9E
    mov $B1, a
    jmp vendor_track
local_echo_send_initial:
    mov a, $3d
    beq local_echo_send_parsed
    mov $f2, #$6C
    mov $f3, #$00
local_echo_send_parsed:
    jmp vendor_echo_send_initial

vendor_key_with_echo_send:
    mov a, $B1
    beq vendor_key_with_echo
    call vendor_key_with_echo
    call vendor_rewind_voices
local_echo_send_voice:
    mov a, $B1
    and a, $A9
    and a, $9E
    beq local_echo_send_next
    mov a, $B1
    .byte $44,$9E             ; EOR A,$9E. This bit was just tested above.
    mov $B1, a
    mov a, $4E14+x
    call vendor_echo_mask
    mov $37, a
    mov a, $4E15+x
    mov $38, a
    mov a, $4E16+x
    mov $39, a
    mov $10, #$00             ; Replace any older echo-return interpolation.
    mov $f2, #$4D
    mov a, $37
    mov $f3, a
    call vendor_echo_volume
local_echo_send_next:
    call vendor_next_pattern_voice
    bcs local_echo_send_voice
    ret
