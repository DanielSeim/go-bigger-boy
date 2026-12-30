; SPDX-License-Identifier: GPL-3.0-or-later
; Move a packed suffix upward, copying backward for overlap safety.
; Input holds exclusive
; source and destination ends and the first included source address.
; All three words are stored next to this module by the host.
    mov a, $5BE0
    mov $00, a
    mov a, $5BE1
    mov $01, a
    mov a, $5BE2
    mov $02, a
    mov a, $5BE3
    mov $03, a
    mov a, $5BE4
    mov $04, a
    mov a, $5BE5
    mov $05, a
shift_test:
    .byte $ba,$00,$5a,$04   ; MOVW YA,$00 / CMPW YA,$04
    beq shift_done
    .byte $1a,$00,$1a,$02   ; DECW $00 / DECW $02
    .byte $8d,$00,$f7,$00,$d7,$02 ; MOV Y,#0 / read and write indirect
    bra shift_test
shift_done:
    jmp $FFC0
.org $5BE0
    .byte $00,$00,$00,$00,$00,$00
