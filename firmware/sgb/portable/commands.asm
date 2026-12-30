; SPDX-License-Identifier: GPL-3.0-or-later
; Original SGB command reception and first single-packet display commands.

receive_packet:
    lda data_packet_pending
    bne packet_receiver_busy
    lda pending_sound
    ora sound_capture_budget  ; Keep SOUND behind its earlier screen upload.
    ora data_capture_budget   ; Keep later commands behind an accepted DATA_TRN.
    ora attribute_pending
    bne packet_receiver_busy
    lda sound_transfer_ready
    beq check_deferred_packet
    jmp allow_screen_during_move
check_deferred_packet:
    lda sound_deferred_packet
    beq check_packet_ready
    stz sound_deferred_packet
    bra qualify_received_packet
packet_receiver_busy:
    rts
check_packet_ready:
    lda PACKET_READY
    and #1
    bne begin_packet
    rts
read_deferred_sound_packet:
    inc sound_deferred_packet
begin_packet:
    ldx #0
    lda pending_packets
    beq packet_offset_ready
    ldx command_bytes
packet_offset_ready:
    ldy #0
read_packet_byte:
    lda PACKET_DATA,y          ; Reading $7000 clears the ready flag.
    sta packet,x
    inx
    iny
    cpy #16
    bne read_packet_byte
    stx command_bytes
    lda sound_transfer_ready
    beq qualify_received_packet
    lda sound_deferred_packet
    bne packet_receiver_busy
    lda packet
    cmp #$49
    beq qualify_received_packet
    inc sound_deferred_packet
    rts
qualify_received_packet:
    jsr stage_data_packet
    bcs packet_receiver_busy
dispatch_received_packet:
    lda pending_packets
    beq packet_start
    dec pending_packets
    beq dispatch_command
    rts
packet_start:
    lda packet
    cmp #$F0
    bcc normal_packet
    jmp receive_cartridge_header
normal_packet:
    lda cartridge_mode
    cmp #2
    bne packet_ignored
    lda packet
    and #7
    beq packet_ignored
    dec a
    sta pending_packets
    beq dispatch_command
packet_ignored:
    rts
dispatch_command:
    lda icon_disable
    and #4
    beq dispatch_enabled
    rts
dispatch_enabled:
    lda packet
    and #$F8
    lsr a
    lsr a
    lsr a
    sta LEGACY_COMMAND
    ldx #15
mirror_legacy_packet:
    lda packet,x
    sta LEGACY_PACKET,x
    dex
    bpl mirror_legacy_packet
    ; The writable hook can discard its own return address to suppress the
    ; regular command handler. The receiver's callers restore I16.
    sep #$10
.i8
    jsr CARTRIDGE_HOOK
    rep #$10
.i16
    lda packet
    cmp #$20
    bcc single_packet
    cmp #$40
    bcs single_packet
queue_attribute_command:
    lda #1
    sta attribute_pending
    rts
single_packet:
    ldx command_bytes
    cpx #16
    beq dispatch_single_packet
    rts
dispatch_single_packet:
    cmp #$61                  ; ATRC_EN
    bne check_icon_command
    jmp receive_attraction
check_icon_command:
    cmp #$71                  ; ICON_EN
    bne check_priority_command
    lda packet+1
    jmp disable_menu_icons
check_priority_command:
    cmp #$C9                  ; PAL_PRI
    bne check_sound_command
    lda packet+1
    and #1
    sta palette_priority
    rts
check_sound_command:
    cmp #$79                  ; DATA_SND
    bne check_data_transfer
    jmp receive_data_send
check_data_transfer:
    cmp #$81                  ; DATA_TRN
    bne check_jump_command
    jmp receive_data_transfer
check_jump_command:
    cmp #$91                  ; JUMP
    bne check_audio_command
    jmp receive_jump
check_audio_command:
    cmp #$41                  ; SOUND
    bne check_multiplayer_command
    jmp receive_sound
check_multiplayer_command:
    cmp #$49                  ; SOU_TRN
    bne check_mlt_req
    jmp receive_sound_transfer
check_mlt_req:
    cmp #$89                  ; MLT_REQ
    bne check_mask_command
    jmp receive_controller_mode
check_mask_command:
    cmp #$B9                  ; MASK_EN
    beq receive_mask
    cmp #$59                  ; PAL_TRN
    bne check_attribute_transfer
    jmp receive_palette_transfer
check_attribute_transfer:
    cmp #$A9                  ; ATTR_TRN
    bne check_attribute_set
    jmp receive_attribute_transfer
check_attribute_set:
    cmp #$B1                  ; ATTR_SET
    beq queue_attribute_command
    cmp #$99                  ; CHR_TRN
    bne check_border_map
    jmp receive_border_chr
check_border_map:
    cmp #$A1                  ; PCT_TRN
    bne check_palette_set
    jmp receive_border_pct
check_palette_set:
    cmp #$51                  ; PAL_SET
    bne check_palette_pair
    lda packet+9
    bmi queue_attribute_command
    jmp receive_palette_set
check_palette_pair:
    cmp #$20                  ; PAL01, PAL23, PAL03, PAL12
    bcc receive_palette_pair
packet_done:
    rts

receive_mask:
    lda packet+1
    and #3
set_mask_mode:
    cmp #3
    bne check_freeze_mask
    ; A fill request samples the selected game palette, including when
    ; it repeats the current mode or a user palette overrides the image.
    ldx palettes
    stx mask_fill_color
    bra check_mask_change
check_freeze_mask:
    cmp #1
    bne check_mask_change
    ; Any active mask already holds the viewport. Keep a solid fill
    ; visible if freeze follows one of the two fill modes.
    lda mask_mode
    bne packet_done
    lda #1
check_mask_change:
    cmp mask_mode
    beq packet_done
    sta mask_mode
    cmp #0
    bne mask_capture_changed
    lda masked_game_palette_pending
    beq mask_capture_changed
    jsr game_palette_changed
mask_capture_changed:
    ; Freeze preserves the displayed tile set. Discard any partial frame or
    ; half-written inactive tile set and capture again from row zero on resume.
    ldx transfer_dest
    bne packet_done           ; The receiver keeps reading while masked.
    jmp restart_capture

receive_palette_pair:
    ; Color zero is shared by the four palettes and the SNES backdrop.
    lda packet+1
    sta palettes
    sta palettes+8
    sta palettes+16
    sta palettes+24
    lda packet+2
    and #$7F
    sta palettes+1
    sta palettes+9
    sta palettes+17
    sta palettes+25
    rep #$20
.a16
    lda packet
    and #$0018
    lsr a
    tax
    ldy palette_pairs,x        ; Offsets for shade 1 of each destination palette.
    lda palette_pairs+2,x
    sta palette_pair
    sep #$20
.a8
    ldx #3
    jsr copy_palette_colors
    ldy palette_pair           ; X now points to the second color group.
    jsr copy_palette_colors
    lda #1
    jmp game_palette_changed

copy_palette_colors:
    lda #3
    sta palette_colors_left
palette_color:
    lda packet,x
    sta palettes,y
    inx
    iny
    lda packet,x
    and #$7F
    sta palettes,y
    inx
    iny
    dec palette_colors_left
    bne palette_color
    rts

default_palettes:
    ldx #0
    ldy #0
default_color_byte:
    lda palette,x
    sta palettes,y
    iny
    inx
    cpx #8
    bne default_color_byte
    ldx #0
    cpy #32
    bne default_color_byte
    rts

apply_palettes:
    stz CGADD
    lda menu_palette
    bne apply_visible_user_palette
    jmp publish_visible_game_palette
apply_visible_user_palette:
    jmp apply_user_palette

.segment "LATE_CODE"
publish_visible_game_palette:
    ldx #0
    lda masked_game_palette_pending
    beq publish_palette_byte
    ; Restore the held game colors when the menu releases an override.
publish_masked_palette_byte:
    lda VISIBLE_GAME_PALETTES,x
    sta CGDATA
    inx
    cpx #32
    bne publish_masked_palette_byte
    stz palette_dirty
    rts
publish_palette_byte:
    lda palettes,x
    sta VISIBLE_GAME_PALETTES,x
    sta CGDATA
    inx
    cpx #32
    bne publish_palette_byte
    stz palette_dirty
    rts

.segment "CODE"
set_mask_display:
    lda mask_mode
    cmp #2
    bcc normal_viewport_map
    ldx #0
    cmp #3
    bne publish_mask_fill
    ldx mask_fill_color
publish_mask_fill:
    lda #MASK_COLOR
    sta CGADD
    rep #$20
.a16
    txa
    sep #$20
.a8
    sta CGDATA
    xba
    sta CGDATA
    xba
    lda #>MASK_MAP
    bra select_map
normal_viewport_map:
    lda #>MAP
select_map:
    sta BG3SC
    lda #4
    pha
    lda menu_hide_border
    bne select_menu_layer
    pla
    ora #1
    pha
select_menu_layer:
    lda menu_open
    ora paint_visible
    beq write_display_layers
    pla
    ora #2
    bra publish_display_layers
write_display_layers:
    pla
publish_display_layers:
    sta TM
    rts

.segment "RODATA"
palette_pairs:
    .word 2,10, 18,26, 2,26, 10,18

.pushseg
.segment "LATE_CODE"
; Drain the ICD latch promptly and hold this accepted packet until
; its ordinary dispatch slot. Continuation packets and ABI polls
; retain their immediate handler.
stage_data_packet:
    lda pending_packets
    ora legacy_explicit_poll
    bne local_dispatch_packet
    lda cartridge_mode
    cmp #2
    bne local_dispatch_packet
    lda packet
    cmp #$81
    bne local_dispatch_packet
    inc data_packet_pending
    .if REGION = 2
    ; A stopped guest still releases the receiver after the same budget.
    lda #CAPTURE_BUDGET
    sta data_capture_budget
    .endif
    sec
    rts
local_dispatch_packet:
    clc
    rts
.popseg
