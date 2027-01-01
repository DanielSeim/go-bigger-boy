; SPDX-License-Identifier: GPL-3.0-or-later
; Recognize the bounded caller-uploaded score format before replacing the
; resident player. Other valid SOU_TRN lists retain ordinary IPL transport.
.segment "CODE"

prepare_vendor_transfer:
    stz vendor_loading
    ldx sound_block_target
    cpx #$0400
    beq inspect_vendor_list
    sec
    rts
inspect_vendor_list:
    ldx #VENDOR_SCORE_BASE
    stx vendor_score_cursor
    ldx #0
    stx vendor_sample_cursor
    stx vendor_new_sample_start
    stx vendor_descriptor+20
    stx vendor_region_bytes
    stx vendor_new_regions
    stx vendor_unpacked_base
    stx vendor_unpacked_offset
    stz vendor_shift_needed
    ldx #VENDOR_WORK_BYTES
    stx vendor_shift_end
    stz vendor_retain_samples
    stz vendor_score_changed
    stz vendor_score_changed+1
    stz vendor_descriptor+2
    lda vendor_deferred_install
    bne restore_vendor_score_end
    lda audio_version
    cmp #$DB
    bne clear_vendor_masks
restore_vendor_score_end:
    ldx vendor_bank_end
    cpx #VENDOR_SAMPLE_LEGACY - 8 ; Full payload minus header and jump word.
    bcc clear_vendor_masks
    stx vendor_score_cursor
clear_vendor_masks:
    stz vendor_asset_flags
    ldx #11
clear_vendor_catalog:
    stz vendor_descriptor+6,x
    dex
    bpl clear_vendor_catalog
    ldx #0
vendor_inspect_block:
    jsr read_sound_header
    ldy sound_block_length
    bne classify_vendor_block
    jmp qualify_vendor_extents
classify_vendor_block:
    rep #$20
    .a16
    lda sound_block_target
    cmp #VENDOR_SCORE_BASE
    bcc ordinary_vendor_block
    beq restart_vendor_score
    cmp vendor_score_cursor
    beq advance_vendor_score
    bra classify_non_score
restart_vendor_score:
    cpy #4
    bcc advance_vendor_score
    lda f:$7E0000+SOUND_DATA,x
    cmp #$4247
    bne first_vendor_word
    lda f:$7E0002+SOUND_DATA,x
    and #$00FF
    cmp #$0053
    beq ordinary_vendor_block
first_vendor_word:
    lda sound_block_target
advance_vendor_score:
    clc
    adc sound_block_length
    cmp #VENDOR_SCORE_END + 1
    bcs ordinary_vendor_block
    sta vendor_score_cursor
    inc vendor_score_changed
    jmp advance_vendor_block
classify_non_score:
    cmp #VENDOR_SAMPLE_LEGACY
    bcs classify_vendor_asset
ordinary_vendor_block:
    sep #$20
    .a8
    sec
    rts
    .a16
classify_vendor_asset:
    ldy vendor_sample_cursor
    bne continue_vendor_samples
    cmp #$4B00
    bcc begin_vendor_samples
    cmp #VENDOR_SAMPLE_DOCUMENTED
    bcs check_extended_sample_start
    jmp classify_vendor_metadata
check_extended_sample_start:
    cmp #VENDOR_SAMPLE_DOCUMENTED_END
    bcs ordinary_vendor_block
    ; A sample-only upload can be extended in a later transaction,
    ; even if the new run is separated from or below the last run.
    tay
    jsr retain_bound_sample_regions
    bcs extend_prior_sample_map
    lda vendor_sample_staged
    and #$00FF
    beq start_extended_span
    lda vendor_score_changed
    bne start_extended_span
extend_prior_sample_map:
    lda vendor_sample_start
    sta vendor_new_sample_start
    jsr initialize_vendor_region_map
    tya
    bra vendor_sample
start_extended_span:
    tya
begin_vendor_samples:
    sta vendor_new_sample_start
    bra vendor_sample
continue_vendor_samples:
    cmp vendor_sample_cursor
    beq vendor_sample
    cmp #VENDOR_SAMPLE_DOCUMENTED
    bcc sample_metadata_block
    ldy vendor_new_sample_start
    cpy #VENDOR_SAMPLE_DOCUMENTED
    bcs vendor_sample
sample_metadata_block:
    jmp classify_vendor_metadata
vendor_sample:
    clc
    adc sound_block_length
    bcs ordinary_vendor_block
    ldy vendor_new_sample_start
    cpy #VENDOR_SAMPLE_DOCUMENTED
    bcs extended_vendor_samples
    cmp #$4B01
    bcs ordinary_vendor_block
    bra save_vendor_sample_end
extended_vendor_samples:
    cmp #VENDOR_SAMPLE_DOCUMENTED_END + 1
    bcs ordinary_vendor_block
    jmp admit_extended_sample
save_vendor_sample_end:
    sta vendor_sample_cursor
    lda #VENDOR_ASSET_SAMPLES
    jmp mark_vendor_asset

; Merge adjacent uncommitted ranges before assigning any SPC addresses.
; Existing samples keep the same packed addresses across later uploads.
; A = exclusive original end, X = offset of the block's data.
.a16
extend_vendor_region:
    sta vendor_block_end
    phx
    lda vendor_region_bytes
    clc
    adc sound_block_length
    cmp #(VENDOR_SAMPLE_STORAGE_END - VENDOR_SAMPLE_STORAGE) + 1
    bcs reject_vendor_region
    pha
    jmp insert_new_vendor_region
finish_vendor_insert:
    pla
    sta vendor_region_bytes
    plx
    lda vendor_block_end
    sec
    rts
reject_vendor_region_end:
    pla
reject_vendor_region:
    plx
    clc
    rts

vendor_region_index:
    asl a
    sta vendor_index_temp
    asl a
    clc
    adc vendor_index_temp
    tax
    rts

invalid_vendor_region:
    sep #$20
    .a8
    jmp invalid_vendor_list
.a16
vendor_directory:
    lda sound_block_target
    bit #3                     ; Entry and length must be word-pair aligned.
    beq vendor_directory_aligned
    jmp ordinary_sound_list
vendor_directory_aligned:
    and #$007F
    lsr a
    lsr a
    tay                       ; First entry
    lda sound_block_length
    bit #3
    bne ordinary_sound_list
    lsr a
    lsr a
    sty vendor_metadata_end
    clc
    adc vendor_metadata_end
    cmp #33
    bcs ordinary_sound_list
    sta vendor_metadata_end
vendor_directory_entries:
    phx
    jsr vendor_catalog_index
    bit vendor_descriptor+6,x
    bne reject_vendor_catalog
    ora vendor_descriptor+6,x
    sta vendor_descriptor+6,x
    plx
    iny
    cpy vendor_metadata_end
    bcc vendor_directory_entries
    lda #VENDOR_ASSET_DIRECTORY
    bra mark_vendor_asset
vendor_instrument:
    lda sound_block_target
    clc
    adc sound_block_length
    cmp #$4DB1
    bcs ordinary_sound_list
    sec
    sbc #$4C30
    jsr vendor_divide_six
    bcc ordinary_sound_list
    sty vendor_metadata_end
    lda sound_block_target
    sec
    sbc #$4C30
    jsr vendor_divide_six
    bcc ordinary_sound_list
vendor_instrument_entries:
    phx
    jsr vendor_catalog_index
    bit vendor_descriptor+10,x
    bne reject_vendor_catalog
    ora vendor_descriptor+10,x
    sta vendor_descriptor+10,x
    plx
    iny
    cpy vendor_metadata_end
    bcc vendor_instrument_entries
    lda #VENDOR_ASSET_INSTRUMENTS
mark_vendor_asset:
    sep #$20
    .a8
    ora vendor_asset_flags
    sta vendor_asset_flags
    rep #$20
    .a16
advance_vendor_block:
    txa
    clc
    adc sound_block_length
    tax
    sep #$20
    .a8
    jmp vendor_inspect_block
.a16
ordinary_sound_list:
    sep #$20
    .a8
    sec
    rts
reject_vendor_catalog:
    plx
    bra ordinary_sound_list

.a16
classify_vendor_metadata:
    cmp #$4B00
    bcc ordinary_sound_list
    cmp #$4B80
    bcc vendor_directory_allowed
    cmp #$4C30
    bcc ordinary_sound_list
    cmp #$4DB0
    bcs ordinary_sound_list
    jmp vendor_instrument
vendor_directory_allowed:
    jmp vendor_directory

vendor_divide_six:
    ldy #0
    cmp #0
@next:
    beq @aligned
    sbc #6
    bcc @unaligned
    iny
    cmp #0
    bra @next
@aligned:
    sec
@unaligned:
    rts

vendor_catalog_index:
    tya
    .repeat 3
        lsr a
    .endrepeat
    and #$FFFE
    tax
    phy
    tya
    and #15
    asl a
    tay
    lda vendor_index_bits,y
    ply
    rts
vendor_index_bits:
    .word $0001,$0002,$0004,$0008,$0010,$0020,$0040,$0080
    .word $0100,$0200,$0400,$0800,$1000,$2000,$4000,$8000
.a8

qualify_vendor_extents:
    lda vendor_score_changed
    beq require_prior_vendor_bank
    ldx vendor_score_cursor
    cpx #VENDOR_SCORE_BASE + 6
    bcc invalid_vendor_list
    stx vendor_new_end
    jmp check_prior_assets_for_score
invalid_vendor_list:
    clc
    rts
require_prior_vendor_bank:
    lda vendor_deferred_install
    bne load_prior_vendor_bank
    lda audio_version
    cmp #$DB
    bne check_initial_assets
load_prior_vendor_bank:
    ldx vendor_bank_end
    cpx #VENDOR_SCORE_BASE + 6
    bcc check_assets_before_score
    stx vendor_new_end
    ldy vendor_sample_end
    lda vendor_retain_samples
    beq check_prior_sample_flags
    jmp qualify_retained_sample_map
check_prior_sample_flags:
    lda vendor_asset_flags
    beq restore_vendor_extent
    and #VENDOR_ASSET_SAMPLES
    beq :+
    jmp qualify_vendor_assets
:
    ; A table-only upload can complete a pending catalog or update slots
    ; already associated with the current sample extent. The SPC validates
    ; the complete merged catalog before exposing its directory.
    jmp merge_prior_catalog
check_initial_assets:
    ldy #0
    jmp stage_assets_without_score
check_assets_before_score:
    ldy vendor_sample_end
    jmp stage_assets_without_score
restore_vendor_extent_metadata:
    ldx vendor_sample_start
    stx vendor_new_sample_start
    rep #$20
    .a16
    jsr restore_vendor_regions_wide
    sep #$20
    .a8
    rts

.a16
restore_vendor_regions_wide:
    jsr load_vendor_region_extents
    bra copy_saved_vendor_regions
initialize_vendor_region_map:
    ; SOU_TRN discarded the previous viewport. The scratch lies after
    ; the packed sound queue and is released before row capture resumes.
    jsr load_vendor_region_extents
    phx
    phy
    ldx #vendor_saved_regions
    ldy #.loword(vendor_preflight_table)
    bra copy_vendor_region_and_restore
load_vendor_region_extents:
    phx
    lda vendor_saved_bytes
    sta vendor_region_bytes
    sta vendor_unpacked_base
    lda vendor_sample_regions
    sta vendor_new_regions
    jsr vendor_region_index
    stx vendor_unpacked_offset
    stx vendor_upload_region
    plx
    rts
copy_saved_vendor_regions:
    phx
    phy
    ldx #vendor_saved_regions
    ldy #.loword(vendor_region_table)
copy_vendor_region_and_restore:
    jsr copy_vendor_region_words
    ply
    plx
    rts
copy_vendor_region_words:
    lda vendor_upload_region
    beq @done
    dec a
    phb
    mvn #$7E,#$7E
    plb
@done:
    rts
.a8
restore_vendor_extent:
    jmp reuse_score_assets
merge_vendor_catalog:
    ldx #2
    rep #$20
    .a16
restore_vendor_sources:
    lda vendor_source_mask,x
    ora vendor_descriptor+6,x
    sta vendor_descriptor+6,x
    dex
    dex
    bpl restore_vendor_sources
    ldx #6
restore_vendor_instruments:
    lda vendor_instrument_mask,x
    ora vendor_descriptor+10,x
    sta vendor_descriptor+10,x
    dex
    dex
    bpl restore_vendor_instruments
    sep #$20
    .a8
qualify_vendor_assets:
    lda vendor_asset_flags
    bit #VENDOR_ASSET_SAMPLES
    beq vendor_extents_ready
    cmp #VENDOR_ASSET_SAMPLES | VENDOR_ASSET_CATALOG
    beq select_new_sample_end
    cmp #VENDOR_ASSET_SAMPLES
    bne invalid_sample_extent
    ldx vendor_new_sample_start
    cpx #VENDOR_SAMPLE_DOCUMENTED
    bcs select_new_sample_end
invalid_sample_extent:
    jmp invalid_vendor_list
select_new_sample_end:
    ldy vendor_sample_cursor
vendor_extents_ready:
    ldx vendor_new_end
    ; A legacy low sample span shares the top half of score memory.
    cpy #0
    beq store_vendor_extents
    lda vendor_new_sample_start+1
    cmp #>VENDOR_SAMPLE_DOCUMENTED
    bcs store_vendor_extents
    cpx vendor_new_sample_start
    bcc store_vendor_extents
    beq store_vendor_extents
    jmp invalid_vendor_list
store_vendor_extents:
    stx vendor_descriptor
    sty vendor_descriptor+3
    ldx vendor_new_sample_start
    stx vendor_descriptor+18
    cpy #0
    bne qualify_sampled_instruments
    jmp qualify_unsampled_instruments
qualify_sampled_instruments:
    jsr vendor_catalog_flags
    cmp #VENDOR_ASSET_CATALOG
    bne store_empty_vendor_catalog
    lda vendor_descriptor+6
    ora vendor_descriptor+7
    ora vendor_descriptor+8
    ora vendor_descriptor+9
    beq store_vendor_descriptor
    lda #1
    bra store_vendor_descriptor
store_empty_vendor_catalog:
    lda #0
store_vendor_descriptor:
    ora vendor_descriptor+2
    sta vendor_descriptor+2
    ; Only the finished relocation map is sent to the SPC or retained.
    lda vendor_new_regions
    cmp #VENDOR_MAX_REGIONS+1
    bcs vendor_out_of_regions
    lda vendor_asset_flags
    bit #VENDOR_ASSET_SAMPLES
    beq :+
    jsr commit_vendor_region_map
:
    lda #1
    sta vendor_loading
    sec
    rts
vendor_out_of_regions:
    clc
    rts
finish_vendor_transfer:
    lda audio_version
    cmp #$DB
    bne begin_vendor_install
    jmp send_vendor_descriptor
begin_vendor_install:
    ldx #vendor_spc_end - vendor_spc
    lda vendor_cache_pristine
    beq vendor_install_end_ready
    ldy vendor_cache_cutoff
    beq vendor_install_end_ready
    cpy #vendor_spc_end - vendor_spc
    bcs vendor_install_end_ready
    tyx
vendor_install_end_ready:
    stx vendor_install_end
    stz resident_image_valid
    stz APU2
    lda #2
    sta APU3
    jsr start_vendor_block
    bcc vendor_install_not_started
    ldx #0
    stx vendor_install_offset
    inc vendor_install_phase
vendor_install_not_started:
    rts

; The screen data is already in SPC RAM. Leave the IPL waiting for its
; next byte between short slices so the host can read ICD rows and packets.
; Send at most 16 bytes before returning to the polling loop. The faster
; fallback can finish the first score even after a cache-sized preload.
service_vendor_install:
    lda #16
    sta vendor_install_slice
    ldx vendor_install_offset
    lda vendor_install_phase
    cmp #1
    beq upload_vendor_program
    jmp upload_vendor_extension
upload_vendor_program:
    lda f:$018000+(vendor_spc-resident_spc),x
    sta APU1
    txa
    sta APU0
    ; Acknowledge each byte in the hot loop without two nested calls.
    ; Keep the same bounded wait and return to polling at the slice limit.
    ldy #$FFFF
wait_vendor_program_byte:
    cmp APU0
    beq vendor_program_byte_sent
    dey
    bne wait_vendor_program_byte
    jmp vendor_install_failed
vendor_program_byte_sent:
    inx
    cpx vendor_install_end
    beq vendor_program_installed
    dec vendor_install_slice
    bne upload_vendor_program
    jmp pause_vendor_install
vendor_program_installed:
    txa
    clc
    adc #2
    ora #1
    sta sound_upload_token
    cpx #vendor_spc_end - vendor_spc
    beq check_vendor_extension
    jmp promote_vendor_suffix
check_vendor_extension:
    lda vendor_boot_extension
    bne jump_vendor_driver_ready
    ; Keep resident code out of the writable sample directory and
    ; per-voice records. The IPL loads this block above caller assets.
    stz APU2
    lda #$50
    sta APU3
    jsr start_vendor_block
    bcc jump_vendor_install_failed
    ldx #0
    inc vendor_install_phase
    bra pause_vendor_install
upload_vendor_extension:
    lda f:$018000+(vendor_extension-resident_spc),x
    jsr send_vendor_program_byte
    bcc jump_vendor_install_failed
    cpx #vendor_extension_end - vendor_extension
    beq vendor_extension_installed
    dec vendor_install_slice
    bne upload_vendor_extension
pause_vendor_install:
    stx vendor_install_offset
    rts
jump_vendor_driver_ready:
    jmp vendor_driver_image_ready
jump_vendor_install_failed:
    jmp lose_sound_driver
vendor_extension_installed:
    txa
    clc
    adc #2
    ora #1
    sta sound_upload_token
.segment "LATE_CODE"
vendor_driver_image_ready:
    stz vendor_install_phase
    lda vendor_prefetch
    bne vendor_prefetch_finished
    jsr send_vendor_install_descriptor
    bcc vendor_install_failed
    ; A full retired suffix takes roughly eight NTSC fields to clear.
    ; Leave time for the driver to arm after the bounded cleanup.
    lda #16
    sta vendor_ready_budget
    jmp complete_sound_upload
vendor_prefetch_finished:
    inc vendor_prefetch
    rts
vendor_install_failed:
    jmp lose_sound_driver
promote_vendor_suffix:
    stz vendor_prefetch
    ; The IPL has restored the overwritten prefix at its final address.
    ; Start the existing copier at the first page still owned by the cache.
    ldx #VENDOR_CACHE_CURSOR
    stx APU2
    jsr start_vendor_block
    bcc vendor_suffix_failed
    ldx #0
    lda vendor_cache_cutoff+1
    jsr send_vendor_program_byte
    bcc vendor_suffix_failed
    lda #3
    sta sound_upload_token
    stz vendor_install_phase
    ; Keep the queued SOUND with its descriptor while the copier runs.
    ; Its completion returns through the same deferred launch as a full copy.
    lda #1
    sta vendor_deferred_install
    jmp promote_vendor_cache
vendor_suffix_failed:
    jmp lose_sound_driver
.segment "CODE"
send_vendor_program_byte:
    sta APU1
    txa
    sta APU0
    jsr wait_audio_echo
    inx
    rts
.segment "LATE_CODE"
restore_deferred_score:
    lda vendor_deferred_install
    beq rejected_score_done
    ; Parsing reused the waiting player's descriptor and region table.
    ; Restore only the previously admitted score, samples, and slots.
    stz vendor_asset_flags
    stz vendor_retain_samples
    stz vendor_descriptor+2
    ldx #11
clear_rejected_catalog:
    stz vendor_descriptor+6,x
    dex
    bpl clear_rejected_catalog
    ldx vendor_bank_end
    stx vendor_new_end
    ldy vendor_sample_end
    jsr reuse_score_assets
    stz vendor_loading
rejected_score_done:
    rts

prefetch_vendor_program:
    lda vendor_prefetch
    ora vendor_cache_active
    bne vendor_prefetch_done
    lda vendor_boot_extension
    beq vendor_prefetch_done
    ldx vendor_cache_cutoff
    beq vendor_prefetch_done
    ; Start a block even if the next request can interrupt the first
    ; slice. The IPL needs an accepted byte zero before any new header.
    inc vendor_prefetch
    jsr begin_vendor_install
    bcc vendor_prefetch_failed
    ldx #0
    lda f:$018000+(vendor_spc-resident_spc),x
    jsr send_vendor_program_byte
    bcc vendor_prefetch_failed
    stx vendor_install_offset
    rts
vendor_prefetch_failed:
    jmp audio_offline
vendor_prefetch_done:
    rts

interrupt_vendor_prefetch:
    ; A validated SOU_TRN consumes the next IPL block header. The
    ; token starts after the last acknowledged byte and wraps at 256.
    lda vendor_install_offset
    clc
    adc #2
    ora #1
    sta sound_upload_token
    stz vendor_prefetch
    stz vendor_install_phase
    rts

launch_prefetched_vendor:
    stz vendor_prefetch
    jsr send_vendor_install_descriptor
    bcs :+
    jmp lose_sound_driver
:
    lda #16
    sta vendor_ready_budget
    jmp complete_sound_upload

send_vendor_install_descriptor:
    ; A subsequent external program or the score parser may have reused
    ; this scratch area, so install the cleanup helper only when needed.
    ldx #VENDOR_CACHE_CLEANUP
    stx APU2
    jsr start_vendor_block
    bcc retired_cache_upload_done
    ldx #0
upload_retired_cache_code:
    lda f:$018000+(vendor_cache_cleanup-resident_spc),x
    jsr send_vendor_program_byte
    bcc retired_cache_upload_done
    cpx #vendor_cache_cleanup_end - vendor_cache_cleanup
    bne upload_retired_cache_code
    txa
    clc
    adc #2
    ora #1
    sta sound_upload_token
    lda #>VENDOR_CACHE_CLEANUP
    bra vendor_reload_launch_map
retired_cache_upload_done:
    rts
.segment "CODE"
send_vendor_descriptor:
    lda #4
vendor_set_launch_page:
    sta vendor_launch_page
    ldx #$0510
    stx APU2
    jsr start_vendor_block
    bcs vendor_descriptor_started
    rts
vendor_descriptor_started:
    jsr vendor_descriptor_gain
    sta vendor_descriptor+5
    lda vendor_new_regions
    sta vendor_descriptor+20
    rep #$20
    .a16
    ; Encode the occupied end rounded up to a page. Convert to the
    ; largest echo delay whose ring fits above that page.
    lda vendor_region_bytes
    clc
    adc #VENDOR_SAMPLE_STORAGE + $FF
    xba
    and #$00FF
    sta vendor_index_temp
    lda #$00FF
    sec
    sbc vendor_index_temp
    lsr a
    lsr a
    lsr a
    sep #$20
    .a8
    sta vendor_descriptor+21
    ldx #0
upload_vendor_descriptor:
    lda vendor_descriptor,x
    sta APU1
    txa
    sta APU0
    jsr wait_audio_echo
    bcc vendor_descriptor_done
    inx
    cpx #22
    bne upload_vendor_descriptor
    lda #23
    sta sound_upload_token
    lda vendor_launch_page
    cmp #>VENDOR_CACHE_CLEANUP
    bne descriptor_block_done
    ; Only an incremental install can leave the unoccupied cache suffix.
    ; Extend this internal descriptor with the exact range of that suffix.
    jsr upload_retired_cache_range
    bcc vendor_descriptor_done
descriptor_block_done:
    lda vendor_new_regions
    beq launch_vendor_descriptor
    rep #$20
    .a16
    lda vendor_new_regions
    jsr vendor_region_index
    stx vendor_upload_region
    sep #$20
    .a8
    ldx #VENDOR_REGION_RAM
    stx APU2
    jsr start_vendor_block
    bcc vendor_descriptor_done
    ldx #0
upload_vendor_regions:
    lda f:vendor_region_table,x
    sta APU1
    txa
    sta APU0
    jsr wait_audio_echo
    bcc vendor_descriptor_done
    inx
    cpx vendor_upload_region
    bne upload_vendor_regions
    txa
    clc
    adc #2
    ora #1
    sta sound_upload_token
launch_vendor_descriptor:
    stz APU1
    stz APU2
    lda vendor_launch_page
    sta APU3
    lda sound_upload_token
    sta APU0
    jsr wait_audio_echo
    bcs remember_vendor_extents
vendor_descriptor_done:
    rts
.segment "LATE_CODE"
vendor_descriptor_gain:
    ; Only an owned driver publishes a gain before returning to IPL.
    lda audio_version
    cmp #$DB
    beq descriptor_keep_gain
    cmp #$C4
    bcc descriptor_default_gain
    cmp #$CB
    bcc descriptor_keep_gain
descriptor_default_gain:
    lda #$60
    rts
descriptor_keep_gain:
    lda #$FF
    rts

vendor_reload_launch_map:
    ; DATA_TRN can reuse the working map while the driver installs.
    pha
    rep #$20
    .a16
    jsr restore_vendor_regions_wide
    sep #$20
    .a8
    pla
    jmp vendor_set_launch_page
upload_retired_cache_range:
    rep #$20
    .a16
    lda vendor_region_bytes
    clc
    adc #VENDOR_SAMPLE_STORAGE
    cmp #VENDOR_CACHE_START
    bcs retired_cache_first_byte
    lda #VENDOR_CACHE_START
retired_cache_first_byte:
    sta vendor_index_temp
    sep #$20
    .a8
    lda vendor_index_temp
    jsr send_vendor_program_byte
    bcc retired_cache_range_done
    lda vendor_index_temp+1
    jsr send_vendor_program_byte
    bcc retired_cache_range_done
    lda #<VENDOR_CACHE_END
    jsr send_vendor_program_byte
    bcc retired_cache_range_done
    lda #>VENDOR_CACHE_END
    jsr send_vendor_program_byte
    bcc retired_cache_range_done
    txa
    clc
    adc #2
    ora #1
    sta sound_upload_token
    sec
retired_cache_range_done:
    rts
.segment "CODE"
remember_vendor_extents:
    ldx vendor_descriptor
    stx vendor_bank_end
    ldx vendor_descriptor+3
    stx vendor_sample_end
    ldx vendor_new_sample_start
    stx vendor_sample_start
    ldx vendor_region_bytes
    stx vendor_saved_bytes
    ldx vendor_new_regions
    stx vendor_sample_regions
    rep #$20
    .a16
    txa
    jsr vendor_region_index
    bra save_region_test
save_region_word:
    dex
    dex
    lda f:vendor_region_table,x
    sta vendor_saved_regions,x
save_region_test:
    cpx #0
    bne save_region_word
    sep #$20
    .a8
    jsr remember_vendor_catalog_flags
    stz vendor_sample_staged
    ldx vendor_new_sample_start
    cpx #VENDOR_SAMPLE_DOCUMENTED
    bcc save_vendor_catalog
    lda vendor_descriptor+2
    and #$7F
    bne save_vendor_catalog
    inc vendor_sample_staged
save_vendor_catalog:
    ldx #2
    rep #$20
    .a16
save_vendor_sources:
    lda vendor_descriptor+6,x
    sta vendor_source_mask,x
    dex
    dex
    bpl save_vendor_sources
    ldx #6
save_vendor_instruments:
    lda vendor_descriptor+10,x
    sta vendor_instrument_mask,x
    dex
    dex
    bpl save_vendor_instruments
    sep #$20
    .a8
    sec
    rts
start_vendor_block:
    lda #1
    sta APU1
    lda sound_upload_token
    sta APU0
    jmp wait_audio_echo
receive_vendor_sound:
    lda packet+4
    cmp #$80
    beq stage_vendor_sound
    cmp #$10
    bcs vendor_sound_done
stage_vendor_sound:
    sta APU2
    lda packet+3
    sta APU1
    lda #2
    sta APU3
    jsr send_audio_command
    bcc vendor_sound_offline
    lda packet+1
    sta APU1
    lda packet+2
    sta APU2
    stz APU3
    jsr send_audio_command
    bcc vendor_sound_offline
vendor_sound_done:
    rts
vendor_sound_offline:
    jmp audio_offline

.segment "LATE_CODE"
.a16
admit_extended_sample:
    sta vendor_block_end
    lda vendor_retain_samples
    and #$00FF
    beq check_new_vendor_overlap
    phx
    lda vendor_sample_regions
    jsr vendor_region_index
retained_sample_patch_next:
    .repeat VENDOR_REGION_SIZE
        dex
    .endrepeat
    lda sound_block_target
    cmp vendor_saved_regions,x
    bcc retained_sample_patch_continue
    lda vendor_block_end
    cmp vendor_saved_regions+2,x
    bcc retained_sample_patch_hit
    beq retained_sample_patch_hit
retained_sample_patch_continue:
    cpx #0
    bne retained_sample_patch_next
    plx
    bra check_vendor_overlap

check_new_vendor_overlap:
    ; A new list may overwrite its own bytes before addresses are
    ; assigned. Previously staged samples keep their admission rules.
    lda vendor_unpacked_offset
    bne admit_direct_sample
check_vendor_overlap:
    lda vendor_new_regions
    beq admit_direct_sample
    ; Charge only new bytes and preserve contiguous BRR chains.
    lda vendor_block_end
    sta vendor_overlap_end
    lda sound_block_target
    sta vendor_overlap_start
    phx
    jsl $020000 + find_partial_vendor_overlap
    plx
    bcc admit_direct_sample
    lda sound_block_length
    pha
    phx
    jsl $020000 + admit_overlapping_vendor_regions
    plx
    pla
    sta sound_block_length
    bcc reject_overlapping_vendor_regions
    lda vendor_overlap_start
    sta sound_block_target
    lda vendor_overlap_end
    jmp save_vendor_sample_end
reject_overlapping_vendor_regions:
    jmp invalid_vendor_region
admit_direct_sample:
    lda vendor_block_end
    jsr extend_vendor_region
    bcs admit_sample_end
    jmp invalid_vendor_region
retained_sample_patch_hit:
    plx
    lda vendor_block_end
admit_sample_end:
    jmp save_vendor_sample_end
.a8
merge_prior_catalog:
    cpy #0
    bne @restore
    cmp #VENDOR_ASSET_INSTRUMENTS
    beq @restore
    jmp invalid_vendor_list
@restore:
    jsr restore_vendor_extent_metadata
    jsr merge_vendor_catalog
    jmp vendor_extents_ready

qualify_unsampled_instruments:
    jsr vendor_catalog_flags
    and #VENDOR_ASSET_INSTRUMENTS
    beq @qualified
    ; The SPC validates that every admitted descriptor produces noise.
    lda #1
@qualified:
    jmp store_vendor_descriptor

vendor_catalog_flags:
    lda vendor_asset_flags
    bit #VENDOR_ASSET_SAMPLES
    beq merge_vendor_catalog_flags
    ; Preserve Y, which may hold the exclusive sample end for the descriptor.
    lda vendor_retain_samples
    beq reload_vendor_catalog_flags
    lda vendor_asset_flags
merge_vendor_catalog_flags:
    ora vendor_staged_catalog
    bra vendor_mask_catalog
reload_vendor_catalog_flags:
    lda vendor_asset_flags
vendor_mask_catalog:
    and #VENDOR_ASSET_CATALOG
    rts

remember_vendor_catalog_flags:
    lda vendor_bank_end
    ora vendor_bank_end+1
    bne remember_catalog_with_score
    lda vendor_asset_flags
    ora vendor_staged_catalog
    and #VENDOR_ASSET_CATALOG
    bra store_remembered_catalog
remember_catalog_with_score:
    jsr vendor_catalog_flags
store_remembered_catalog:
    sta vendor_staged_catalog
    rts

stage_assets_without_score:
    ; A first score may follow its own directory, instruments and
    ; documented samples. Keep their extents while awaiting the score.
    lda vendor_deferred_install
    bne stage_existing_first_assets
    ; A new series may follow an executable that returned to IPL.
    ; Old catalog masks and sample extents cannot be used in that case.
    ldy #0
    sty vendor_sample_end
    sty vendor_bank_end
stage_existing_first_assets:
    lda vendor_asset_flags
    beq reject_assets_before_score
    stz vendor_new_end
    stz vendor_new_end+1
    bit #VENDOR_ASSET_SAMPLES
    beq stage_catalog_before_score
    ldx vendor_new_sample_start
    cpx #VENDOR_SAMPLE_DOCUMENTED
    bcc reject_assets_before_score
    ldy vendor_sample_cursor
    lda vendor_deferred_install
    beq qualify_staged_assets
    jsr merge_vendor_catalog
    bra qualify_staged_assets
stage_catalog_before_score:
    lda vendor_deferred_install
    beq qualify_staged_assets
    jsr restore_vendor_extent_metadata
    jsr merge_vendor_catalog
qualify_staged_assets:
    jmp vendor_extents_ready
reject_assets_before_score:
    jmp invalid_vendor_list

check_prior_assets_for_score:
    lda vendor_deferred_install
    beq check_active_score_assets
    ldx vendor_bank_end
    bne check_retained_score_assets
    ; Bind assets that arrived before the first score.
    lda vendor_asset_flags
    bit #VENDOR_ASSET_SAMPLES
    bne qualify_new_first_score_assets
    ldy vendor_sample_end
    jsr restore_vendor_extent_metadata
    jsr merge_vendor_catalog
    jmp vendor_extents_ready
check_active_score_assets:
    lda audio_state
    cmp #1
    bne qualify_first_score_assets
    lda audio_version
    cmp #$DB
    bne qualify_first_score_assets
check_retained_score_assets:
    lda vendor_retain_samples
    bne qualify_retained_sample_map
    lda vendor_asset_flags
    bit #VENDOR_ASSET_SAMPLES
    bne qualify_first_score_assets
    ldy vendor_sample_end
    bne reuse_score_assets
    lda vendor_staged_catalog
    bit #VENDOR_ASSET_INSTRUMENTS
    bne reuse_score_assets
    bra qualify_first_score_assets
reuse_score_assets:
    ; A score-only write can overwrite a legacy BRR chain in place.
    ; Keep the admitted extent so the SPC can validate the resulting bytes.
    jsr restore_vendor_extent_metadata
    jsr merge_vendor_catalog
    ldx vendor_sample_start
    cpx #VENDOR_SAMPLE_DOCUMENTED
    bcs @check_extent
    cpy #0
    beq @check_extent
    cpx vendor_new_end
    bcs @check_extent
    lda #$80                  ; Retained overlap flag, separate from catalog bit 0.
    sta vendor_descriptor+2
    ldx vendor_new_end
    jmp store_vendor_extents
@check_extent:
    jmp vendor_extents_ready
qualify_new_first_score_assets:
    ; Only bind an earlier catalog when it arrived before its samples.
    ; A second asset set keeps the standard replacement behavior.
    ldx vendor_sample_end
    bne qualify_first_score_assets
    jsr merge_vendor_catalog
    lda vendor_staged_catalog
    ora vendor_asset_flags
    sta vendor_asset_flags
qualify_first_score_assets:
    ldy #0
    jmp qualify_vendor_assets

qualify_retained_sample_map:
    ldy vendor_sample_cursor
    jsr merge_vendor_catalog
    jmp vendor_extents_ready

; A ready or deferred score can retain its bound packed ranges. Legacy
; spans and staged catalogs keep their existing admission rules.
.a16
retain_bound_sample_regions:
    sep #$20
    .a8
    lda vendor_deferred_install
    bne check_retained_sample_catalog
    lda audio_state
    cmp #1
    bne reject_retained_sample_map
    lda audio_version
    cmp #$DB
    bne reject_retained_sample_map
check_retained_sample_catalog:
    lda vendor_sample_staged
    bne reject_retained_sample_map
    lda vendor_staged_catalog
    cmp #VENDOR_ASSET_CATALOG
    bne reject_retained_sample_map
    lda vendor_sample_regions
    beq reject_retained_sample_map
    lda #1
    sta vendor_retain_samples
    sec
    bra return_retained_sample_map
reject_retained_sample_map:
    clc
return_retained_sample_map:
    rep #$20
    .a16
    rts
.a8

; Check the whole map before mutating it. Joining a retained neighbor
; may need a move because its bytes already have an SPC address.
.a16
insert_new_vendor_region:
    lda vendor_new_regions
    jsr vendor_region_index
    stx vendor_list_end
    ldy #$FFFF
    sty vendor_merge_left
    sty vendor_merge_right
    sty vendor_gap_left
    sty vendor_gap_right
    ldx #0
@find:
    cpx vendor_list_end
    beq @merge
    lda sound_block_target
    cmp f:vendor_preflight_table+2,x
    bcc @check_right
    bne @next
    cpx vendor_unpacked_offset
    bcs :+
    stx vendor_gap_left
    bra @next
:
    stx vendor_merge_left
    bra @next
@check_right:
    lda vendor_block_end
    cmp f:vendor_preflight_table,x
    bcc @next
    bne @reject
    cpx vendor_unpacked_offset
    bcs :+
    stx vendor_gap_right
    bra @next
:
    stx vendor_merge_right
@next:
    txa
    clc
    adc #VENDOR_REGION_SIZE
    tax
    bra @find
@reject:
    jmp reject_vendor_region_end
@merge:
    ; A new range on one side and an installed range on the other can
    ; share the installed range's translation after a single gap move.
    ldx vendor_gap_left
    bmi @check_mixed_left
    ldx vendor_merge_right
    bmi @check_mixed_left
    jmp merge_mixed_vendor_right
@check_mixed_left:
    ldx vendor_gap_right
    bmi @merge_unpacked
    ldx vendor_merge_left
    bmi @merge_unpacked
    jmp merge_mixed_vendor_left
@merge_unpacked:
    ldx vendor_merge_left
    bmi @no_left
    ldy vendor_merge_right
    bpl :+
    jmp @extend_left
:
    tyx
    lda f:vendor_preflight_table+2,x
    ldx vendor_merge_left
    sta f:vendor_preflight_table+2,x
    tyx
    ; The left range can precede or follow the removed record.
    ; Its new end has already been saved, so carry it when shifting.
    jmp remove_vendor_region
@no_left:
    ; A bridge still needs the far retained neighbor even when the
    ; near neighbor is already at the packed end.
    ldx vendor_gap_left
    bmi @check_packed_end
    ldy vendor_gap_right
    bpl @try_right
@check_packed_end:
    ; A retained run at the packed end can grow without moving any of
    ; its installed bytes. Preserve this across contiguous screens.
    lda vendor_unpacked_offset
    beq @try_right
    sec
    sbc #VENDOR_REGION_SIZE
    tax
    lda sound_block_target
    cmp f:vendor_preflight_table+2,x
    bne @try_right
    lda vendor_block_end
    sec
    sbc sound_block_target
    clc
    adc vendor_unpacked_base
    sta vendor_unpacked_base
    ldy vendor_merge_right
    bmi @extend_left
    ; Pull a newly uploaded right neighbor into the end of the run.
    tyx
    lda f:vendor_preflight_table,x
    sta vendor_merge_left
    lda f:vendor_preflight_table+2,x
    pha
    sec
    sbc vendor_merge_left
    clc
    adc vendor_unpacked_base
    sta vendor_unpacked_base
    lda vendor_unpacked_offset
    sec
    sbc #VENDOR_REGION_SIZE
    tax
    pla
    sta f:vendor_preflight_table+2,x
    tyx
    bra remove_vendor_region
@try_right:
    ldx vendor_merge_right
    bpl @extend_right
    ldx vendor_gap_left
    bmi :+
    ldy vendor_gap_right
    bmi @make_gap
    jmp bridge_adjacent_vendor_samples
:
    ldx vendor_gap_right
    bmi append_vendor_region
@make_gap:
    lda #VENDOR_SHIFT_SIZE
    jsr reserve_vendor_sample_moves
    bcc append_vendor_region
    jmp make_vendor_sample_gap
@extend_right:
    lda sound_block_target
    sta f:vendor_preflight_table,x ; Expand the range toward its new start.
    bra finish_vendor_region_change
@extend_left:
    lda vendor_block_end
    sta f:vendor_preflight_table+2,x
    bra finish_vendor_region_change
append_vendor_region:
    lda vendor_new_regions
    cmp #VENDOR_PREFLIGHT_REGIONS
    bcs @reject
    ldx vendor_list_end
    lda sound_block_target
    sta f:vendor_preflight_table,x
    lda vendor_block_end
    sta f:vendor_preflight_table+2,x
    inc vendor_new_regions
    bra finish_vendor_region_change
@reject:
    jmp reject_vendor_region_end
remove_vendor_region:
    jsr erase_vendor_region_record
    bra finish_vendor_region_change
erase_vendor_region_record:
    txa
    clc
    adc #VENDOR_REGION_SIZE
    tax
@shift:
    cpx vendor_list_end
    bcs @removed
    lda f:vendor_preflight_table,x
    sta f:vendor_preflight_table-VENDOR_REGION_SIZE,x
    inx
    inx
    bra @shift
@removed:
    dec vendor_new_regions
    rts
finish_vendor_region_change:
    jmp finish_vendor_insert

merge_mixed_vendor_right:
    ; The detached right fragment belongs to the same transfer. Extend
    ; the gap to its far edge or keep the two ranges separate if full.
    lda #VENDOR_SHIFT_SIZE
    jsr reserve_vendor_sample_moves
    bcc extend_detached_vendor_right
    lda f:vendor_preflight_table+2,x
    sta vendor_block_end
    ldy vendor_gap_left
    bra extend_mixed_vendor_sample
extend_detached_vendor_right:
    lda sound_block_target
    sta f:vendor_preflight_table,x
    jmp finish_vendor_insert
merge_mixed_vendor_left:
    lda #VENDOR_SHIFT_SIZE
    jsr reserve_vendor_sample_moves
    bcc extend_detached_vendor_left
    lda f:vendor_preflight_table,x
    sta sound_block_target
    ldy vendor_gap_right
    bra extend_mixed_vendor_sample
extend_detached_vendor_left:
    lda vendor_block_end
    sta f:vendor_preflight_table+2,x
    jmp finish_vendor_insert
extend_mixed_vendor_sample:
    lda vendor_block_end
    sec
    sbc sound_block_target
    sta vendor_gap_size
    phx
    tyx
    jsr prepare_vendor_sample_gap_with_length
    plx
    jsr erase_vendor_region_record
    jmp finish_vendor_insert

.a8

; Assign only the new suffix. The original SOU_TRN block order stays
; intact, and each block's target is translated by its merged range.
assign_vendor_region_offsets:
    lda vendor_loading
    beq @done
    rep #$20
    .a16
    lda vendor_new_regions
    jsr vendor_region_index
    stx vendor_list_end
    ldx vendor_unpacked_offset
    lda vendor_unpacked_base
    clc
    adc #VENDOR_SAMPLE_STORAGE
    sta vendor_pack_cursor
@next:
    cpx vendor_list_end
    bcs @end
    lda f:vendor_region_table,x
    sta vendor_merge_left
    lda vendor_pack_cursor
    sec
    sbc vendor_merge_left
    sta f:vendor_region_table+4,x
    lda f:vendor_region_table+2,x
    sta vendor_merge_left
    lda f:vendor_region_table+4,x
    clc
    adc vendor_merge_left
    sta vendor_pack_cursor
    txa
    clc
    adc #VENDOR_REGION_SIZE
    tax
    bra @next
@end:
    sep #$20
    .a8
@done:
    rts

.a16
make_vendor_sample_gap:
    jsr prepare_vendor_sample_gap
    jmp finish_vendor_insert
prepare_vendor_sample_gap:
    ; Move the packed suffix upward before sending the new block. Start
    ; at the end so overlapping source and destination ranges are safe.
    lda sound_block_length
    sta vendor_gap_size
prepare_vendor_sample_gap_with_length:
    lda vendor_unpacked_base
    clc
    adc #VENDOR_SAMPLE_STORAGE
    sta vendor_shift_args
    lda vendor_gap_size
    clc
    adc vendor_shift_args
    sta vendor_shift_args+2
    lda vendor_gap_left
    bmi @prepend
    lda f:vendor_preflight_table+2,x
    clc
    adc f:vendor_preflight_table+4,x
    sta vendor_shift_args+4
    lda vendor_block_end
    sta f:vendor_preflight_table+2,x
    txa
    clc
    adc #VENDOR_REGION_SIZE
    tax
    bra @move_suffix
@prepend:
    ; The retained range now starts in the gap. Its old first byte, and
    ; every subsequent retained byte, move by the length of the gap.
    lda f:vendor_preflight_table,x
    clc
    adc f:vendor_preflight_table+4,x
    sta vendor_shift_args+4
    lda sound_block_target
    sta f:vendor_preflight_table,x
@move_suffix:
    cpx vendor_unpacked_offset
    bcs @done
    lda f:vendor_preflight_table+4,x
    clc
    adc vendor_gap_size
    sta f:vendor_preflight_table+4,x
    txa
    clc
    adc #VENDOR_REGION_SIZE
    tax
    bra @move_suffix
@done:
    lda vendor_unpacked_base
    clc
    adc vendor_gap_size
    sta vendor_unpacked_base
    lda #0
    bra queue_vendor_sample_move

; A = required queue bytes (one or two moves). The admitted map and
; the largest queue have disjoint ranges, enforced at assembly time.
reserve_vendor_sample_moves:
    sta vendor_shift_read
    lda vendor_shift_end
    sec
    sbc vendor_shift_read
    cmp #VENDOR_WORK_BYTES - VENDOR_SHIFT_MAX * VENDOR_SHIFT_SIZE
    rts

; A = operation. The three addresses and available space are qualified.
; Keep insertion order by placing earlier records at higher offsets.
queue_vendor_sample_move:
    pha
    lda vendor_shift_end
    sec
    sbc #VENDOR_SHIFT_SIZE
    sta vendor_shift_end
    tax
    lda vendor_shift_args
    sta f:vendor_region_table,x
    lda vendor_shift_args+2
    sta f:vendor_region_table+2,x
    lda vendor_shift_args+4
    sta f:vendor_region_table+4,x
    pla
    sta f:vendor_region_table+6,x
    inc vendor_shift_needed
    rts
.a8

.a16
bridge_adjacent_vendor_samples:
    ; Keep the left run's original-address order. Rotate the packed
    ; intervening bytes out of the way if the right run is displaced.
    stx vendor_bridge_left
    sty vendor_bridge_right
    cpx vendor_bridge_right
    bcc :+
    jmp bridge_vendor_right_first
:
    lda f:vendor_preflight_table+2,x
    clc
    adc f:vendor_preflight_table+4,x
    sta vendor_bridge_end
    tyx
    lda f:vendor_preflight_table,x
    sta vendor_bridge_source
    clc
    adc f:vendor_preflight_table+4,x
    sta vendor_bridge_packed
    cmp vendor_bridge_end
    bne bridge_vendor_with_middle
    lda #VENDOR_SHIFT_SIZE
    jsr reserve_vendor_sample_moves
    bcc append_bridge_fragment
    lda f:vendor_preflight_table+2,x
    pha
    ldx vendor_bridge_left
    jsr prepare_vendor_sample_gap
    jmp bridge_vendor_finish
bridge_vendor_with_middle:
    ; Start with the shared normal gap. A second move rotates the
    ; middle and right runs, using an in-place three-reversal helper.
    lda #2 * VENDOR_SHIFT_SIZE
    jsr reserve_vendor_sample_moves
    bcc append_bridge_fragment
    lda f:vendor_preflight_table+2,x
    pha
    sec
    sbc vendor_bridge_source
    sta vendor_bridge_length
    ldx vendor_bridge_left
    jsr prepare_vendor_sample_gap
    lda vendor_bridge_end
    clc
    adc vendor_gap_size
    sta vendor_shift_args
    lda vendor_bridge_packed
    clc
    adc vendor_gap_size
    sta vendor_shift_args+2
    clc
    adc vendor_bridge_length
    sta vendor_shift_args+4
    lda #1
    jsr queue_vendor_sample_move
    ldx vendor_bridge_left
@middle:
    txa
    clc
    adc #VENDOR_REGION_SIZE
    tax
    cpx vendor_bridge_right
    bcs bridge_vendor_finish
    lda f:vendor_preflight_table+4,x
    clc
    adc vendor_bridge_length
    sta f:vendor_preflight_table+4,x
    bra @middle
bridge_vendor_finish:
    pla
    ldx vendor_bridge_left
    sta f:vendor_preflight_table+2,x
    lda vendor_unpacked_offset
    sec
    sbc #VENDOR_REGION_SIZE
    sta vendor_unpacked_offset
    ldx vendor_bridge_right
    jmp remove_vendor_region
append_bridge_fragment:
    jmp append_vendor_region

bridge_vendor_right_first:
    ; Rotate [right, middle, left] into [middle, left, right], then
    ; make room at the new boundary between left and right.
    lda #2 * VENDOR_SHIFT_SIZE
    jsr reserve_vendor_sample_moves
    bcc append_bridge_fragment
    tyx
    lda f:vendor_preflight_table,x
    sta vendor_bridge_source
    clc
    adc f:vendor_preflight_table+4,x
    sta vendor_shift_args
    lda f:vendor_preflight_table+2,x
    pha
    clc
    adc f:vendor_preflight_table+4,x
    sta vendor_shift_args+2
    ldx vendor_bridge_left
    lda f:vendor_preflight_table+2,x
    clc
    adc f:vendor_preflight_table+4,x
    sta vendor_shift_args+4
    lda vendor_shift_args
    sec
    sbc vendor_shift_args+2
    sta vendor_bridge_length
    lda #1
    jsr queue_vendor_sample_move
    ldx vendor_bridge_right
@shift:
    txa
    clc
    adc #VENDOR_REGION_SIZE
    tax
    lda vendor_bridge_length
    clc
    adc f:vendor_preflight_table+4,x
    sta f:vendor_preflight_table+4,x
    cpx vendor_bridge_left
    bcc @shift
    jsr prepare_vendor_sample_gap
    jmp bridge_vendor_finish
.a8
commit_vendor_region_map:
    ; Keep only the admitted records while the SPC runs the move queue.
    rep #$20
    .a16
    lda vendor_new_regions
    jsr vendor_region_index
    stx vendor_upload_region
    phx
    phy
    ldx #.loword(vendor_preflight_table)
    ldy #.loword(vendor_region_table)
    jsr copy_vendor_region_words
    ply
    plx
    sep #$20
    .a8
    rts

.a16
extend_vendor_overlap_gap:
    jsr extend_vendor_region
    rtl
.a8

.segment "BANKED_AUDIO"
.a16
find_partial_vendor_overlap:
    jsr measure_overlap_map
    ldx #0
find_partial_vendor_region:
    cpx vendor_list_end
    bcs no_partial_vendor_overlap
    lda vendor_overlap_start
    cmp f:vendor_preflight_table+2,x
    bcs next_partial_vendor_region
    lda vendor_overlap_end
    cmp f:vendor_preflight_table,x
    bcc next_partial_vendor_region
    beq next_partial_vendor_region
    sec
    rtl
next_partial_vendor_region:
    txa
    clc
    adc #VENDOR_REGION_SIZE
    tax
    bra find_partial_vendor_region
no_partial_vendor_overlap:
    clc
    rtl

admit_overlapping_vendor_regions:
    lda vendor_overlap_start
    sta sound_block_target
next_vendor_overlap_segment:
    lda vendor_overlap_end
    cmp sound_block_target
    bne :+
    jmp vendor_overlap_complete
:
    sta vendor_overlap_limit
    jsr measure_overlap_map
    ldx #0
find_vendor_overlap:
    cpx vendor_list_end
    bcs admit_vendor_overlap_gap
    lda sound_block_target
    cmp f:vendor_preflight_table+2,x
    bcs next_vendor_overlap_range
    cmp f:vendor_preflight_table,x
    bcc shorten_vendor_overlap_gap
    lda f:vendor_preflight_table+2,x
    cmp vendor_overlap_end
    bcs vendor_overlap_complete
    sta sound_block_target
    bra next_vendor_overlap_segment
shorten_vendor_overlap_gap:
    lda f:vendor_preflight_table,x
    cmp vendor_overlap_limit
    bcs next_vendor_overlap_range
    sta vendor_overlap_limit
next_vendor_overlap_range:
    txa
    clc
    adc #VENDOR_REGION_SIZE
    tax
    bra find_vendor_overlap
admit_vendor_overlap_gap:
    lda vendor_overlap_limit
    sec
    sbc sound_block_target
    sta sound_block_length
    lda vendor_overlap_limit
    jsl $800000 + extend_vendor_overlap_gap
    bcc reject_vendor_overlap_gap
    lda vendor_overlap_limit
    sta sound_block_target
    jmp next_vendor_overlap_segment
reject_vendor_overlap_gap:
    clc
    rtl
vendor_overlap_complete:
    sec
    rtl

measure_overlap_map:
    lda vendor_new_regions
    asl a
    sta vendor_index_temp
    asl a
    clc
    adc vendor_index_temp
    sta vendor_list_end
    rts
.a8
