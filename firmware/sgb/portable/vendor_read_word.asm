; SPDX-License-Identifier: GPL-3.0-or-later
; Read a little-endian table word with one checked range and one mailbox
; poll. The second byte must be admitted even when it crosses a page.
.org $2380
vendor_read_word:
    call vendor_service
    bbc2 $B3, local_word_byte_budget
    ; An admitted wide repeat charges a checked word as one operation.
    .byte $BA,$28             ; MOVW YA,$28.
    beq local_word_invalid
    bra local_word_charge
local_word_byte_budget:
    mov a, $29                ; Ordinary traversal counts both bytes.
    bne local_word_budget
    mov a, $28
    cmp a, #$02
    bcc local_word_invalid
local_word_budget:
    .byte $1A,$28             ; DECW $28.
local_word_charge:
    .byte $1A,$28
    mov a, $21
    cmp a, #$2b
    bcc local_word_invalid
    cmp a, #$4b               ; No word begins above the admitted score range.
    bcs local_word_invalid
    ; Compute the address of the second byte in YA, including a page
    ; crossing. Keep $20:$21 at the first byte through the check.
    .byte $BA,$20             ; MOVW YA,$20.
    .byte $BC                ; INC A.
    bne local_word_second
    .byte $FC                ; INC Y.
local_word_second:
    .byte $5A,$26            ; CMPW YA,$26.
    bcs local_word_invalid
    .byte $8D,$00,$F7,$20    ; MOV Y,#0 / MOV A,[$20]+Y.
    mov $43, a
    .byte $FC,$F7,$20        ; INC Y / MOV A,[$20]+Y.
    mov $44, a
    .byte $3A,$20,$3A,$20    ; Advance by one word.
    ret
local_word_invalid:
    jmp vendor_bad
