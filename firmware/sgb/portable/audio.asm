; SPDX-License-Identifier: GPL-3.0-or-later

; Wait for the echoed IPL index at the byte loop, where a call and
; return would delay every byte before the guest is released.
.macro boot_send_ipl_byte on_timeout, near_timeout
    .local wait_echo, acknowledged
    sta APU1
    txa
    sta APU0
    ldy #$FFFF
wait_echo:
    cmp APU0
    beq acknowledged
    dey
    bne wait_echo
    .if near_timeout
        bra on_timeout
    .else
        jmp on_timeout
    .endif
acknowledged:
    inx
.endmacro
; Boot the independently authored resident driver over the hardware IPL ports.
.segment "CODE"

boot_audio:
    stz audio_state
    stz audio_token
    stz audio_version
    stz resident_image_valid
    stz resident_gain_saved
    stz sound_transfer_ready
    stz sound_capture_budget
    stz sound_deferred_packet
    stz sound_queued_screen
    stz vendor_shift_needed
    stz pending_sound
    stz vendor_ready_budget
    stz vendor_install_phase
    stz vendor_prefetch
    stz vendor_sample_staged
    stz vendor_deferred_install
    stz vendor_staged_catalog
    stz vendor_cache_valid
    stz vendor_cache_pristine
    stz vendor_cache_active
    stz vendor_promoting
    stz vendor_boot_extension
    ldx #0
    stx vendor_bank_end
    stx vendor_sample_end
    stx vendor_sample_start
    stx vendor_sample_regions
    stx vendor_saved_bytes
    stx vendor_cache_cutoff
    jsr wait_audio_ipl
    bcs boot_ipl_found
    rts
boot_ipl_found:
    stz APU2
    lda #2
    sta APU3
    lda #1
    sta APU1
    lda #$CC
    sta APU0
    jsr wait_audio_echo
    bcs boot_upload_resident
    rts
boot_upload_resident:
    ldx #0
upload_resident_byte:
    lda f:$018000,x           ; SPC_DATA occupies the start of LoROM bank 1.
    boot_send_ipl_byte boot_audio_done, 1
    cpx #resident_spc_end - resident_spc
    bne upload_resident_byte
    lda #(((resident_spc_end - resident_spc + 2) | 1) & $FF)
    sta sound_upload_token
    jsr boot_vendor_cache
    bcc boot_audio_done
    stz APU1
    stz APU2
    lda #2
    sta APU3
    lda sound_upload_token
    sta APU0
    jsr wait_audio_echo
    bcc boot_audio_done
    inc resident_image_valid
    lda #2
    sta audio_state            ; Driver starts on the SPC while the GB boots.
    inc vendor_cache_valid
    inc vendor_cache_pristine
boot_audio_done:
    rts
.segment "LATE_CODE"
boot_vendor_cache:
    ; The resident player and its score and sample inputs end below
    ; the extension's installed address, $5000.
    stz APU2
    lda #$50
    sta APU3
    jsr start_vendor_block
    bcs :+
    jmp boot_cache_done
:
    ldx #0
boot_cache_extension:
    lda f:$018000+(vendor_extension-resident_spc),x
    boot_send_ipl_byte boot_cache_done, 0
    cpx #vendor_extension_end - vendor_extension
    bne boot_cache_extension
    lda #(((vendor_extension_end - vendor_extension + 2) | 1) & $FF)
    sta sound_upload_token
    ldx #VENDOR_CACHE_START
    stx APU2
    jsr start_vendor_block
    bcs :+
    jmp boot_cache_done
:
    ldx #0
boot_cache_program:
    lda f:$018000+(vendor_spc-resident_spc),x
    boot_send_ipl_byte boot_cache_done, 0
    cpx #vendor_spc_end - vendor_spc
    bne boot_cache_program
    lda #(((vendor_spc_end - vendor_spc + 2) | 1) & $FF)
    sta sound_upload_token
    ldx #$4F00
    stx APU2
    jsr start_vendor_block
    bcs :+
    jmp boot_cache_done
:
    ldx #0
boot_cache_copier:
    ; Keep the cold upload at the cursor boundary for guest/SNES phase.
    ; The resident SPC copies the timer helper above the cursor itself.
    lda f:$018000+(vendor_promote-resident_spc),x
    boot_send_ipl_byte boot_cache_done, 0
    cpx #vendor_promote_end - vendor_promote
    bne boot_cache_copier
    lda #(((vendor_promote_end - vendor_promote + 2) | 1) & $FF)
    sta sound_upload_token
    inc vendor_boot_extension
    sec
boot_cache_done:
    rts
.segment "CODE"
sound_done:
    rts

check_audio_owner:
    lda audio_state
    cmp #2
    bne sound_done
    lda APU3
    cmp #$A5
    bne sound_done
    lda APU1
    cmp #$DB
    beq known_audio_driver
    cmp #$C4
    bcc sound_done
    cmp #$CB
    bcs sound_done
known_audio_driver:
    pha
    lda APU0
    cmp #$5A
    beq arm_audio_driver
    pla
    rts
arm_audio_driver:
    pla
    sta audio_version
    stz APU1
    stz APU2
    stz APU3
    stz APU0
    lda #0
    jsr wait_audio_echo
    bcs audio_armed
    jmp audio_offline
audio_armed:
    stz audio_token
    stz vendor_ready_budget
    lda #1
    sta audio_state
    lda commander_mute
    beq dispatch_queued_sound
    jsr send_commander_mute
dispatch_queued_sound:
    lda pending_sound
    beq sound_done
    stz pending_sound
    jmp receive_sound

receive_sound:
    lda packet+1
    cmp #$80
    beq check_effect_b
    cmp #$31
    bcs invalid_sound_command
check_effect_b:
    lda packet+2
    cmp #$80
    beq check_sound_attributes
    cmp #$1A
    bcs invalid_sound_command
check_sound_attributes:
    lda packet+3
    cmp #$C0
    bcs invalid_sound_command
    lda audio_state
    cmp #1
    beq sound_attributes_valid
    lda vendor_install_phase
    bne queue_sound_command
    lda vendor_deferred_install
    beq check_driver_starting
    jmp check_staged_score
check_driver_starting:
    lda audio_state
    cmp #2                    ; A known upload may still be starting.
    bne invalid_sound_command
    lda vendor_ready_budget    ; An ordinary executable may own the audio ports.
    beq invalid_sound_command
queue_sound_command:
    inc pending_sound
invalid_sound_command:
    rts
.segment "LATE_CODE"
check_staged_score:
    ; A resident handoff can follow an asset-only preload. Keep its
    ; first SOUND request ordered without installing the score driver.
    lda audio_state
    cmp #2
    beq staged_score_ready
    ldy vendor_bank_end
    beq staged_sound_done
staged_score_ready:
    jmp queue_sound_command
staged_sound_done:
    rts
.segment "CODE"
sound_attributes_valid:
    lda audio_version
    cmp #$DB
    bne resident_sound_request
    jmp receive_vendor_sound
resident_sound_request:
    lda packet+4
    cmp #$80
    beq stage_sound
    lda audio_version
    cmp #$C4
    beq resident_score_check
    lda packet+4
    cmp #2
    bcs unknown_resident_sound
    bra stage_sound
resident_score_check:
    lda packet+4
    cmp #$10
    bcc stage_sound
unknown_resident_sound:
    rts
stage_sound:
    sta APU2
    lda packet+3
    sta APU1
    lda #2
    sta APU3
    jsr send_audio_command
    bcc audio_offline
    lda packet+1
    sta APU1
    lda packet+2
    sta APU2
    stz APU3
    jsr send_audio_command
    bcc audio_offline
    rts

send_audio_command:
    inc audio_token
    lda audio_token
    cmp #$FE
    bne send_audio_token
    inc audio_token
send_audio_token:
    lda audio_token
    sta APU0
    bra wait_audio_echo
audio_offline:
    stz resident_gain_saved
    lda vendor_shift_needed
    beq :+
    stz vendor_shift_needed
    lda sound_queued_screen
    sta sound_transfer_ready
:
    stz audio_state
    stz pending_sound
    stz vendor_ready_budget
    stz vendor_install_phase
    stz vendor_prefetch
    stz vendor_sample_staged
    stz vendor_deferred_install
    stz vendor_staged_catalog
    stz vendor_cache_valid
    stz vendor_cache_pristine
    stz vendor_cache_active
    stz vendor_promoting
    stz vendor_boot_extension
    stz vendor_cache_cutoff
    stz vendor_cache_cutoff+1
    rts

send_commander_mute:
    lda audio_state
    cmp #1
    bne commander_mute_done
    lda commander_mute
    sta APU1
    lda #4
    sta APU3
    jsr send_audio_command
    bcc audio_offline
commander_mute_done:
    rts

wait_audio_ipl:
    ldy #$FFFF
check_ipl_signature:
    lda APU0
    cmp #$AA
    bne retry_ipl
    lda APU1
    cmp #$BB
    beq audio_acknowledged
retry_ipl:
    dey
    bne check_ipl_signature
    clc
    rts

; A = expected token. X is retained for upload and length loops.
wait_audio_echo:
    ldy #$FFFF
check_audio_echo:
    cmp APU0
    beq audio_acknowledged
    dey
    bne check_audio_echo
    clc
    rts
audio_acknowledged:
    sec
    rts

.if !SGB2
.pushseg
.segment "LATE_CODE"
; Header acceptance is the host-visible startup landmark. The PAL
; field is longer, so it reaches the first gain write one field sooner.
arm_startup_gain:
    .if REGION = 2
    lda #7
    .else
    lda #8
    .endif
    sta startup_gain_fields
    rts

service_startup_gain:
    lda startup_gain_fields
    beq startup_gain_done
    dec startup_gain_fields
    bne startup_gain_done
    lda audio_state
    cmp #1
    bne startup_gain_done
    lda audio_version
    cmp #$C4
    bcc startup_gain_done
    cmp #$CB
    bcs startup_gain_done
    phy
    lda #6
    sta APU3
    jsr send_audio_command
    ply
    bcc startup_gain_offline
startup_gain_done:
    rts
startup_gain_offline:
    jmp audio_offline
.popseg
.endif

.include "sound_transfer.asm"
.include "vendor_audio.asm"
.include "vendor_sample_plan.asm"

.segment "SPC_DATA"
resident_spc:
    .incbin "resident-spc.bin"
resident_spc_end:
vendor_spc:
    .incbin "vendor-spc.bin"
vendor_spc_end:
vendor_extension:
    .incbin "vendor-extension.bin"
vendor_extension_end:
vendor_promote:
    .incbin "vendor-promote.bin"
vendor_promote_end:
vendor_cache_cleanup:
    .incbin "vendor-cache-cleanup.bin"
vendor_cache_cleanup_end:
vendor_sample_shift:
    .incbin "vendor-sample-shift.bin"
vendor_sample_shift_end:

vendor_sample_scatter:
    .incbin "vendor-sample-scatter.bin"
vendor_sample_scatter_end:
