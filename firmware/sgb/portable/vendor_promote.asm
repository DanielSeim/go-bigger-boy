; SPDX-License-Identifier: GPL-3.0-or-later
; Copy and clear one cache page at a time. Return to IPL at a page
; boundary when the host has a captured screen to send. IPL clears
; the direct page, so keep the page cursor with this routine in RAM.
promote_vendor:
    mov $00, #$00
    mov $02, #$00
promote_next_page:
    mov a, promotion_cursor
    clrc
    adc a, #cache_page
    mov $01, a
    mov a, promotion_cursor
    cmp a, #main_pages
    bcc promote_main_page
    cmp a, #whole_pages
    beq promote_tail
    .byte $80,$a8,main_pages  ; SETC / SBC A,#main_pages
    clrc
    adc a, #$50
    bra promote_select_page
promote_main_page:
    clrc
    adc a, #$02
promote_select_page:
    mov $03, a
    .byte $8d,$00             ; MOV Y,#0
promote_four:
    .byte $f7,$00,$d7,$02,$e8,$00,$d7,$00,$fc
    .byte $f7,$00,$d7,$02,$e8,$00,$d7,$00,$fc
    .byte $f7,$00,$d7,$02,$e8,$00,$d7,$00,$fc
    .byte $f7,$00,$d7,$02,$e8,$00,$d7,$00,$fc
    bne promote_four
    mov a, promotion_cursor
    .byte $bc,$c5,cursor_lo,cursor_hi ; INC A / MOV !promotion_cursor,A
    mov a, $f4
    cmp a, #$FE
    bne promote_next_page
    mov $f6, #$01             ; More pages remain after this IPL session.
    jmp $FFC0
promote_tail:
    mov $03, #extension_tail_page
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
    mov $f6, #$00
    jmp $FFC0
.org $4F7F
promotion_cursor:
    .byte $00
