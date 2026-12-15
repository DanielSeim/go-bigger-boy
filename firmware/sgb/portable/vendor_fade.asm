; SPDX-License-Identifier: GPL-3.0-or-later
.org $2100
vendor_restore_gain:
    mov a, $0515
    cmp a, #$FF
    bne vendor_gain_ready
    mov a, $0508
vendor_gain_ready:
    mov $DF, a
    ret

vendor_echo_volume:
    mov a, $3d
    beq vendor_echo_volume_done
    ; Publish the right return first, as observed on both boards.
    mov $f2, #$3c
    .byte $fa,$39,$8c        ; MOV $8C,$39
    mov a, $DF
    call vendor_scale_echo
    mov $f3, a
    mov $f2, #$2c
    .byte $fa,$38,$8c        ; MOV $8C,$38
    mov a, $DF
    call vendor_scale_echo
    mov $f3, a
vendor_echo_volume_done:
    ret
