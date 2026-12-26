; SPDX-License-Identifier: GPL-3.0-or-later
; Game Boy viewport attribute commands. A8, X/Y16 at entry/exit.
.segment "CODE"
receive_attributes:
    lda packet
    cmp #$B1
    bne check_palette_attributes
    jsr receive_attribute_set
    bra attributes_received
check_palette_attributes:
    cmp #$51
    bne direct_attributes
    jsr receive_palette_set
    bra attributes_received
direct_attributes:
    and #$F8
    cmp #$20
    bne check_attr_lin
    jsr attr_blk
    bra attributes_received
check_attr_lin:
    cmp #$28
    bne check_attr_div
    jsr attr_lin
    bra attributes_received
check_attr_div:
    cmp #$30
    bne dispatch_attr_chr
    jsr attr_div
    bra attributes_received
dispatch_attr_chr:
    jsr attr_chr
attributes_received:
    ; A long command can span several LCD rows while the GB is running.
    lda capture_complete
    bne attribute_return
    jmp invalidate_capture_position
attribute_return:
    rts

attr_blk:
    lda packet+1
    beq attribute_return
    cmp #19
    bcs attribute_return
    rep #$20
.a16
    and #$00FF
    sta attr_count
    asl a
    clc
    adc attr_count              ; 3 * data set count
    asl a
    clc
    adc #1                      ; Offset of the last data byte
    cmp command_bytes
    sep #$20
.a8
    bcs attribute_return
    ldx #2
block_dataset:
    lda packet,x
    and #7
    sta attr_flags
    lda packet+1,x
    sta attr_colors
    lda packet+2,x
    sta attr_left
    lda packet+3,x
    sta attr_top
    lda packet+4,x
    sta attr_right
    lda packet+5,x
    sta attr_bottom
    txa
    clc
    adc #6
    sta attr_source
    lda attr_right
    cmp attr_left
    bcc invalid_block
    lda attr_bottom
    cmp attr_top
    bcs block_bounds_ok
invalid_block:
    jmp next_block
block_bounds_ok:
    ; Keep an edge beyond the viewport at its original coordinate.
    ; The bounded cell scan draws the visible intersection without
    ; converting a clipped interior into a replacement border.
    lda attr_flags
    cmp #1
    beq block_border_from_inside
    cmp #4
    bne block_begin
    lda attr_colors
    lsr a
    lsr a
    lsr a
    lsr a
    bra block_border_override
block_border_from_inside:
    lda attr_colors
block_border_override:
    and #3
    asl a
    asl a
    sta attr_bits
    lda attr_colors
    and #$F3
    ora attr_bits
    sta attr_colors
    lda attr_flags
    ora #2
    sta attr_flags

block_begin:
    stz attr_y
block_row:
    stz attr_x
    jsr map_position
block_cell:
    lda attr_y
    cmp attr_top
    bcc block_outside
    cmp attr_bottom
    beq block_edge_row
    bcs block_outside
    cmp attr_top
    beq block_edge_row
    lda attr_x
    cmp attr_left
    bcc block_outside
    beq block_edge
    cmp attr_right
    beq block_edge
    bcs block_outside
    lda attr_flags
    and #1
    beq advance_block_cell
    lda attr_colors
    bra write_block_cell
block_edge_row:
    lda attr_x
    cmp attr_left
    bcc block_outside
    cmp attr_right
    beq block_edge
    bcs block_outside
block_edge:
    lda attr_flags
    and #2
    beq advance_block_cell
    lda attr_colors
    lsr a
    lsr a
    bra write_block_cell
block_outside:
    lda attr_flags
    and #4
    beq advance_block_cell
    lda attr_colors
    lsr a
    lsr a
    lsr a
    lsr a
write_block_cell:
    jsr put_palette
advance_block_cell:
    inx
    inx
    inc attr_x
    lda attr_x
    cmp #COLS
    bne block_cell
    inc attr_y
    lda attr_y
    cmp #ROWS
    bne block_row
next_block:
    dec attr_count
    beq finish_blocks
    rep #$20
.a16
    lda attr_source
    and #$00FF
    tax
    sep #$20
.a8
    jmp block_dataset
finish_blocks:
    rts

attr_lin:
    lda packet+1
    beq invalid_lines
    rep #$20
.a16
    and #$00FF
    inc a                       ; Last data set's offset
    cmp command_bytes
    tay
    sep #$20
.a8
    bcs invalid_lines
    sty attr_count
    ldy #2
line_dataset:
    lda packet,y
    pha
    lsr a
    lsr a
    lsr a
    and #$0C
    sta attr_value
    pla
    bmi horizontal_line
    and #31
    cmp #COLS
    bcs next_line
    sta attr_x
    stz attr_y
    jsr map_position
    lda #ROWS
    sta attr_groups
paint_column:
    jsr write_palette_bits
    rep #$20
.a16
    txa
    clc
    adc #64
    tax
    sep #$20
.a8
    dec attr_groups
    bne paint_column
    bra next_line
horizontal_line:
    and #31
    cmp #ROWS
    bcs next_line
    sta attr_y
    stz attr_x
    jsr map_position
    lda #COLS
    sta attr_groups
paint_line:
    jsr write_palette_bits
    inx
    inx
    dec attr_groups
    bne paint_line
next_line:
    iny
    cpy attr_count
    bcc line_dataset
    beq line_dataset
invalid_lines:
    rts

attr_div:
    ldx command_bytes
    cpx #16
    bne invalid_lines
    lda packet+1
    sta attr_colors
    and #$40
    beq divide_columns
    lda packet+2
    cmp #ROWS
    bcs invalid_lines
    bra divide_screen
divide_columns:
    lda packet+2
    cmp #COLS
    bcs invalid_lines
divide_screen:
    sta attr_left               ; Division coordinate on the chosen axis
    stz attr_y
division_row:
    stz attr_x
    jsr map_position
division_cell:
    lda attr_colors
    and #$40
    beq division_x
    lda attr_y
    bra division_compare
division_x:
    lda attr_x
division_compare:
    cmp attr_left
    beq division_boundary
    lda attr_colors
    bcs write_division
    lsr a
    lsr a
    bra write_division
division_boundary:
    lda attr_colors
    lsr a
    lsr a
    lsr a
    lsr a
write_division:
    jsr put_palette
    inx
    inx
    inc attr_x
    lda attr_x
    cmp #COLS
    bne division_cell
    inc attr_y
    lda attr_y
    cmp #ROWS
    bne division_row
    rts

attr_chr:
    lda packet+1
    cmp #COLS
    bcc char_x_valid
    rts
char_x_valid:
    sta attr_x
    lda packet+2
    cmp #ROWS
    bcs end_chars
    sta attr_y
    lda packet+5
    cmp #2
    bcs end_chars
    sta attr_flags
    rep #$20
.a16
    lda packet+3
    beq bad_char_count
    cmp #(ROWS * COLS + 1)
    bcs bad_char_count
    sta attr_count
    dec a
    lsr a
    lsr a
    clc
    adc #6                      ; Last packed byte's offset
    cmp command_bytes
    bcs bad_char_count
    sep #$20
.a8
    ldy #6
char_group:
    lda packet,y
    sta attr_bits
    iny
    lda #4
    sta attr_groups
char_cell:
    jsr map_position
    lda attr_bits
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    jsr put_palette
    asl attr_bits
    asl attr_bits
    rep #$20
.a16
    dec attr_count
    sep #$20
.a8
    beq end_chars
    lda attr_flags
    bne char_column_order
    inc attr_x
    lda attr_x
    cmp #COLS
    bcc next_char
    stz attr_x
    inc attr_y
    lda attr_y
    cmp #ROWS
    bra char_bounds
char_column_order:
    inc attr_y
    lda attr_y
    cmp #ROWS
    bcc next_char
    stz attr_y
    inc attr_x
    lda attr_x
    cmp #COLS
char_bounds:
    bcs end_chars
next_char:
    dec attr_groups
    bne char_cell
    bra char_group
.a16
bad_char_count:
    sep #$20
.a8
end_chars:
    rts

receive_attribute_set:
    lda packet+1
    jsr apply_attribute_file
    lda packet+1
    and #$40
    beq attribute_set_done
    lda #0
    jmp set_mask_mode
attribute_set_done:
    rts

; A is the command flags byte. X walks the packed source, Y the tilemap.
apply_attribute_file:
    and #$3F
    cmp #ATTRIBUTE_FILE_COUNT
    bcs invalid_attribute_file
    sta attr_source
    lda attribute_files_valid
    beq invalid_attribute_file
    rep #$20
.a16
    lda attr_source
    and #$00FF
    asl a
    tax
    lda attribute_file_offsets,x
    tax
    sep #$20
.a8
    ldy #2 * 6
    lda #ROWS
    sta attr_y
attribute_file_row:
    lda #ATTRIBUTE_ROW_BYTES
    sta attr_groups
attribute_file_group:
    lda f:$7E0000+ATTRIBUTE_FILES,x
    sta attr_bits
    inx
    lda #4
    sta attr_x
attribute_file_cell:
    lda attr_bits
    lsr a
    lsr a
    lsr a
    lsr a
    and #$0C
    sta attr_value
    lda MAP_COPY+1,y
    and #$F3
    ora attr_value
    sta MAP_COPY+1,y
    asl attr_bits
    asl attr_bits
    iny
    iny
    dec attr_x
    bne attribute_file_cell
    dec attr_groups
    bne attribute_file_group
    rep #$20
.a16
    tya
    clc
    adc #2 * (32 - COLS)
    tay
    sep #$20
.a8
    dec attr_y
    bne attribute_file_row
    lda #1
    sta attributes_dirty
invalid_attribute_file:
    rts

; Return the WRAM map offset in X without touching the command cursor in Y.
map_position:
    rep #$20
.a16
    lda attr_y
    and #$00FF
    asl a
    tax
    lda attr_x
    and #$00FF
    asl a
    clc
    adc map_rows,x
    tax
    sep #$20
.a8
    rts

put_palette:
    and #3
    asl a
    asl a
    sta attr_value
write_palette_bits:
    lda MAP_COPY+1,x
    and #$F3                    ; Keep the upper tile index and display flags.
    ora attr_value
    sta MAP_COPY+1,x
    lda #1
    sta attributes_dirty
    rts

publish_attributes:
    ldx #MAP + MAP_VIEWPORT_OFFSET
    stx VMADD
    ldx #MAP_COPY
    stx A1T
    ldx #MAP_VIEWPORT_BYTES
    stx DAS
    stz A1B
    jsr copy_vram
    stz attributes_dirty
    rts

.segment "RODATA"
map_rows:
    .repeat ROWS, row
        .word 2 * (row * 32 + 6)
    .endrepeat
attribute_file_offsets:
    .repeat ATTRIBUTE_FILE_COUNT, file
        .word file * ATTRIBUTE_FILE_SIZE
    .endrepeat
