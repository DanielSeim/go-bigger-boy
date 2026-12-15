; SPDX-License-Identifier: GPL-3.0-or-later
; Promote the boot-time audio program while the IPL is inactive. The
; executing routine is outside the source and destination ranges.
; The old cache can become DSP echo RAM. Clear each copied byte so
; the first large echo ring cannot play earlier program bytes.
promote_vendor:
    mov $00, #$00             ; Source pointer
    mov $01, #$A0
    mov $02, #$00             ; Destination pointer
    mov $03, #$02
    .byte $cd,main_size_hi     ; MOV X,#page count
    call promote_pages
    mov $01, #extension_source_hi
    mov $03, #$50
    .byte $cd,extension_size_hi
    call promote_pages
    .byte $8d,$00             ; MOV Y,#0
    mov a, #extension_size_lo
    beq promote_done
promote_partial:
    .byte $f7,$00,$d7,$02     ; MOV A,[$00]+Y / MOV [$02]+Y,A
    mov a, #$00
    .byte $d7,$00             ; MOV [$00]+Y,A
    .byte $fc                 ; INC Y
    .byte $ad,extension_size_lo ; CMP Y,#byte count
    bne promote_partial
promote_done:
    jmp $FFC0                 ; Clear scratch and await the next data block.
promote_pages:
    cmp x, #$00
    beq promote_pages_done
    .byte $8d,$00
promote_four:
    .byte $f7,$00,$d7,$02,$e8,$00,$d7,$00,$fc
    .byte $f7,$00,$d7,$02,$e8,$00,$d7,$00,$fc
    .byte $f7,$00,$d7,$02,$e8,$00,$d7,$00,$fc
    .byte $f7,$00,$d7,$02,$e8,$00,$d7,$00,$fc
    bne promote_four
    inc $01
    inc $03
    .byte $1d                 ; DEC X
    bne promote_four
promote_pages_done:
    ret
