; SPDX-License-Identifier: GPL-3.0-or-later
; PAL host service follows the measured startup transition. Read the
; one-packet ICD latch promptly and select the capture at a field slot.

PAL_DATA_INITIAL_SLOT = 253
PAL_DATA_EARLY_SLOT = 256
PAL_DATA_LATE_SLOT = 286
PAL_DATA_TAIL_RECEIVE_END = 270
PAL_DATA_WAIT_GUEST_TAIL = 3
    .if SGB2
PAL_DATA_INTRO_FIRST = 63
PAL_DATA_LATE_ADMISSION = 279
PAL_GUEST_RELEASE_DOT = 235
    .else
PAL_DATA_INTRO_FIRST = 62
PAL_DATA_EARLY_FIELD = 70
PAL_GUEST_RELEASE_DOT = 49
    .endif

.pushseg
.segment "LATE_CODE"

prepare_pal_packet_service:
    lda #$FF                  ; The first VBlank after release is field zero.
    sta pal_release_field
    stz data_poll_serviced
    stz data_packet_pending
    stz legacy_explicit_poll
local_pal_release_wait:
    jsr latch_scanline
    bcs local_pal_release_wait
    cmp #239
    bne local_pal_release_wait
    lda OPHCT
    cmp #PAL_GUEST_RELEASE_DOT
    bcc local_pal_release_wait
    lda OPHCT
    lsr a
    bcs local_pal_release_wait
    rts

    .if SGB2 = 0
; The second viewport DMA can cover the early slot. Drain the latch in
; the gap, remembering which side of line 256 the packet was accepted.
sample_pal_early_slot:
    lda pal_release_field
    cmp #PAL_DATA_EARLY_FIELD
    bne local_early_window_done
local_early_window_wait:
    jsr receive_packet
    rep #$10
.i16
    jsr capture_row
    jsr latch_scanline
    bcc local_early_window_wait
    lda data_packet_pending
    sta pal_early_ready
    ; A late packet is accepted here too. Its capture stays queued.
local_tail_packet_wait:
    jsr receive_packet
    rep #$10
.i16
    jsr capture_row
    lda data_packet_pending
    bne local_early_window_done
    jsr latch_scanline
    bcc local_early_window_done
    cmp #(PAL_DATA_TAIL_RECEIVE_END - 256)
    bcc local_tail_packet_wait
local_early_window_done:
    rts
    .endif

begin_pal_packet_field:
    stz data_poll_serviced
    stz pal_early_ready
    lda pal_release_field
    bmi local_advance_startup_field
    cmp #120
    bcs local_pending_field_done
local_advance_startup_field:
    inc pal_release_field
local_pending_field_done:
    rts

poll_pal_commands:
    lda cartridge_mode
    cmp #2
    bne poll_pal_latch
    lda pal_release_field
    sec
    sbc #PAL_DATA_INTRO_FIRST
    bcc local_ordinary_startup
    cmp #PAL_DATA_INTRO_FIELDS
    bcs local_steady_slot
    rep #$20
.a16
    and #$00FF
    tax
    sep #$20
.a8
    lda pal_intro_slot,x
    beq poll_pal_latch
    bra local_check_slot
local_ordinary_startup:
    lda #(PAL_DATA_INITIAL_SLOT - 128)
    bra local_check_slot
local_steady_slot:
    lda #(PAL_DATA_LATE_SLOT - 128)
local_check_slot:
    sta pal_poll_line
    jsr latch_scanline
    bcc local_low_slot
    ora #$80
    bra local_slot_test
local_low_slot:
    cmp #224
    bcc poll_pal_latch
    and #$7F
local_slot_test:
    cmp pal_poll_line
    bcc poll_pal_latch
    lda data_poll_serviced
    bmi poll_pal_latch
    ora #$80
    sta data_poll_serviced
    lda data_packet_pending
    beq local_read_slot
    .if SGB2 = 0
    lda pal_poll_line
    cmp #(PAL_DATA_EARLY_SLOT - 128)
    bne local_permit_staged
    lda pal_early_ready
    beq pal_poll_done
local_permit_staged:
    .endif
    lda data_packet_pending
    bra local_dispatch_ready
local_read_slot:
    .if SGB2
    ; The early windows close before admitting arrivals behind viewport DMA.
    lda pal_poll_line
    cmp #(PAL_DATA_LATE_ADMISSION - 128)
    bcc poll_pal_latch
    .else
    lda pal_poll_line
    cmp #(PAL_DATA_EARLY_SLOT - 128)
    bne poll_pal_latch
    lda pal_early_ready
    beq poll_pal_latch
    .endif
    jsr receive_packet
    rep #$10
.i16
    lda data_packet_pending
    beq pal_poll_done
local_dispatch_ready:
    .if SGB2
    cmp #PAL_DATA_WAIT_GUEST_TAIL
    beq local_wait_guest_tail
    lda LCD_ROW
    and #$F8
    bne dispatch_pal_data_packet
    ; During the wrap an earlier viewport is still becoming readable.
    ; Wait for its tail before arming acquisition of the following frame.
    lda #PAL_DATA_WAIT_GUEST_TAIL
    sta data_packet_pending
    rts
local_wait_guest_tail:
    lda LCD_ROW
    and #$F8
    cmp #(17 << 3)
    bcc pal_poll_done
    .endif
dispatch_pal_data_packet:
    stz data_packet_pending
    stz viewport_prepared
    jsr dispatch_received_packet
    rep #$10
.i16
    rts
poll_pal_latch:
    lda data_packet_pending
    beq local_read_pal_packet
    .if SGB2
    cmp #PAL_DATA_WAIT_GUEST_TAIL
    beq local_wait_guest_tail
    .endif
    bra pal_poll_done
local_read_pal_packet:
    jmp receive_packet
pal_poll_done:
    rts

; Zero holds dispatch for this field while the latch remains readable.
; Values record the observed startup windows from final guest release.
pal_intro_slot:
    .if SGB2
    .byte 0,254-128,262-128,0,269-128,0,247-128,0,256-128
    .byte 0,282-128,0,279-128,0,262-128,0,244-128,286-128
    .else
    .byte 0,253-128,262-128,0,266-128,0,247-128,0,256-128
    .byte 0,277-128,0,279-128,0,262-128,0,247-128,286-128
    .endif
pal_intro_slot_end:
; The final entry is the ordinary slot, shared with later fields.
PAL_DATA_INTRO_FIELDS = pal_intro_slot_end - pal_intro_slot - 1
.popseg
