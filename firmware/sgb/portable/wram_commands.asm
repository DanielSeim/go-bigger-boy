; SPDX-License-Identifier: GPL-3.0-or-later
.segment "CODE"

receive_data_send:
    lda packet+4
    beq full_data_payload
    cmp #12
    bcc valid_data_length
full_data_payload:
    ; The original starts copying even when the count is zero or
    ; exceeds the packet. Expose only the bytes the cartridge supplied.
    lda #11
    sta packet+4
valid_data_length:
    ; A synchronous DATA_SND cannot retarget an in-flight DATA_TRN.
    rep #$20
.a16
    and #$00FF
    tay
    sep #$20
.a8
    jsr validate_data_target
    bcc data_command_done
    jsr load_direct_target
    ldx #0
    ldy #0
send_wram_byte:
    lda packet+5,x
    sta [jump_target],y
    iny
    inx
    txa
    cmp packet+4
    bcc send_wram_byte
    rts

receive_data_transfer:
    ldy #TRANSFER_SIZE
    jsr validate_data_target
    bcc data_command_done
    jsr load_data_target
    jmp arm_data_capture
data_command_done:
    rts

load_data_target:
    lda packet+3
    sta data_target+2
    ldx packet+1
    stx data_target
    rts

load_direct_target:
    lda packet+3
    sta jump_target+2
    ldx packet+1
    stx jump_target
    rts

; Validate the full span in cartridge-owned WRAM. Y is the byte count.
validate_data_target:
    lda packet+3
    ldx packet+1
    jsr check_wram_region
    bcc wram_command_done
    rep #$20
.a16
    tya
    dec a
    clc
    adc packet+1
    tax
    sep #$20
.a8
    bcs invalid_wram_region
    lda packet+3
    jsr check_wram_region
    bcc wram_command_done
    ; Only bank $7F spans the whole bank. Compare the start against the
    ; lower bound of the end's region to reject writes across holes.
    cmp #$7F
    beq wram_command_done
    cpx #$B000
    bcs span_border_wram
    cpx #CARTRIDGE_WRAM
    bcs span_high_mirror
    ldx #CARTRIDGE_HOOK
    bra check_span_start
span_border_wram:
    ldx #$B000
    bra check_span_start
span_high_mirror:
    ldx #CARTRIDGE_WRAM
    bra check_span_start
check_span_start:
    rep #$20
.a16
    txa
    cmp packet+1
    sep #$20
.a8
    beq valid_wram_region
    bcs invalid_wram_region
    sec
wram_command_done:
    rts

; The start and end must share the same documented, contiguous free region.
check_wram_region:
    cmp #$7F
    beq valid_wram_region
    cmp #$7E
    bne check_low_wram
    cpx #$B000
    bcc check_low_address
    cpx #$C000
    bcc valid_wram_region
    bra invalid_wram_region
check_low_wram:
    and #$40                    ; Low WRAM is mirrored in $00–3F and $80–BF.
    bne invalid_wram_region
check_low_address:
    cpx #CARTRIDGE_HOOK
    bcc invalid_wram_region
    cpx #CARTRIDGE_HOOK_END
    bcc valid_wram_region
    cpx #CARTRIDGE_WRAM
    bcc invalid_wram_region
    cpx #CARTRIDGE_WRAM_END
    bcs invalid_wram_region
valid_wram_region:
    sec
    rts
invalid_wram_region:
    clc
    rts

copy_transferred_wram:
    rep #$20
.a16
    ldx #0
    ldy #0
copy_wram_word:
    lda f:$7E0000+WRAM_TRANSFER,x
    sta [data_target],y
    inx
    inx
    iny
    iny
    cpy #TRANSFER_SIZE
    bne copy_wram_word
    sep #$20
.a8
    rts

receive_jump:
    lda packet+3
    ldx packet+1
    jsr check_wram_region
    bcc wram_command_done
    ldx packet+4
    stx nmi_target
    lda packet+6
    sta nmi_target+2
    jsr load_direct_target
    lda jump_target+2
    bne far_cartridge_jump
    php
    phb
    phd
    jsr cartridge_jump
    bra cartridge_return
far_cartridge_jump:
    php
    phb
    phd
    jsl $800000 + call_far_cartridge
cartridge_return:
    pld
    plb
    plp
    rts
cartridge_jump:
    jml [jump_target]

cartridge_nmi:
    jmp dispatch_cartridge_nmi

.pushseg
.segment "LATE_CODE"
dispatch_cartridge_nmi:
    ; JUMP exposes all three pointer bytes to the cartridge, including zero.
    ; Preserve the interrupted accumulator and flags in either width.
    php
    sep #$20
.a8
    pha
    lda f:$7E0000+nmi_target
    ora f:$7E0000+nmi_target+1
    ora f:$7E0000+nmi_target+2
    beq empty_cartridge_nmi
    pla
    plp
    jml [nmi_target]
empty_cartridge_nmi:
    pla
    plp
    rti

call_far_cartridge:
    ; The inner JSL always stacks bank $80, even when called via bank $00.
    ; A cartridge may return with RTL or JMP to a bank-zero RTS trampoline.
    jsl cartridge_jump
    sep #$20
.a8
    phk
    pla
    bmi far_return_complete
    pla                        ; A bank-zero RTS leaves the inner bank byte.
far_return_complete:
    rtl                        ; Return to the original caller's bank.

arm_data_capture:
    ; A disabled LCD may never produce a complete transfer. Bound the
    ; packet wait as for SOU_TRN so the cartridge can still send commands.
    .if REGION = 2
    lda data_capture_budget
    bne local_budget_armed
    .endif
    lda #CAPTURE_BUDGET
    sta data_capture_budget
local_budget_armed:
    ldx #WRAM_TRANSFER
    .if REGION = 0 .and SGB2
    ; The NTSC SGB2 reference waits past the preceding viewport's
    ; final-row alias when DATA_TRN arrives during the wrap.
    lda old_status
    cmp #$FF                  ; The invalidated cursor gives no frame history.
    beq local_data_without_prior
    and #$F8
    beq local_data_defer
    cmp #(ROWS << 3)
    bne local_data_without_prior
local_data_defer:
    jsr start_screen_transfer
    inc data_wait_row_zero
    rts
local_data_without_prior:
    jmp start_screen_transfer
    .else
    jmp start_screen_transfer
    .endif

check_capture_budgets:
    lda data_capture_budget
    beq check_sound_capture_budget
    dec data_capture_budget
    bne capture_still_waiting
    bra expire_capture
check_sound_capture_budget:
    lda sound_capture_budget
    beq capture_still_waiting
    dec sound_capture_budget
    bne capture_still_waiting
expire_capture:
    .if REGION = 2
    stz data_packet_pending
    .endif
    jsr clear_screen_transfer
    jmp restart_capture
capture_still_waiting:
    rts

.if REGION = 0 .and SGB2
advance_capture_status:
    lda new_status
    sta old_status
    and #$F8
    bne leave_request_row_zero
    lda data_wait_row_zero
    beq check_frame_pending
    stz data_wait_row_zero
    rts
check_frame_pending:
    lda capture_complete
    bne late_row_return
    stz next_row
late_row_return:
    rts
leave_request_row_zero:
    ; Dispatch can span the alias. A visible successor proves that
    ; the old row-zero window has already expired.
    cmp #(ROWS << 3)
    bcs late_row_return
    stz data_wait_row_zero
    rts
.endif
.popseg
