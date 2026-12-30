; SPDX-License-Identifier: GPL-3.0-or-later
; The host writes an operation count and the record table's exclusive
; end at $5C20. Consume records from the end to retain host order.
; A move takes source end, destination end and source start (<= source
; end). A rotation takes the start, split point and end (> start).
    mov a, $5C20
    mov $06, a
    mov a, $5C22
    mov $08, a
    mov a, $5C23
    mov $09, a
next_move:
    mov a, $08
    .byte $80
    .byte $A8,$06
    mov $08, a
    bcs local_record_page
    dec $09
local_record_page:
    .byte $8D,$00             ; MOV Y,#0.
local_copy_record:
    .byte $F7,$08             ; MOV A,[$08]+Y.
    .byte $D6,$0A,$00         ; MOV !$000A+Y,A.
    .byte $FC,$AD,$06         ; INC Y / CMP Y,#6.
    bne local_copy_record
    .byte $BA,$0E,$5A,$0A     ; MOVW YA,$0E / CMPW YA,$0A.
    beq move_interval
    bcs rotate_ranges
move_interval:
    .byte $BA,$0A,$DA,$00,$BA,$0C,$DA,$02,$BA,$0E,$DA,$04
shift_test:
    .byte $ba,$00,$5a,$04   ; MOVW YA,$00 / CMPW YA,$04
    beq shift_done
    .byte $1a,$00,$1a,$02   ; DECW $00 / DECW $02
    .byte $8d,$00,$f7,$00,$d7,$02 ; MOV Y,#0 / read and write indirect
    bra shift_test
shift_done:
    dec $06
    .byte $FA,$06,$F6       ; MOV $F6,$06: report remaining records to the host.
    mov a, $06
    bne next_move
    jmp $FFC0
rotate_ranges:
    .byte $BA,$0A,$DA,$00,$BA,$0C,$DA,$02
    call reverse_range
    .byte $BA,$0C,$DA,$00,$BA,$0E,$DA,$02
    call reverse_range
    .byte $BA,$0A,$DA,$00,$BA,$0E,$DA,$02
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
