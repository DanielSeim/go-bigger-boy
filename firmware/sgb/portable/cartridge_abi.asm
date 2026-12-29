; SPDX-License-Identifier: GPL-3.0-or-later
; Cartridge-callable entry points independently implemented from the
; published external ABI and command/scanout observations.
.segment "ABI_POLL"
    jmp legacy_poll
    jmp legacy_poll

.segment "ABI_SOUND"
    jmp legacy_sound
    jmp legacy_sound

.segment "ABI_TRANSFER"
    jmp legacy_capture
    jmp legacy_capture

; The fixed entry points stay in bank zero. Place their handlers in the
; space between the poll and transfer entry points.
.segment "ABI_CODE"

legacy_poll:
    php
    phb
    phd
    rep #$30
.a16
.i16
    lda #0
    tcd
    phk
    plb
    sep #$20
.a8
    .if REGION = 0
    inc legacy_explicit_poll
    .endif
    jsr receive_packet
    .if REGION = 0
    stz legacy_explicit_poll
    .endif
    pld
    plb
    plp
.i8
    rts

.macro legacy_enter
    php
    phb
    phd
    rep #$30
.a16
.i16
    lda #0
    tcd
    phk
    plb
    sep #$20
.a8
.endmacro

legacy_capture:
    legacy_enter
    inc legacy_capture_active
    ldx #WRAM_TRANSFER
    jsr legacy_capture_block
    bcs legacy_capture_done
    ; A disabled LCD cannot produce a complete block. Clear the staging area
    ; so a legacy caller cannot mistake old bytes for the requested image.
    rep #$20
.a16
    lda #0
clear_legacy_image:
    sta f:$7E0000+WRAM_TRANSFER,x
    inx
    inx
    cpx #TRANSFER_SIZE
    bne clear_legacy_image
    sep #$20
.a8
legacy_capture_done:
    stz legacy_capture_active
legacy_return:
    pld
    plb
    plp
.i8
    rts
.i16

legacy_sound:
    legacy_enter
    ; The regular command dispatcher cannot enter the hook while a previous
    ; transfer is pending. A caller reached through JUMP can.
    lda sound_capture_budget
    ora sound_transfer_ready
    bne legacy_return
    ldx #SOUND_DATA
    jsr legacy_capture_block
    bcc legacy_return
    ; A previous upload can still be installing its score driver. Leave the
    ; completed capture queued for the normal owner in that case.
    jsr service_sound_transfer
    bra legacy_return

legacy_capture_block:
    stx transfer_dest
    jsr restart_capture
    ; The cartridge-callable capture is invoked immediately after the
    ; request, while the GB still has to publish the transfer screen.
    ; Require a fresh row zero and use a finite polling budget.
    ldx #0
    stx legacy_transfer_budget
legacy_capture_poll:
    jsr capture_row
    ldx transfer_dest
    beq legacy_block_captured
    ldx legacy_transfer_budget
    inx
    stx legacy_transfer_budget
    bne legacy_capture_poll
    jsr clear_screen_transfer
    clc
    rts
legacy_block_captured:
    sec
    rts
