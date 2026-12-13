; SPDX-License-Identifier: GPL-3.0-or-later
; Boot the independently authored resident driver over the hardware IPL ports.
.segment "CODE"

boot_audio:
    stz audio_state
    stz audio_token
    stz audio_version
    stz sound_transfer_ready
    stz sound_capture_budget
    stz pending_sound
    stz vendor_ready_budget
    stz vendor_install_phase
    stz vendor_sample_staged
    stz vendor_deferred_install
    stz vendor_staged_catalog
    ldx #0
    stx vendor_bank_end
    stx vendor_sample_end
    stx vendor_sample_start
    stx vendor_sample_bias
    jsr wait_audio_ipl
    bcc sound_done
    stz APU2
    lda #2
    sta APU3
    lda #1
    sta APU1
    lda #$CC
    sta APU0
    jsr wait_audio_echo
    bcc sound_done
    ldx #0
upload_resident_byte:
    lda f:$018000,x           ; SPC_DATA occupies the start of LoROM bank 1.
    sta APU1
    txa
    sta APU0
    jsr wait_audio_echo
    bcc sound_done
    inx
    cpx #resident_spc_end - resident_spc
    bne upload_resident_byte
    stz APU1
    stz APU2
    lda #2
    sta APU3
    lda #(((resident_spc_end - resident_spc + 2) | 1) & $FF)
    sta APU0
    jsr wait_audio_echo
    bcc sound_done
    lda #2
    sta audio_state            ; Driver starts on the SPC while the GB boots.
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
    ora vendor_deferred_install
    bne queue_sound_command
    lda audio_state
    cmp #2                    ; A known upload may still be starting.
    bne invalid_sound_command
    lda vendor_ready_budget    ; An ordinary executable may own the audio ports.
    beq invalid_sound_command
queue_sound_command:
    inc pending_sound
invalid_sound_command:
    rts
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
    cmp #3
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
    stz audio_state
    stz pending_sound
    stz vendor_ready_budget
    stz vendor_install_phase
    stz vendor_sample_staged
    stz vendor_deferred_install
    stz vendor_staged_catalog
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

.include "sound_transfer.asm"
.include "vendor_audio.asm"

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
