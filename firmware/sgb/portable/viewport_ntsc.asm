; SPDX-License-Identifier: GPL-3.0-or-later
; Publish the queued NTSC viewport and recover ICD rows near VBlank.
.segment "LATE_CODE"
try_ntsc_viewport:
    lda in_vblank
    bne ntsc_beam_return
    lda viewport_prepared
    beq ntsc_beam_return
    jsr latch_scanline
    bcs ntsc_beam_return
    cmp #220
    bcc ntsc_beam_return
    cmp #225
    bcs ntsc_beam_return
    ; Layer updates, manual input and transfer or driver work use
    ; the ordered VBlank path. During this brief wait a newly arrived
    ; packet returns control to the regular poll loop.
    lda startup_visible
    ora palette_dirty
    ora attributes_dirty
    ora attribute_pending
    ora border_phase
    ora credits_active
    ora menu_open
    ora user_border
    ora user_border_dirty
    ora paint_visible
    ora paint_active
    ora paint_palette_active
    ora mask_mode
    ora editor_still
    ora menu_hide_border
    ora mouse_connected
    ora commander_speed_progress
    ora credits_progress
    ora attract_combo
    ora transfer_dest
    ora transfer_dest+1
    ora sound_capture_budget
    ora sound_transfer_ready
    ora vendor_install_phase
    ora vendor_promoting
    ora vendor_ready_budget
    ora vendor_deferred_install
    ora pending_sound
    ora pending_packets
    ora data_packet_pending
    beq ntsc_beam_prepare
ntsc_beam_return:
    clc
    rts
ntsc_beam_prepare:
    jsr ntsc_arm_oldest_row
    ldx #0
    lda tile_base
    beq ntsc_beam_wait
    ldx #SECOND_TILES
ntsc_beam_wait:
    lda PACKET_READY
    and #1
    beq ntsc_beam_blank
    ; A ready read can latch and dequeue the packet. Consume it before
    ; testing the port again, as the ordinary receiver does.
    jsr begin_packet
    rep #$10
.i16
    bra ntsc_beam_return
ntsc_beam_blank:
    lda HVBJOY
    bpl :+
    jmp ntsc_beam_upload
:
    ; A 320-byte row costs 2,560 master clocks plus setup. Beyond
    ; dot 16 on line 223, leave any outstanding row for recovery.
    ; The upload rechecks the beam after the last row read.
    jsr latch_scanline
    cmp #223
    bcc ntsc_beam_capture
    bne ntsc_beam_wait
    lda OPHCT
    cmp #16
    bcs ntsc_beam_wait
    lda OPHCT
    lsr a
    bcs ntsc_beam_wait
ntsc_beam_capture:
    lda capture_complete
    bne ntsc_beam_wait
    lda next_row
    cmp #ROWS
    bcs ntsc_beam_wait
    lda LCD_ROW
    and #$FB
    sta new_status
    and #$F8
    beq ntsc_beam_regular_row
    cmp #((ROWS - 1) << 3)
    bcs ntsc_beam_regular_row
    lda new_status
    lsr a
    lsr a
    lsr a
    sec
    sbc next_row
    beq ntsc_beam_wait
    cmp #4
    bcc :+
    jmp ntsc_beam_wait
:
    ; The selected row is within the three retained banks. The head
    ; cannot cycle through all four banks in the length of this read.
    sta old_status
    lda new_status
    sec
    sbc old_status
    and #3
    sta old_status
    sta ROW_SELECT
    lda #$20
    sta MDMAEN
    lda LCD_ROW
    eor old_status
    and #3
    bne ntsc_prearm_accepted
    jsr row_advance
    jmp ntsc_beam_prepare
ntsc_prearm_accepted:
    ldy #0
    jsr row_copy_verified
    jmp ntsc_beam_prepare
ntsc_beam_regular_row:
    jsr compare_row_status
    jmp ntsc_beam_prepare
ntsc_beam_upload:
    ; The non-overscan NTSC window has 37 blank lines. Before dot 240
    ; of line 226, at least 46,780 usable clocks remain, including
    ; the short line and the remaining refresh slots. The 46,080-clock
    ; payload leaves room for setup, resumption and the layer writes.
    jsr latch_scanline
    bcs ntsc_upload_missed
    cmp #225
    beq ntsc_upload_plain
    cmp #226
    bne ntsc_upload_missed
    lda OPHCT
    cmp #240
    bcs ntsc_upload_missed
    lda OPHCT
    lsr a
    bcs ntsc_upload_missed
    bra ntsc_upload_plain
ntsc_upload_missed:
    clc
    rts
ntsc_upload_plain:
    stz data_poll_serviced
    inc in_vblank
    stx VMADD
    lda viewport_prepared
    inc viewport_pad_due
    sta MDMAEN
    ; Duplicate the plain prepared path's layer selection. The menu
    ; can close after its last display update, leaving BG2 selected.
    lda #5
    sta TM
    lda #>MAP
    sta BG3SC
    stz viewport_prepared
    lda tile_base
    sta BG34NBA
    eor #SECOND_BASE
    sta tile_base
    jsr ntsc_copy_oldest_row
    .if !SGB2
    jsr service_startup_gain
    .endif
    sec
    rts

ntsc_arm_oldest_row:
    lda next_row
    cmp #ROWS
    bcc :+
    rts
:
    rep #$20
.a16
    and #$00FF
    asl a
    tax
    sep #$20
.a8
    lda capture_stage
    bne ntsc_recover_alternate
    ldy ntsc_row_addresses,x
    bra ntsc_recover_destination
ntsc_recover_alternate:
    ldy alternate_row_offsets,x
ntsc_recover_destination:
    sty WMADD
    stz WMADDH
    ldx #LCD_DATA
    stx A1T + $50
    ldx #ROW_BYTES
    stx DAS + $50
    stz A1B + $50
    ldx #$08 | (<WMDATA << 8)
    stx DMAP + $50
    rts
ntsc_copy_oldest_row:
    lda capture_complete
    bne ntsc_copy_return
    lda next_row
    cmp #ROWS
    bcc :+
ntsc_copy_return:
    rts
:
    lda LCD_ROW
    and #$FB
    sta new_status
    lsr a
    lsr a
    lsr a
    sec
    sbc next_row
    cmp #3
    bne :+
    jmp ntsc_oldest_next_bank
:
    ; The upload can hide the entire guest VBlank alias. Row 17 may
    ; still be in the ring at guest row 0, 1 or 2. Require an earlier
    ; row 17 observation and the expected bank progression.
    lda next_row
    cmp #ROWS - 1
    bne ntsc_oldest_done
    lda old_status
    and #$F8
    cmp #((ROWS - 1) << 3)
    bne ntsc_oldest_done
    lda new_status
    lsr a
    lsr a
    lsr a
    cmp #3
    bcs ntsc_oldest_done
    inc a
    clc
    adc old_status
    eor new_status
    and #3
    bne ntsc_oldest_done
    lda old_status
    and #3
    sta ROW_SELECT
    lda #$20
    sta MDMAEN
    lda LCD_ROW
    eor old_status
    and #3
    beq ntsc_oldest_done
    lda old_status
    inc a
    and #3
    ora #(ROWS << 3)
    sta new_status
    ldy #0
    jmp row_copy_verified
ntsc_oldest_next_bank:
    lda old_status
    pha
    lda new_status
    inc a
    and #3
    sta old_status
    sta ROW_SELECT
    lda #$20
    sta MDMAEN
    lda LCD_ROW
    eor old_status
    and #3
    beq ntsc_oldest_invalid
    ldy #0
    jsr row_copy_verified
    pla
    ; Keep the earlier unsaturated origin for the ordinary recovery
    ; loop. The head's high bits can still be saturated at row 17.
    ldy next_row
    cpy #ROWS
    bcs ntsc_oldest_done
    sta old_status
    rts
ntsc_oldest_invalid:
    pla
    jmp row_advance
ntsc_oldest_done:
    rts
    .segment "CODE"
