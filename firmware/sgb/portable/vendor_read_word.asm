; SPDX-License-Identifier: GPL-3.0-or-later
; Read a little-endian table word with one checked range and one mailbox
; poll. The second byte must be admitted even when it crosses a page.
.org $2380
vendor_read_word:
    call vendor_service
    mov a, $29
    bne local_word_budget
    mov a, $28
    cmp a, #$02
    bcc vendor_bad
local_word_budget:
    .byte $1a,$28,$1a,$28    ; DECW $28 twice.
    mov a, $21
    cmp a, #$2b
    bcc vendor_bad
    .byte $3a,$20            ; INCW $20, point to the second byte.
    mov a, $21
    cmp a, $27
    bcc local_word_end_ok
    bne vendor_bad
    mov a, $20
    cmp a, $26
    bcs vendor_bad
local_word_end_ok:
    .byte $1a,$20            ; Restore the pointer to the first byte.
    .byte $8d,$00,$f7,$20   ; MOV Y,#0 / MOV A,[$20]+Y
    mov $43, a
    .byte $fc,$f7,$20       ; INC Y / MOV A,[$20]+Y
    mov $44, a
    .byte $3a,$20,$3a,$20    ; Advance by one word.
    ret
