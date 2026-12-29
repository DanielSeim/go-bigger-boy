; SPDX-License-Identifier: GPL-3.0-or-later
vendor_reset_amplifier:
    mov $D2, #$00
    mov $f2, #$6C
    mov a, $f3
    and a, #$40
    .byte $c5,$FF,$4F
    ret

vendor_amplifier_mute:
    mov a, $f5
    and a, #$40
    .byte $c5,$FF,$4F
    call vendor_refresh_flg
    jmp vendor_ack

vendor_refresh_flg:
    mov $f2, #$6C
    mov a, $f3
    and a, #$A0              ; Recover reset and echo inhibit from the DSP.

vendor_write_flg:
    .byte $05,$FF,$4F         ; OR A,!$4FFF. Preserve the amplifier switch.
    or a, $DC                ; Preserve the global DSP noise rate.
    mov $f3, a
    ret

vendor_finish_echo_off:
    mov $f2, #$6C
    mov a, #$20
    call vendor_write_flg
    jmp vendor_publish_echo_send
