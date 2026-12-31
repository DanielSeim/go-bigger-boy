; SPDX-License-Identifier: GPL-3.0-or-later
; For a long move queue, copy the retained band once into free SPC RAM.
; Plan direct copies from that snapshot using only the admitted old and
; new region maps. Keep the original queue if the snapshot or records
; do not fit. Called after the current viewport has been invalidated.
.segment "LATE_CODE"
plan_vendor_scatter:
    stz vendor_scatter_active
    lda vendor_shift_needed
    cmp #VENDOR_SCATTER_MIN_MOVES
    bcc scatter_unavailable
    ; Queued uploads can still own the alternate viewport head.
    lda sound_queued_screen
    bne scatter_unavailable
    rep #$20
    .a16
    lda vendor_region_bytes
    clc
    adc #VENDOR_SAMPLE_STORAGE
    sta vendor_scatter_base
    clc
    adc vendor_saved_bytes
    bcs scatter_unavailable_wide
    ; The boot cache can still be live near the top of SPC RAM. Keep
    ; its complete interval free of scratch writes even after promotion.
    cmp #VENDOR_CACHE_START + 1
    bcs scatter_unavailable_wide
    sta vendor_scatter_end
    jsr build_vendor_scatter
    bcc scatter_unavailable_wide
    sep #$20
    .a8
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
    lda vendor_scatter_piece_end
    sec
    sbc vendor_scatter_cursor
    clc
    adc vendor_scatter_source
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
commit_scatter_records:
    lda vendor_scatter_records
    beq scatter_empty_plan
    tax
    ldy #VENDOR_WORK_BYTES
    ; Keep the committed record array separate from the admitted map.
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
