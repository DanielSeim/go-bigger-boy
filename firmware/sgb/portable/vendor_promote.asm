; SPDX-License-Identifier: GPL-3.0-or-later
; Copy and clear one cache page at a time. Return to IPL at a page
; boundary when the host has a captured screen to send. IPL clears
; the direct page, so keep the page cursor with this routine in RAM.
promote_vendor:
    mov a, #$00
    mov $00, a
    mov $02, a
promote_next_page:
    mov a, promotion_cursor
    clrc
    adc a, #cache_page
    mov $01, a
    mov a, promotion_cursor
    cmp a, #main_pages
    beq promote_done
    clrc
    adc a, #$02
    mov $03, a
    .byte $8d,$00             ; MOV Y,#0
promote_byte:
    .byte $f7,$00,$d7,$02,$e8,$00,$d7,$00,$fc
    bne promote_byte
    mov a, promotion_cursor
    .byte $bc,$c5,cursor_lo,cursor_hi ; INC A / MOV !promotion_cursor,A
    mov a, $f4
    cmp a, #$FE
    bne promote_next_page
    mov a, #$01
    bra promote_report
promote_done:
    mov a, #$00
promote_report:
    mov $f6, a
    jmp $FFC0
.org $4F3F
promotion_cursor:
    .byte $00
