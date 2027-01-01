; SPDX-License-Identifier: GPL-3.0-or-later
; The host hands over the exact directory and instrument slots uploaded.
; Validate the complete catalog and every referenced BRR chain at restart.
vendor_load_asset:
    mov $51, #$00            ; First cartridge sample slot
local_validate_source:
    call vendor_source_available
    bcc local_next_source
    mov a, $51
    .byte $1c,$1c,$5d        ; ASL A / ASL A / MOV X,A
    mov $58, a
    ; Read the two words into adjacent direct-page pairs.
    .byte $f5,$01,$4b,$fd,$f5,$00,$4b,$da,$60
    .byte $f5,$03,$4b,$fd,$f5,$02,$4b,$da,$62
    call vendor_locate_sample
    bcc local_invalid_catalog
    ; Relocate the start using its admitted run. Try the same delta for the
    ; loop first because it usually points at a block in that same chain.
    .byte $ba,$60,$7a,$68,$da,$60,$da,$6c
    .byte $ba,$6a,$7a,$68,$da,$6a
    .byte $ba,$62,$7a,$68,$da,$62
    mov $64, #$00
    call vendor_asset_header
    bcc local_invalid_catalog
local_next_source:
    inc $51
    mov a, $51
    cmp a, #$20
    bne local_validate_source
    mov $52, #$00
local_validate_instrument:
    mov a, $52
    call vendor_instrument_available
    bcc local_next_instrument
    mov a, $52
    call vendor_read_instrument
    mov a, $59
    bmi local_next_instrument ; Noise has neither a BRR pointer nor a sample step.
    mov $51, a
    call vendor_source_available
    bcc local_reject_source
    mov a, $56
    or a, $57
    beq local_reject_source
local_next_instrument:
    inc $52
    mov a, $52
    cmp a, #$40
    bne local_validate_instrument
    mov $54, #$01
    ret

local_invalid_catalog:
    jmp vendor_invalid_catalog
local_reject_source:
    jmp vendor_bad

vendor_asset_unvisited_loop:
    ; A looping END can jump to an unvisited block in its own run or
    ; another supplied run. Keep the initial start and validate the
    ; alternate decode path from the directory's original loop word.
    mov x, $58
    .byte $f5,$03,$4b,$fd,$f5,$02,$4b,$da,$60
    call vendor_locate_sample
    bcc local_bad_loop
    .byte $ba,$6a,$7a,$68,$da,$6a
    .byte $ba,$60,$7a,$68,$da,$60,$da,$62
    ; The first block sets $64, so the second walk cannot re-enter here.
    jmp vendor_asset_header
local_bad_loop:
    clrc
    ret

vendor_copy_asset_directory:
    mov x, $58
    cmp x, #$08
    bcs local_write_asset_directory
    ; Keep our built-in waveforms at 0/1. Publish cartridge entries
    ; for those IDs in the spare DSP directory slots $24/$25.
    .byte $7D,$08,$90,$5D     ; MOV A,X / OR A,#$90 / MOV X,A.
local_write_asset_directory:
    ; $6C retains the relocated start while the header walk advances $60.
    mov a, $6C
    .byte $d5,$00,$FF         ; MOV !$FF00+X,A
    mov a, $6D
    .byte $d5,$01,$FF
    mov a, $62
    .byte $d5,$02,$FF
    mov a, $63
    .byte $d5,$03,$FF
    .byte $80                ; SETC
    ret

vendor_source_available:
    mov a, $51
    cmp a, #$20
    bcs local_asset_unmatched
    mov $53, a
    call vendor_asset_bit
    mov a, $0516+x
vendor_compare_mask:
    and a, $53
    beq local_asset_unmatched
    .byte $80                ; SETC
    ret

vendor_locate_sample:
    .byte $e9,$24,$05        ; MOV X,!$0524
    beq local_legacy_sample
    mov a, #$80
    .byte $8d,$5b,$da,$70    ; MOV Y,#$5B / MOVW $70,YA
local_find_sample_region:
    ; Read high then low, since CMPW will replace Y with the pointer high byte.
    .byte $8d,$01,$f7,$70   ; MOV Y,#1 / MOV A,[$70]+Y
    mov $6B, a
    .byte $dc,$f7,$70       ; DEC Y / MOV A,[$70]+Y
    mov $6A, a
    .byte $ba,$60,$5a,$6a   ; MOVW YA,$60 / CMPW YA,$6A
    bcc local_next_sample_region
    .byte $8d,$03,$f7,$70
    mov $6B, a
    .byte $dc,$f7,$70
    mov $6A, a
    .byte $ba,$60,$5a,$6a
    bcc local_found_sample_region
local_next_sample_region:
    mov a, #$06
    .byte $8d,$00,$7a,$70,$da,$70 ; MOV Y,#0 / ADDW YA,$70 / MOVW $70,YA
    .byte $1d                ; DEC X
    bne local_find_sample_region
    clrc
    ret
local_found_sample_region:
    .byte $8d,$04,$f7,$70,$fc ; MOV Y,#4 / MOV A,[$70]+Y / INC Y
    mov $68, a
    .byte $f7,$70
    mov $69, a
    .byte $80                ; SETC
    ret
local_legacy_sample:
    ; X is zero from the missing region count.
    .byte $d8,$68,$d8,$69    ; MOV $68,X / MOV $69,X
    .byte $ec,$23,$05        ; MOV Y,!$0523
    mov a, $0522
    .byte $da,$6a            ; MOVW $6A,YA
    .byte $ba,$60,$5a,$6a     ; MOVW YA,$60 / CMPW YA,$6A
    bcc local_invalid_sample
    .byte $ec,$14,$05        ; MOV Y,!$0514
    mov a, $0513
    .byte $da,$6a
    .byte $ba,$60,$5a,$6a
    bcs local_invalid_sample
    .byte $80                ; SETC
    ret
local_invalid_sample:
vendor_brr_invalid:
    clrc
    ret

vendor_invalid_catalog:
    ; A retained legacy span may share bytes with a new score. Preserve
    ; resident fallback if its replacement BRR chain is out of bounds.
    mov a, $0512
    bpl local_reject_catalog
    mov a, #$00
    .byte $c5,$12,$05         ; Clear the descriptor without using a partial catalog.
    ret
local_reject_catalog:
    jmp vendor_bad

vendor_is_uploaded_instrument:
    mov a, $36
    call vendor_instrument_available
    bcc local_asset_unmatched
    mov a, $36
    jmp vendor_read_instrument
vendor_instrument_available:
    mov $53, a
    cmp a, #$40
    bcs local_asset_unmatched
    mov a, $0512
    beq local_asset_unmatched
    call vendor_asset_bit
    mov a, $051A+x
    bra vendor_compare_mask
vendor_asset_bit:
    mov a, $53
    and a, #$07
    .byte $5d
    mov a, vendor_voice_bits+x
    .byte $2d                ; PUSH A
    mov a, $53
    lsr a
    lsr a
    lsr a
    .byte $5d,$ae           ; MOV X,A / POP A
    mov $53, a
    ret
local_asset_unmatched:
    clrc
    ret

vendor_read_instrument:
    .byte $8d,$06,$cf,$5d    ; MOV Y,#6 / MUL YA / MOV X,A
    mov $55, a               ; Byte offset within the descriptor table
    .byte $dd                 ; MOV A,Y. A product above 255 uses the high table.
    mov $50, a
    bne local_read_high_instrument
    mov a, $4C30+x
    mov $59, a
    mov a, $4C34+x
    mov $57, a
    mov a, $4C35+x
    mov $56, a
    .byte $80                ; SETC
    ret
local_read_high_instrument:
    mov a, $4D30+x
    mov $59, a
    mov a, $4D34+x
    mov $57, a
    mov a, $4D35+x
    mov $56, a
    .byte $80
    ret
