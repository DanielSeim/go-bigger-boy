; SPDX-License-Identifier: GPL-3.0-or-later
; Copy and clear one cache page at a time. Return to IPL at a page
; boundary when the host has a captured screen to send. IPL clears
; the direct page, so keep the page cursor with this routine in RAM.
promote_vendor:
    mov a, #$00
    mov $00, a
    mov $02, a
promote_next_page:
    call promote_master_clock
    mov a, promotion_cursor
    cmp a, #main_pages
    beq promote_done
    ; A remaining page compares below the end. Use that same index
    ; and carry for the destination before loading the source page.
    adc a, #$02
    mov $03, a
    mov a, promotion_cursor
    ; A valid index plus two cannot overflow, so carry is still clear.
    adc a, #cache_page
    mov $01, a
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
    .byte $DD                ; MOV A,Y. A copied page wraps Y back to zero.
promote_report:
    mov $f6, a
    jmp $FFC0
.org $4F3F
promotion_cursor:
    .byte $00

; IPL leaves the enabled resident timer running. The cold resident
; installs this continuation above the cursor before it enables timers.
.org $4F40
promote_master_clock:
    mov a, $ff
    beq promote_master_done
    ; A full 16-pulse wrap can occur in an earlier IPL block. This
    ; applies the timer counts that remain visible at the first page.
    mov x, a
promote_master_pulse:
    mov a, $4F7D
    clrc
    adc a, #$2C
    .byte $c5,$7d,$4f
    bcc promote_master_next
    mov a, $4F7E
    .byte $65,$7f,$4f         ; CMP A,!$4F7F.
    beq promote_master_next
    bcc promote_master_up
    .byte $9c,$9c             ; DEC A twice before the shared increment.
promote_master_up:
    .byte $bc                 ; INC A.
    .byte $c5,$7e,$4f
    mov $f2, #$0c
    mov $f3, a
    mov $f2, #$1c
    mov $f3, a
promote_master_next:
    .byte $1d                 ; DEC X.
    bne promote_master_pulse
promote_master_done:
    ret
