; SPDX-License-Identifier: GPL-3.0-or-later
; Cartridge-callable entry points independently implemented from the
; published external ABI and command/scanout observations.
.segment "ABI_POLL"
    jmp legacy_poll
    jmp legacy_poll

.segment "ABI_TRANSFER"
    jmp legacy_capture
    jmp legacy_capture

.segment "CODE"

legacy_poll:
    php
    rep #$10
.i16
    jsr receive_packet
    plp
.i8
    rts

legacy_capture:
    php
    rep #$10
.i16
    inc legacy_capture_active
    ldx #WRAM_TRANSFER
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
    beq legacy_finish_capture
    ldx legacy_transfer_budget
    inx
    stx legacy_transfer_budget
    bne legacy_capture_poll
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
legacy_finish_capture:
    stz legacy_capture_active
    jsr clear_screen_transfer
    plp
.i8
    rts
.i16
