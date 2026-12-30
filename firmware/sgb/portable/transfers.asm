; SPDX-License-Identifier: GPL-3.0-or-later
; Screen transfers use the ICD2 row stream, which already carries 2bpp tile
; data in viewport order. The first 256 tiles make up the transfer block.
.segment "CODE"

receive_palette_transfer:
    stz system_palettes_valid
    ldx #SYSTEM_PALETTES
    bra start_screen_transfer
receive_attribute_transfer:
    stz attribute_files_valid
    ldx #ATTRIBUTE_FILES
start_screen_transfer:
    stx transfer_dest
    jmp restart_capture

finish_screen_transfer:
    cpy #WRAM_TRANSFER
    bne check_sound_transfer_complete
    lda legacy_capture_active
    bne clear_screen_transfer
    jsr copy_transferred_wram
    bra clear_screen_transfer
check_sound_transfer_complete:
    cpy #SOUND_DATA
    beq sound_screen_complete
    cpy #QUEUED_SOUND_DATA
    beq mark_queued_sound_screen
    cpy #LAST_QUEUED_SOUND_DATA
    bne check_palette_transfer_complete
mark_queued_sound_screen:
    inc sound_queued_screen
sound_screen_complete:
    stz sound_capture_budget
    lda #1
    sta sound_transfer_ready
    bra clear_screen_transfer
check_palette_transfer_complete:
    cpy #SYSTEM_PALETTES
    bne finish_attribute_transfer
    inc system_palettes_valid
    bra clear_screen_transfer
finish_attribute_transfer:
    cpy #ATTRIBUTE_FILES
    bcc clear_screen_transfer
    beq mark_attribute_transfer
    jmp finish_border_data
mark_attribute_transfer:
    inc attribute_files_valid
clear_screen_transfer:
    stz transfer_dest
    stz transfer_dest+1
    stz data_capture_budget
    rts

receive_palette_set:
    lda system_palettes_valid
    ; Attribute files and mask control are independent of the palette bank.
    beq read_palette_set_flags
    ldy #0
next_palette_index:
    rep #$20
.a16
    tya                       ; Convert palette byte offset to packet offset.
    lsr a
    lsr a
    inc a
    tax
    lda packet,x
    and #$01FF
    asl a
    asl a
    asl a
    tax
    lda f:$7E0000+SYSTEM_PALETTES,x
    and #$7FFF
    cpy #0
    bne stored_color_zero
    sta palettes
stored_color_zero:
    lda palettes              ; All four palettes share slot 0's backdrop.
    sta palettes,y
    lda f:$7E0002+SYSTEM_PALETTES,x
    and #$7FFF
    sta palettes+2,y
    lda f:$7E0004+SYSTEM_PALETTES,x
    and #$7FFF
    sta palettes+4,y
    lda f:$7E0006+SYSTEM_PALETTES,x
    and #$7FFF
    sta palettes+6,y
    tya
    clc
    adc #8
    tay
    sep #$20
.a8
    cpy #32
    bne next_palette_index
    lda #1
    jsr game_palette_changed
read_palette_set_flags:
    lda packet+9
    bpl palette_set_mask
    jsr apply_attribute_file
    lda packet+9
palette_set_mask:
    and #$40
    beq palette_set_done
    lda #0
    jmp set_mask_mode
palette_set_done:
    rts
