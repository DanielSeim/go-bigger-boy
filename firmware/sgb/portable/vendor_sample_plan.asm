; SPDX-License-Identifier: GPL-3.0-or-later
; Plan direct copies from the admitted old and new region maps. If
; there is room, snapshot the retained band so the copies can reorder
; it. Otherwise require ordered moves upward and run them back to front.
; Keep the original queue if neither plan fits.
.segment "LATE_CODE"
plan_vendor_scatter:
    stz vendor_scatter_active
    lda vendor_shift_needed
    cmp #VENDOR_SCATTER_MIN_MOVES
    bcs scatter_check_space
    ; A full screen can open wide gaps in a nearly full sample band.
    ; Even a short queue can then copy thousands of retained bytes twice.
    rep #$20
    .a16
    lda vendor_region_bytes
    sec
    sbc vendor_saved_bytes
    cmp #HALF_FRAME
    bcc scatter_unavailable_wide
    bra scatter_qualify_space
scatter_check_space:
    rep #$20
    .a16
scatter_qualify_space:
    lda vendor_region_bytes
    clc
    adc #VENDOR_SAMPLE_STORAGE
    sta vendor_scatter_base
    clc
    adc vendor_saved_bytes
    bcs scatter_use_in_place
    ; The boot cache can still be live near the top of SPC RAM. Keep
    ; its complete interval free of scratch writes even after promotion.
    cmp #VENDOR_CACHE_START + 1
    bcs scatter_use_in_place
    sta vendor_scatter_end
    bra scatter_build_plan
scatter_use_in_place:
    lda #VENDOR_SAMPLE_STORAGE
    sta vendor_scatter_base
    stz vendor_scatter_end
    sta vendor_move_source_floor
    sta vendor_move_dest_floor
scatter_build_plan:
    jsr build_vendor_scatter
    bcc scatter_unavailable_wide
    sep #$20
    .a8
    lda vendor_scatter_end+1
    beq scatter_unavailable
    inc vendor_scatter_active
    rts
.a16
scatter_unavailable_wide:
    sep #$20
    .a8
scatter_unavailable:
    rts

.a16
build_vendor_scatter:
    lda vendor_sample_regions
    jsr vendor_region_index
    stx vendor_scatter_old_end
    lda vendor_new_regions
    jsr vendor_region_index
    stx vendor_scatter_map_end
    stz vendor_scatter_records
    ldx #0
next_scatter_old_region:
    cpx vendor_scatter_old_end
    bne :+
    jmp commit_scatter_records
:
    stx vendor_scatter_old_offset
    lda vendor_saved_regions+2,x
    sta vendor_scatter_limit
    lda vendor_saved_regions,x
    sta vendor_scatter_cursor
    clc
    adc vendor_saved_regions+4,x
    sec
    sbc #VENDOR_SAMPLE_STORAGE
    clc
    adc vendor_scatter_base
    sta vendor_scatter_source
find_scatter_region:
    ldx #0
search_scatter_region:
    cpx vendor_scatter_map_end
    bne :+
    clc
    rts
:
    lda vendor_scatter_cursor
    cmp f:vendor_region_table,x
    bcc skip_scatter_region
    cmp f:vendor_region_table+2,x
    bcc scatter_region_found
skip_scatter_region:
    txa
    clc
    adc #VENDOR_REGION_SIZE
    tax
    bra search_scatter_region
scatter_region_found:
    lda f:vendor_region_table+2,x
    cmp vendor_scatter_limit
    bcc :+
    lda vendor_scatter_limit
:
    sta vendor_scatter_piece_end
    clc
    adc f:vendor_region_table+4,x
    sta vendor_scatter_dest_end
    lda vendor_scatter_end
    bne scatter_make_record
    ; Reversing this order is safe only when each source and destination
    ; starts at or above the preceding interval's exclusive end.
    lda f:vendor_region_table+4,x
    clc
    adc vendor_scatter_cursor
    cmp vendor_scatter_source
    bcc scatter_order_conflict
    cmp vendor_move_dest_floor
    bcc scatter_order_conflict
    lda vendor_scatter_source
    cmp vendor_move_source_floor
    bcc scatter_order_conflict
    lda vendor_scatter_dest_end
    sta vendor_move_dest_floor
scatter_make_record:
    lda vendor_scatter_piece_end
    sec
    sbc vendor_scatter_cursor
    clc
    adc vendor_scatter_source
    sta vendor_move_source_floor
    cmp vendor_scatter_dest_end
    beq scatter_next_piece
    ldx vendor_scatter_records
    cpx #VENDOR_SHIFT_MAX * VENDOR_SHIFT_SIZE
    bcc :+
    clc
    rts
:
    sta f:vendor_scatter_candidates,x
    lda vendor_scatter_dest_end
    sta f:vendor_scatter_candidates+2,x
    lda vendor_scatter_source
    sta f:vendor_scatter_candidates+4,x
    lda f:vendor_scatter_candidates,x
    sta vendor_scatter_source
    txa
    clc
    adc #VENDOR_SHIFT_SIZE
    sta vendor_scatter_records
    bra scatter_next_region
scatter_next_piece:
    sta vendor_scatter_source
scatter_next_region:
    lda vendor_scatter_piece_end
    sta vendor_scatter_cursor
    cmp vendor_scatter_limit
    beq :+
    jmp find_scatter_region
:
    lda vendor_scatter_old_offset
    clc
    adc #VENDOR_REGION_SIZE
    tax
    jmp next_scatter_old_region
scatter_order_conflict:
    clc
    rts
commit_scatter_records:
    lda vendor_scatter_records
    beq scatter_empty_plan
    tax
    ldy #VENDOR_WORK_BYTES
    ; Keep the committed record array separate from the admitted map.
    ; The SPC walks back to front, starting with the highest source.
write_scatter_records:
    .repeat VENDOR_SHIFT_SIZE
        dex
        dey
    .endrepeat
    lda f:vendor_scatter_candidates,x
    sta vendor_shift_args
    lda f:vendor_scatter_candidates+2,x
    sta vendor_shift_args+2
    lda f:vendor_scatter_candidates+4,x
    sta vendor_shift_args+4
    phx
    tyx
    lda vendor_shift_args
    sta f:vendor_region_table,x
    lda vendor_shift_args+2
    sta f:vendor_region_table+2,x
    lda vendor_shift_args+4
    sta f:vendor_region_table+4,x
    plx
    cpx #0
    bne write_scatter_records
    sty vendor_shift_end
    lda vendor_scatter_records
    lsr a
    lsr a
    lsr a
    sta vendor_shift_needed
    sec
    rts
scatter_empty_plan:
    clc
    rts
.a8
