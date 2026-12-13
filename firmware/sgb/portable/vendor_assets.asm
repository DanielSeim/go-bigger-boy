; SPDX-License-Identifier: GPL-3.0-or-later
; The host admits one uploaded directory entry and instrument descriptor.
; Resolve the two indices independently and reuse the bounded BRR walker.
vendor_load_asset:
    mov a, $0516
    cmp a, #$02
    bcc vendor_bad
    cmp a, #$10
    bcs vendor_bad
    mov $59, a               ; Uploaded DSP SRCN, outside resident slots
    .byte $1c,$1c,$5d        ; ASL A / ASL A / MOV X,A
    mov $58, a
    mov a, $4B00+x
    mov $60, a
    mov a, $4B01+x
    mov $61, a
    mov a, $4B02+x
    mov $62, a
    mov a, $4B03+x
    mov $63, a
    mov a, $0517
    cmp a, #$20
    bcs vendor_bad
    .byte $8d,$06,$cf,$5d    ; MOV Y,#6 / MUL YA / MOV X,A
    mov $55, a               ; Byte offset within the descriptor table
    mov a, $4C30+x
    cmp a, $59
    bne vendor_bad
    mov a, $4C34+x
    mov $57, a
    mov a, $4C35+x
    mov $56, a
    or a, $57
    beq vendor_bad
    mov $64, #$00
    jmp vendor_asset_header

vendor_copy_asset_directory:
    mov x, $58
    .byte $8d,$04            ; MOV Y,#4
vendor_copy_asset_word:
    mov a, $4B00+x
    .byte $d5,$00,$06,$3d,$dc ; MOV !$0600+X,A / INC X / DEC Y
    bne vendor_copy_asset_word
    mov $54, #$01
    ret

vendor_is_uploaded_instrument:
    mov a, $54
    beq vendor_asset_unmatched
    mov a, $0517
    cmp a, $36
    bne vendor_asset_unmatched
    .byte $80                ; SETC
    ret
vendor_asset_unmatched:
    clrc
    ret
