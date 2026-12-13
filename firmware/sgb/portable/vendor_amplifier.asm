; SPDX-License-Identifier: GPL-3.0-or-later
vendor_reset_amplifier:
    mov $D2, #$00
    mov $f2, #$6C
    mov a, $f3
    and a, #$40
    .byte $c5,$87,$5c
    ret

vendor_amplifier_mute:
    mov a, $f5
    and a, #$40
    .byte $c5,$87,$5c
    mov $f2, #$6C
    mov a, $f3
    and a, #$BF
    call vendor_write_flg
    jmp vendor_ack

vendor_write_flg:
    .byte $05,$87,$5c         ; OR A,!$5C87. Preserve the amplifier switch.
    mov $f3, a
    ret

vendor_reset_dsp:
    mov a, #$A0
    jmp vendor_write_flg

vendor_finish_echo_off:
    mov $f2, #$6C
    mov a, #$20
    call vendor_write_flg
    jmp vendor_publish_echo_send
