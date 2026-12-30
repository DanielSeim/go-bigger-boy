; SPDX-License-Identifier: GPL-3.0-or-later
; Move a packed suffix upward, copying backward for overlap safety.
; The host sends three addresses followed by an operation word. An
; upward move takes source end, destination end and source start.
; A rotation takes the start, split point and end of adjacent ranges.
    mov a, $5C66
    bne rotate_ranges
    mov a, $5C60
    mov $00, a
    mov a, $5C61
    mov $01, a
    mov a, $5C62
    mov $02, a
    mov a, $5C63
    mov $03, a
    mov a, $5C64
    mov $04, a
    mov a, $5C65
    mov $05, a
shift_test:
    .byte $ba,$00,$5a,$04   ; MOVW YA,$00 / CMPW YA,$04
    beq shift_done
    .byte $1a,$00,$1a,$02   ; DECW $00 / DECW $02
    .byte $8d,$00,$f7,$00,$d7,$02 ; MOV Y,#0 / read and write indirect
    bra shift_test
shift_done:
    jmp $FFC0
rotate_ranges:
    ; Reverse the two adjacent ranges separately, then reverse both.
    mov a, $5C60
    mov $00, a
    mov a, $5C61
    mov $01, a
    mov a, $5C62
    mov $02, a
    mov a, $5C63
    mov $03, a
    call reverse_range
    mov a, $5C62
    mov $00, a
    mov a, $5C63
    mov $01, a
    mov a, $5C64
    mov $02, a
    mov a, $5C65
    mov $03, a
    call reverse_range
    mov a, $5C60
    mov $00, a
    mov a, $5C61
    mov $01, a
    mov a, $5C64
    mov $02, a
    mov a, $5C65
    mov $03, a
    call reverse_range
    bra shift_done
reverse_range:
reverse_test:
    .byte $1A,$02,$BA,$00,$5A,$02 ; DECW $02 / MOVW YA,$00 / CMPW YA,$02
    bcs reverse_done
    .byte $8D,$00,$F7,$00     ; MOV Y,#0 / MOV A,[$00]+Y
    .byte $5D,$F7,$02,$D7,$00 ; MOV X,A / read end / write start
    .byte $7D,$D7,$02,$3A,$00 ; MOV A,X / write end / INCW $00
    bra reverse_test
reverse_done:
    ret
.org $5C60
    .byte $00,$00,$00,$00,$00,$00,$00,$00
