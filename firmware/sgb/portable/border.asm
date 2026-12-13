; SPDX-License-Identifier: GPL-3.0-or-later
; Use BG1 for the 4bpp border. It sits above the 2bpp BG3 viewport so
; nonzero border pixels can overlap the Game Boy screen.
.segment "CODE"

reset_border:
    ldx #0
    stx border_low_data
    stx border_high_data
    stx border_pct_data
    stz border_active
    stz border_phase
    stz border_chr_dirty
    lda #BORDER_TILES / $1000
    sta border_tile_base
    lda #>BORDER_MAP
    sta BG1SC
    stz BG1VOFS               ; Cartridge borders begin one PPU line above the viewport.
    stz BG1VOFS
    rts

receive_border_chr:
    lda packet+1
    and #1
    bne receive_border_high
    ldx #BORDER_LOW_DATA
    cpx border_low_data
    bne start_border_transfer
    ldx #BORDER_LOW_DATA + TRANSFER_SIZE
    bra start_border_transfer
receive_border_high:
    ldx #BORDER_HIGH_DATA
    cpx border_high_data
    bne start_border_transfer
    ldx #BORDER_HIGH_DATA + TRANSFER_SIZE
    bra start_border_transfer
receive_border_pct:
    ldx #BORDER_PCT_DATA
    cpx border_pct_data
    bne start_border_transfer
    ldx #BORDER_PCT_SECOND
start_border_transfer:
    jmp start_screen_transfer

; Change a source pointer only after a complete screen transfer.
finish_border_data:
    cpy #BORDER_PCT_DATA
    bcs finish_border_pct
    cpy #BORDER_HIGH_DATA
    bcs finish_border_high
    sty border_low_data
    bra finish_border_chr
finish_border_high:
    sty border_high_data
finish_border_chr:
    lda #1
    sta border_chr_dirty
    bra request_border_update
finish_border_pct:
    sty border_pct_data
request_border_update:
    ldx border_pct_data
    beq border_data_done
    lda border_chr_dirty
    bne begin_border_tiles
    lda #5
begin_border_tiles:
    sta border_phase
border_data_done:
    jmp clear_screen_transfer

; One 2 KiB tile DMA per VBlank, into the invisible set. Publish the map,
; palettes and new tile base together without exposing partial uploads.
publish_border:
    cmp #5
    bne publish_border_chunk
    jmp publish_border_map
publish_border_chunk:
    dec a
    ldy border_low_data
    cmp #2
    bcc border_half_selected
    ldy border_high_data
border_half_selected:
    rep #$20
.a16
    and #$00FF
    asl a
    tax
    lda border_tile_base
    and #$00FF
    xba
    asl a
    asl a
    asl a
    asl a
    clc
    adc border_chunk_offsets,x
    sta VMADD
    sep #$20
.a8
    cpy #0
    beq blank_border_chunk
    txa
    and #2
    beq border_chunk_source
    rep #$20
.a16
    tya
    clc
    adc #$0800
    tay
    sep #$20
.a8
border_chunk_source:
    sty A1T
    lda #$7E
    sta A1B
    lda #1
    bra dma_border_chunk
blank_border_chunk:
    ldx #border_zero
    stx A1T
    stz A1B
    lda #$09                  ; Fixed source, alternating VRAM data ports
dma_border_chunk:
    sta DMAP
    ldx #$0800
    stx DAS
    lda #<VMDATA
    sta BBAD
    lda #1
    sta MDMAEN
    inc border_phase
    rts

publish_border_map:
    ldx #BORDER_MAP
    stx VMADD
    ldx border_pct_data
    stx A1T
    ldx #BORDER_PCT_MAP_BYTES
    stx DAS
    lda #$7E
    sta A1B
    jsr copy_vram
    rep #$20
.a16
    lda border_pct_data
    clc
    adc #BORDER_PCT_PALETTE_OFFSET
    sta A1T
    sep #$20
.a8
    lda #64
    sta CGADD
    ldx #BORDER_PCT_PALETTE_BYTES
    stx DAS
    lda #<CGDATA
    sta BBAD
    stz DMAP
    lda #1
    sta MDMAEN
    lda border_chr_dirty
    beq border_map_ready
    lda border_tile_base
    sta game_border_base
    lda border_tile_base
    eor #((BORDER_TILES / $1000) ^ (BORDER_SECOND_TILES / $1000))
    sta border_tile_base
    stz border_chr_dirty
border_map_ready:
    lda #1
    sta border_active
    stz border_phase
    lda user_border
    bne border_map_visible
    jsr show_game_border_map
border_map_visible:
    jmp set_mask_display

.segment "RODATA"
border_chunk_offsets:
    .word $0000, $0400, $0800, $0C00
border_zero:
    .byte 0
