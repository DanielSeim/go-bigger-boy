; SPDX-License-Identifier: GPL-3.0-or-later
; SOU_TRN block lists are validated before the SPC is asked to leave its
; current driver. The IPL consumes data blocks and then a zero-length jump.
receive_sound_transfer:
    lda #CAPTURE_BUDGET        ; Bound packet backpressure if the GB stops scanout.
    sta sound_capture_budget
    ldx #SOUND_DATA
    lda vendor_shift_needed
    beq :+
    ; This capture invalidates both viewport stages. Discard a pending
    ; recovery from the earlier frame before either stage is reserved.
    stz viewport_recover
    ldx #QUEUED_SOUND_CAPTURE
:
    jmp start_screen_transfer

upload_sound_transfer:
    stz sound_transfer_ready
    jsr validate_sound_list
    bcc reject_sound_upload
    jsr prepare_vendor_transfer
    bcs sound_list_valid
    jmp restore_deferred_score
reject_sound_upload:
    rts
sound_list_valid:
    lda vendor_prefetch
    cmp #1
    bne start_sound_list
    jsr interrupt_vendor_prefetch
start_sound_list:
    jsr assign_vendor_region_offsets
    rep #$20
    .a16
    lda vendor_new_regions
    jsr vendor_region_index
    stx vendor_upload_region
    sep #$20
    .a8
    lda vendor_deferred_install
    beq request_sound_ipl
    ; A preloaded catalog can coexist with the resident driver.
    lda audio_state
    bne request_sound_ipl
    ; The IPL is still waiting for a block header. The previous list's
    ; next token is valid for another data list or an external executable.
    bra sound_shift_check
request_sound_ipl:
    lda audio_state
    cmp #1
    bne verify_external_ipl
    lda resident_image_valid
    sta resident_gain_saved
    jsr sound_ipl_request_mode
    sta APU3
    lda #$FE
    sta APU0                  ; The command exits to IPL without echoing.
    jsr wait_audio_ipl
    bcs sound_ipl_ready
    jmp lose_sound_driver
verify_external_ipl:
    lda APU0
    cmp #$AA
    bne reject_sound_upload
    lda APU1
    cmp #$BB
    bne reject_sound_upload
sound_ipl_ready:
    stz audio_state
    lda #$CC
    sta sound_upload_token
sound_shift_check:
    lda vendor_loading
    beq sound_shift_done
    lda vendor_shift_needed
    beq sound_shift_done
    jsr shift_vendor_samples
    bcc sound_shift_error
    ; Keep the captured block reserved until the SPC returns to IPL.
    lda #1
    sta sound_transfer_ready
    lda APU2
    sta vendor_shift_progress
    lda #MOVE_STALL_BUDGET
    sta vendor_promoting
    rts
sound_shift_error:
    jmp lose_sound_driver
sound_shift_done:
    stz vendor_overlap_pending
    ldx #0
sound_ipl_block:
    jsr read_sound_header
    lda vendor_loading
    bne sound_ipl_vendor_block
    jsr check_resident_image
    bra sound_ipl_target
sound_ipl_vendor_block:
    ldy sound_block_length
    beq sound_ipl_target
    rep #$20
    .a16
    lda sound_block_target
    cmp #VENDOR_SAMPLE_DOCUMENTED
    bcc sound_ipl_keep_target
    jmp prepare_packed_sound_block
sound_ipl_keep_target:
    sep #$20
    .a8
sound_ipl_target:
    lda sound_block_target
    sta APU2
    lda sound_block_target+1
    sta APU3
    ldy sound_block_length
    bne :+
    jmp finish_sound_upload
:
    lda #1
    sta APU1
    lda sound_upload_token
    sta APU0
    jsr wait_audio_echo
    bcs sound_block_started
sound_upload_error:
    jmp lose_sound_driver
sound_block_started:
    ; X runs from the first source byte to the exclusive end. The
    ; independent IPL token wraps at 256 in the hidden accumulator byte.
    rep #$20
    .a16
    txa
    clc
    adc sound_block_length
    sta sound_block_end
    sep #$20
    .a8
    lda #0
    xba
sound_ipl_byte:
    lda f:$7E0000+SOUND_DATA,x
    sta APU1
    xba
    sta APU0
    ldy #$FFFF
sound_ipl_echo:
    cmp APU0
    beq sound_ipl_advance
    dey
    bne sound_ipl_echo
    jmp lose_sound_driver
sound_ipl_advance:
    inc a
    xba
    inx
    cpx sound_block_end
    bne sound_ipl_byte
    xba
    clc
    adc #2
    ora #1
    sta sound_upload_token
    lda vendor_overlap_pending
    bne :+
    jmp sound_ipl_block
:
    jmp next_fragmented_vendor_block
sound_region_missing:
    sep #$20
    .a8
    jmp lose_sound_driver

; Targets were preflighted. Packed runs follow arrival order, so look
; up each block by its original range independently.
.a16
locate_vendor_upload_region:
    phx
    ldx #0
    cpx vendor_upload_region
    beq vendor_upload_region_missing
next_vendor_upload_region:
    cmp f:vendor_region_table,x
    bcc skip_vendor_upload_region
    cmp f:vendor_region_table+2,x
    bcc vendor_upload_region_found
skip_vendor_upload_region:
    txa
    clc
    adc #VENDOR_REGION_SIZE
    tax
    lda sound_block_target
    cpx vendor_upload_region
    bcc next_vendor_upload_region
vendor_upload_region_missing:
    plx
    clc
    rts
vendor_upload_region_found:
    pha
    lda f:vendor_region_table+2,x
    sta vendor_overlap_limit
    pla
    clc
    adc f:vendor_region_table+4,x
    plx
    sec
    rts
.a8
finish_sound_upload:
    lda vendor_loading
    beq finish_ordinary_upload
    lda audio_version
    cmp #$DB
    beq finish_installed_vendor_list
    lda #1
    sta vendor_deferred_install
    jsr remember_vendor_extents
    jsr check_vendor_cache_overlap
    lda vendor_bank_end
    ora vendor_bank_end+1
    beq restart_resident_after_preload
    ; Start early. The copier yields to IPL at a page boundary if
    ; the host captures another screen before playback.
    lda vendor_cache_valid
    beq :+
    jmp promote_vendor_cache
:
    jmp prefetch_vendor_program
restart_resident_after_preload:
    jmp restart_resident_sound
.segment "LATE_CODE"
promote_vendor_cache:
    jsr upload_promotion_clock
    bcc promotion_failed
    stz vendor_cache_valid
    stz vendor_cache_pristine
    stz resident_image_valid
    stz vendor_yield_requested
    stz APU1
    stz APU2
    lda #$4F
    sta APU3
    lda sound_upload_token
    sta APU0
    jsr wait_audio_echo
    bcc promotion_failed
    lda #24                    ; Bound the SPC page copy, source clear and IPL return.
    sta vendor_promoting
    rts
promotion_failed:
    jmp lose_sound_driver
.segment "CODE"
finish_installed_vendor_list:
    jsr finish_vendor_transfer
    bcc lose_sound_driver
    lda vendor_install_phase
    bne sound_transfer_done
vendor_driver_starting:
    ; A split directory can walk two disjoint ranges per sample. Keep
    ; the short budget for ordinary uploads and allow the wider walk.
    lda vendor_new_regions
    cmp #33
    lda #8
    bcc :+
    lda #16
:
    sta vendor_ready_budget
    bra complete_sound_upload
finish_ordinary_upload:
    jsr audio_offline         ; This list may replace both driver code and cached data.
    stz audio_version
    jsr execute_sound_entry
    bcc lose_sound_driver
    ; Only start our mailbox when the transfer returns to an intact
    ; resident entry. Port output alone cannot establish ownership.
    lda resident_image_valid
    beq external_sound_started
    ldy sound_block_target
    cpy #$0200
    beq complete_sound_upload
    cpy #$0400
    beq complete_sound_upload
external_sound_started:
    rts
.segment "LATE_CODE"
allow_screen_during_move:
    ; A move owns the upload buffer. The queue accepts further screens
    ; until one must keep the entire alternate capture stage.
    lda vendor_shift_needed
    beq sound_prefetch_not_ready
    lda sound_deferred_packet
    ora pending_packets
    ora legacy_explicit_poll
    bne sound_prefetch_not_ready
    ldx transfer_dest
    bne sound_prefetch_not_ready
    lda sound_queued_screen
    beq queued_sound_space
    cmp #$FF
    beq :+
    lda sound_queue_full_screens
    lsr a
    bcc queued_sound_space
:
    ; Hold one packet alongside the full screens. Delay dispatch
    ; until an earlier upload releases the capture buffer.
    lda PACKET_READY
    and #1
    beq sound_prefetch_not_ready
    jmp read_deferred_sound_packet
queued_sound_space:
    jmp check_packet_ready

service_sound_transfer:
    lda vendor_ready_budget
    ora vendor_promoting
    ora vendor_shift_needed
    bne sound_prefetch_not_ready
    lda vendor_install_phase
    beq submit_sound_transfer
    lda vendor_prefetch
    beq sound_prefetch_not_ready
submit_sound_transfer:
    lda sound_capture_budget
    bne sound_prefetch_not_ready
    lda sound_queued_screen
    beq submit_queued_sound
    jsr dequeue_sound_screen
submit_queued_sound:
    jsr upload_sound_transfer
    lda sound_queued_screen
    beq sound_prefetch_not_ready
    lda #1
    sta sound_transfer_ready
    rts
sound_prefetch_not_ready:
    rts

; Scan only block lengths through the terminating address. The original
; validator still checks destination spans and entry points when dequeued.
; A full or malformed first list can occupy the whole first stage. A
; later list that cannot fit behind it keeps the alternate stage.
append_queued_sound_screen:
    phx
    phy
    lda sound_queued_screen
    bne existing_sound_queue
    ldx #0
    stx sound_queue_head
    stx sound_queue_end
    stz sound_queue_full_screens
existing_sound_queue:
    inc sound_queued_screen
    rep #$20
    .a16
    ldx #0
queued_sound_header:
    cpx #TRANSFER_SIZE - 3
    bcs retain_full_sound_screen
    jsr queued_sound_byte
    sta sound_queue_length
    inx
    jsr queued_sound_byte
    xba
    ora sound_queue_length
    inx
    inx
    inx
    cmp #0
    beq pack_sound_screen
    sta sound_queue_length
    txa
    clc
    adc sound_queue_length
    bcs retain_full_sound_screen
    tax
    bra queued_sound_header
pack_sound_screen:
    stx sound_queue_length
    txa
    clc
    adc sound_queue_end
    cmp #TRANSFER_SIZE - 1
    bcs retain_full_sound_screen
    ldx sound_queue_end
    adc #2                    ; Carry is clear from the capacity check.
    sta sound_queue_end
    lda sound_queue_length
    sta f:$7E0000+QUEUED_SOUND_DATA,x
    txa
    clc
    adc #QUEUED_SOUND_DATA + 2
    tay
    jsr copy_queued_sound_bytes
    bra queued_sound_packed
retain_full_sound_screen:
    ldx sound_queue_end
    bne retain_alternate_sound_screen
    ldy #QUEUED_SOUND_DATA
    jsr copy_full_sound_screen
    ldx #TRANSFER_SIZE
    stx sound_queue_end
    sep #$20
    .a8
    lda #$80
    sta sound_queue_full_screens
    bra restore_sound_capture_indices
.a16
retain_alternate_sound_screen:
    ; Border commands wait behind the sound queue. Its inactive tile
    ; capture bank is available until the queue drains.
    lda sound_queue_full_screens
    bit #$0002
    beq retain_low_border_buffer
    bit #$0004
    bne pin_waiting_sound_capture
    jsr inactive_high_border_sound_screen
    lda #$0004
    bra retain_border_buffer
retain_low_border_buffer:
    jsr inactive_border_sound_screen
    lda #$0002
retain_border_buffer:
    pha
    jsr copy_full_sound_screen
    pla
    sep #$20
    .a8
    ora sound_queue_full_screens
    sta sound_queue_full_screens
    bra restore_sound_capture_indices
.a16
pin_waiting_sound_capture:
    sep #$20
    .a8
    inc sound_queue_full_screens
    bra restore_sound_capture_indices
.a16
queued_sound_packed:
    sep #$20
    .a8
restore_sound_capture_indices:
    ply
    plx
    rts

.a16
queued_sound_byte:
    cpx #HALF_FRAME
    bcs queued_sound_tail_byte
    lda f:$7E0000+QUEUED_SOUND_CAPTURE,x
    bra mask_queued_sound_byte
queued_sound_tail_byte:
    lda f:$7E0000+ALTERNATE_TAIL-HALF_FRAME,x
mask_queued_sound_byte:
    and #$00FF
    rts

.a8
dequeue_sound_screen:
    dec sound_queued_screen
    lda sound_queue_full_screens
    bmi dequeue_first_full_screen
    rep #$20
    .a16
    ldx sound_queue_head
    cpx sound_queue_end
    beq dequeue_full_sound_screen
    lda f:$7E0000+QUEUED_SOUND_DATA,x
    inx
    inx
    sta sound_queue_length
    txa
    clc
    adc sound_queue_length
    sta sound_queue_head
    txa
    clc
    adc #QUEUED_SOUND_DATA
    tax
    ldy #SOUND_DATA
    lda sound_queue_length
    dec a
    phb
    mvn #$7E, #$7E
    plb
    lda sound_queue_head
    cmp sound_queue_end
    bne end_sound_dequeue
    bra clear_sound_queue_offsets
.a8
dequeue_first_full_screen:
    and #$7F
    sta sound_queue_full_screens
    rep #$20
    .a16
    phb
    lda #TRANSFER_SIZE - 1
    ldx #QUEUED_SOUND_DATA
    ldy #SOUND_DATA
    mvn #$7E, #$7E
    plb
    bra clear_sound_queue_offsets
dequeue_full_sound_screen:
    lda sound_queue_full_screens
    bit #$0002
    bne dequeue_low_border_screen
    bit #$0004
    beq dequeue_alternate_sound_screen
    and #$FFFB
    jsr inactive_high_border_sound_screen
    bra resume_border_screen
dequeue_low_border_screen:
    and #$FFFD
    jsr inactive_border_sound_screen
resume_border_screen:
    sep #$20
    .a8
    sta sound_queue_full_screens
    rep #$20
    .a16
    tyx
    ldy #SOUND_DATA
    phb
    lda #TRANSFER_SIZE - 1
    mvn #$7E, #$7E
    plb
    bra clear_sound_queue_offsets
dequeue_alternate_sound_screen:
    ldy #SOUND_DATA
    jsr copy_full_sound_screen
    sep #$20
    .a8
    stz sound_queue_full_screens
    rep #$20
    .a16
clear_sound_queue_offsets:
    stz sound_queue_head
    stz sound_queue_end
end_sound_dequeue:
    sep #$20
    .a8
    rts

.a16
inactive_border_sound_screen:
    ldy #BORDER_LOW_DATA
    cpy border_low_data
    bne :+
    ldy #BORDER_LOW_DATA + TRANSFER_SIZE
:
    rts

inactive_high_border_sound_screen:
    ldy #BORDER_HIGH_DATA
    cpy border_high_data
    bne :+
    ldy #BORDER_HIGH_DATA + TRANSFER_SIZE
:
    rts

copy_full_sound_screen:
    lda #TRANSFER_SIZE
    sta sound_queue_length
copy_queued_sound_bytes:
    phb
    lda sound_queue_length
    ldx #QUEUED_SOUND_CAPTURE
    cmp #HALF_FRAME + 1
    bcc queued_sound_copy_last
    lda #HALF_FRAME - 1
    mvn #$7E, #$7E
    lda sound_queue_length
    sec
    sbc #HALF_FRAME
    ldx #ALTERNATE_TAIL
queued_sound_copy_last:
    dec a
    mvn #$7E, #$7E
    plb
    rts
.a8

restart_resident_sound:
    ; The packed samples and admitted catalog are outside the
    ; resident image. Keep the resident SOUND interface available
    ; until this cartridge supplies its first score.
    lda resident_image_valid
    bne resident_preload_entry
    rts
resident_preload_entry:
    lda resident_gain_saved
    beq resident_preload_cold
    stz resident_gain_saved
    lda #$40                    ; Owned warm SPC entry at $0440.
    sta APU2
    lda #$04
    bra restart_resident_entry
resident_preload_cold:
    stz APU2
    lda #$02
restart_resident_entry:
    sta APU3
    jsr execute_sound_entry
    bcs resident_sound_restarting
    jmp lose_sound_driver
resident_sound_restarting:
    lda #8
    sta vendor_ready_budget
    jmp complete_sound_upload

upload_promotion_clock:
    ; Only the helper follows the cursor in this block. A resumed copy
    ; must keep the cursor and the three fade bytes above the helper.
    ldx #VENDOR_CACHE_CLEANUP + VENDOR_CACHE_COPIER_BOOT_BYTES
    stx APU2
    jsr start_vendor_block
    bcc promotion_clock_done
    ldx #VENDOR_CACHE_COPIER_BOOT_BYTES
promotion_clock_byte:
    lda f:$018000+(vendor_promote-resident_spc),x
    sta APU1
    txa
    sec
    sbc #VENDOR_CACHE_COPIER_BOOT_BYTES
    sta APU0
    jsr wait_audio_echo
    bcc promotion_clock_done
    inx
    cpx #vendor_promote_end - vendor_promote
    bne promotion_clock_byte
    lda #(((vendor_promote_end - vendor_promote - VENDOR_CACHE_COPIER_BOOT_BYTES + 2) | 1) & $FF)
    sta sound_upload_token
    sec
promotion_clock_done:
    rts

sound_ipl_request_mode:
    ; Only an owned, admitted score with its complete cache intact
    ; can service Timer 2 while the player image is moved.
    lda resident_gain_saved
    beq sound_ipl_stop_timers
    lda vendor_loading
    beq sound_ipl_stop_timers
    lda vendor_cache_valid
    beq sound_ipl_stop_timers
    ldy vendor_new_end
    beq sound_ipl_stop_timers
    ldy vendor_region_bytes
    cpy #VENDOR_CACHE_START - VENDOR_SAMPLE_STORAGE + 1
    bcs sound_ipl_stop_timers
    lda #7
    rts
sound_ipl_stop_timers:
    lda #1
    rts

check_vendor_cache_overlap:
    ; Packed samples can overwrite the beginning of the cache. Record
    ; every affected page. A later shorter sample list cannot restore it.
    rep #$20
    .a16
    lda vendor_saved_bytes
    cmp #(VENDOR_CACHE_START - VENDOR_SAMPLE_STORAGE) + 1
    bcc preload_cache_ready
    stz vendor_cache_valid
    clc
    adc #.loword(VENDOR_SAMPLE_STORAGE - VENDOR_CACHE_START + $FF)
    and #$FF00
    cmp vendor_cache_cutoff
    bcc preload_cache_ready
    sta vendor_cache_cutoff
preload_cache_ready:
    sep #$20
    .a8
    rts

execute_sound_entry:
    stz APU1
    lda sound_upload_token
    sta APU0
    jmp wait_audio_echo
.segment "CODE"
complete_sound_upload:
    lda #2
    sta audio_state
sound_transfer_done:
    rts
lose_sound_driver:
    jmp audio_offline

; A validated block can cross the start of the resident image. The
; 16-byte legacy motif table is writable and does not contain code.
.segment "LATE_CODE"
check_resident_image:
    ldy sound_block_length
    beq resident_image_unchanged
    rep #$20
    .a16
    lda sound_block_target
    cmp #$0200 + (resident_spc_end - resident_spc)
    bcs resident_image_checked
    clc
    adc sound_block_length
    bcs resident_image_replaced
    cmp #$0201
    bcc resident_image_checked
    cmp #$07E1
    bcs resident_image_replaced
    lda sound_block_target
    cmp #$07D0
    bcs resident_image_checked
resident_image_replaced:
    stz resident_image_valid
resident_image_checked:
    sep #$20
    .a8
resident_image_unchanged:
    rts

.segment "CODE"
begin_deferred_vendor_install:
    lda vendor_cache_valid
    bne deferred_cache_promote
    stz vendor_deferred_install
    lda vendor_cache_active
    bne start_promoted_vendor
    lda vendor_prefetch
    beq deferred_full_install
    jmp launch_prefetched_vendor
deferred_full_install:
    jsr finish_vendor_transfer
    bcc lose_sound_driver
    rts
deferred_cache_promote:
    ; Keep the queued SOUND and the descriptor until IPL returns.
    jmp promote_vendor_cache
start_promoted_vendor:
    stz vendor_cache_active
    lda #4
    jsr vendor_reload_launch_map
    bcc lose_sound_driver
    jmp vendor_driver_starting

service_vendor_promotion:
    ; The copier publishes its status before the IPL announces AA/BB.
    lda APU0
    cmp #$AA
    bne vendor_promotion_pending
    lda APU1
    cmp #$BB
    bne vendor_promotion_pending
    lda #$CC
    sta sound_upload_token
    stz vendor_promoting
    lda vendor_shift_needed
    bne resume_shifted_samples
    lda APU2
    bne vendor_promotion_paused
    inc vendor_cache_active
    rts
vendor_promotion_paused:
    inc vendor_cache_valid
    rts
vendor_promotion_pending:
    lda vendor_shift_needed
    bne vendor_promotion_still_busy
    lda sound_transfer_ready
    beq vendor_promotion_still_busy
    lda vendor_yield_requested
    bne vendor_promotion_still_busy
    inc vendor_yield_requested
    lda #$FE
    sta APU0
vendor_promotion_still_busy:
    rts
resume_shifted_samples:
    stz vendor_shift_needed
    stz sound_transfer_ready
    jsr sound_shift_done
    lda sound_queued_screen
    beq :+
    lda #1
    sta sound_transfer_ready
:
    rts

validate_sound_list:
    ldx #0
next_sound_header:
    cpx #TRANSFER_SIZE - 3
    bcs invalid_sound_list
    jsr read_sound_header
    rep #$20
.a16
    lda sound_block_target
    cmp #$0100
    bcc invalid_sound_word
    ldy sound_block_length
    beq validate_sound_entry
    clc
    adc sound_block_length
    bcc validate_sound_span
    bne invalid_sound_word     ; A sum of $10000 is a legal exclusive end.
validate_sound_span:
    txa
    clc
    adc sound_block_length
    bcs invalid_sound_word
    tax
    sep #$20
.a8
    bra next_sound_header
.a16
validate_sound_entry:
    cmp #$FFC0
    bcs invalid_sound_word
    sep #$20
.a8
    sec
    rts
.a16
invalid_sound_word:
    sep #$20
.a8
invalid_sound_list:
    clc
    rts

read_sound_header:
    rep #$20
.a16
    lda f:$7E0000+SOUND_DATA,x
    sta sound_block_length
    lda f:$7E0002+SOUND_DATA,x
    sta sound_block_target
    inx
    inx
    inx
    inx
    sep #$20
.a8
    rts

.segment "CODE"
MOVE_STALL_BUDGET = 180        ; A single rotation can take up to about 136 fields.
watch_vendor_move:
    lda vendor_shift_needed
    beq move_progress_unchanged
    lda APU2
    cmp vendor_shift_progress
    beq move_progress_unchanged
    sta vendor_shift_progress
    lda #MOVE_STALL_BUDGET
    sta vendor_promoting
move_progress_unchanged:
    rts

.segment "LATE_CODE"
shift_vendor_samples:
    ; Both movers use the retired map and repeat-history area. Try the
    ; direct plan only after the driver has returned to IPL.
    jsr plan_vendor_scatter
    rep #$20
    .a16
    lda vendor_scatter_active
    and #$00FF
    beq :+
    lda #vendor_sample_scatter - resident_spc
    ldy #vendor_sample_scatter_end - vendor_sample_scatter
    bra select_vendor_mover
:
    lda #vendor_sample_shift - resident_spc
    ldy #vendor_sample_shift_end - vendor_sample_shift
select_vendor_mover:
    sta vendor_list_end
    sty sound_block_end
    sep #$20
    .a8
    ldx #VENDOR_MOVER_RAM
    stx APU2
    jsr start_vendor_block
    bcs :+
shift_vendor_return_early:
    rts
:
    ldx #0
shift_vendor_program:
    phx
    ldx vendor_list_end
    lda f:$018000,x
    plx
    jsr send_vendor_program_byte
    bcc shift_vendor_return_early
    inc vendor_list_end
    bne :+
    inc vendor_list_end+1
:
    cpx sound_block_end
    bne shift_vendor_program
    txa
    clc
    adc #2
    ora #1
    sta sound_upload_token
    ldx #VENDOR_MOVE_HEADER
    stx APU2
    jsr start_vendor_block
    bcs :+
    rts
:
    ldx #0
    lda vendor_shift_needed
    stz vendor_shift_read+1
    sta vendor_shift_read
    jsr send_vendor_program_byte
    bcc shift_vendor_return_early
    lda #0
    jsr send_vendor_program_byte
    bcc shift_vendor_return_early
    rep #$20
    .a16
    lda vendor_shift_read
    asl a
    sta vendor_shift_read
    asl a
    clc
    adc vendor_shift_read
    adc #VENDOR_MOVE_ARGUMENTS
    pha
    lda vendor_scatter_active
    and #$00FF
    beq :+
    pla
    clc
    adc #VENDOR_SCATTER_HEADER_BYTES
    bra store_vendor_move_end
:
    pla
store_vendor_move_end:
    sta vendor_shift_read
    sep #$20
    .a8
    lda vendor_shift_read
    jsr send_vendor_program_byte
    bcc shift_vendor_return
    lda vendor_shift_read+1
    jsr send_vendor_program_byte
    bcc shift_vendor_return
    lda vendor_scatter_active
    beq shift_vendor_record_table
    rep #$20
    .a16
    lda #VENDOR_SAMPLE_STORAGE
    clc
    adc vendor_saved_bytes
    sta vendor_shift_read
    sep #$20
    .a8
    lda vendor_shift_read
    jsr send_vendor_program_byte
    bcc shift_vendor_return
    lda vendor_shift_read+1
    jsr send_vendor_program_byte
    bcc shift_vendor_return
    lda vendor_scatter_end
    jsr send_vendor_program_byte
    bcc shift_vendor_return
    lda vendor_scatter_end+1
    jsr send_vendor_program_byte
    bcc shift_vendor_return
shift_vendor_record_table:
    ldy vendor_shift_end
shift_vendor_arguments:
    phx
    tyx
    lda f:vendor_region_table,x
    plx
    sta APU1
    txa
    sta APU0
    ; The normal byte helper uses Y for its timeout. Keep the
    ; current queue cursor while the IPL acknowledges this index.
    phx
    ldx #$FFFF
wait_shift_argument:
    cmp APU0
    beq shift_argument_sent
    dex
    bne wait_shift_argument
    plx
    clc
    rts
shift_argument_sent:
    plx
    inx
    iny
    tya
    and #VENDOR_SHIFT_SIZE - 1
    cmp #VENDOR_MOVE_RECORD
    bne shift_vendor_arguments
    iny                      ; Skip the host's operation word.
    iny
    cpy #VENDOR_WORK_BYTES
    bne shift_vendor_arguments
    txa
    clc
    adc #2
    ora #1
    sta sound_upload_token
    ldx #VENDOR_MOVER_RAM
    stx APU2
    jmp execute_sound_entry
shift_vendor_return:
    rts

.segment "LATE_CODE"
.a16
prepare_packed_sound_block:
    jsr locate_vendor_upload_region
    bcs :+
    jmp sound_region_missing
:
    pha
    lda sound_block_target
    clc
    adc sound_block_length
    cmp vendor_overlap_limit
    bcc :+
    beq :+
    pla
    lda sound_block_target
    bra upload_fragmented_vendor_block
:
    pla
    sta sound_block_target
    sep #$20
    .a8
    jmp sound_ipl_target

; Source bytes are contiguous in the captured screen. Split an IPL
; write only when the translated addresses cross a region boundary.
.a16
upload_fragmented_vendor_block:
    sta vendor_overlap_start
    clc
    adc sound_block_length
    sta vendor_overlap_end
    sep #$20
    .a8
    inc vendor_overlap_pending
next_fragmented_vendor_block:
    rep #$20
    .a16
    lda vendor_overlap_start
    cmp vendor_overlap_end
    bne :+
    sep #$20
    .a8
    stz vendor_overlap_pending
    jmp sound_ipl_block
:
    .a16
    sta sound_block_target
    jsr locate_vendor_upload_region
    bcs :+
    jmp sound_region_missing
:
    sta sound_block_target
    lda vendor_overlap_limit
    cmp vendor_overlap_end
    bcc :+
    lda vendor_overlap_end
:
    tay
    sec
    sbc vendor_overlap_start
    sta sound_block_length
    sty vendor_overlap_start
    sep #$20
    .a8
    jmp sound_ipl_target
