; SPDX-License-Identifier: GPL-3.0-or-later
; The host hands over the exact directory and instrument slots uploaded.
; Validate the complete catalog and every referenced BRR chain at restart.
vendor_load_asset:
    mov $51, #$02            ; First nonresident sample slot
vendor_validate_source:
    call vendor_source_available
    bcc vendor_next_source
    mov a, $51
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
    mov $64, #$00
    call vendor_asset_header
vendor_next_source:
    inc $51
    mov a, $51
    cmp a, #$10
    bne vendor_validate_source
    mov $52, #$00
vendor_validate_instrument:
    mov a, $52
    call vendor_instrument_available
    bcc vendor_next_instrument
    mov a, $52
    call vendor_read_instrument
    mov a, $59
    mov $51, a
    call vendor_source_available
    bcc vendor_bad
    mov a, $56
    or a, $57
    beq vendor_bad
vendor_next_instrument:
    inc $52
    mov a, $52
    cmp a, #$20
    bne vendor_validate_instrument
    mov $54, #$01
    ret

vendor_copy_asset_directory:
    mov x, $58
    .byte $8d,$04            ; MOV Y,#4
vendor_copy_asset_word:
    mov a, $4B00+x
    .byte $d5,$00,$06,$3d,$dc ; MOV !$0600+X,A / INC X / DEC Y
    bne vendor_copy_asset_word
    ret

vendor_source_available:
    mov a, $51
    cmp a, #$02
    bcc vendor_asset_unmatched
    cmp a, #$10
    bcs vendor_asset_unmatched
    and a, #$07
    .byte $5d
    mov a, vendor_voice_bits+x
    mov $53, a
    mov a, $51
    and a, #$08
    beq vendor_source_low
    mov a, $0517
    bra vendor_compare_mask
vendor_source_low:
    mov a, $0516
vendor_compare_mask:
    and a, $53
    beq vendor_asset_unmatched
    .byte $80                ; SETC
    ret

vendor_is_uploaded_instrument:
    mov a, $36
    call vendor_instrument_available
    bcc vendor_asset_unmatched
    mov a, $36
    jmp vendor_read_instrument
vendor_instrument_available:
    mov $53, a
    cmp a, #$20
    bcs vendor_asset_unmatched
    mov a, $0512
    beq vendor_asset_unmatched
    mov a, $53
    and a, #$07
    .byte $5d
    mov a, vendor_voice_bits+x
    .byte $2d                ; PUSH A
    mov a, $53
    lsr a
    lsr a
    lsr a
    .byte $5d
    mov a, $0518+x
    mov $53, a
    .byte $ae                ; POP A
    bra vendor_compare_mask
vendor_asset_unmatched:
    clrc
    ret

vendor_read_instrument:
    .byte $8d,$06,$cf,$5d    ; MOV Y,#6 / MUL YA / MOV X,A
    mov $55, a               ; Byte offset within the descriptor table
    mov a, $4C30+x
    mov $59, a
    mov a, $4C34+x
    mov $57, a
    mov a, $4C35+x
    mov $56, a
    .byte $80                ; SETC
    ret
