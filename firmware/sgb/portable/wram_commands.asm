; SPDX-License-Identifier: GPL-3.0-or-later
.segment "CODE"

receive_data_send:
    lda packet+4
    beq wram_command_done
    cmp #12
    bcs wram_command_done
    ; A synchronous DATA_SND cannot retarget an in-flight DATA_TRN.
    rep #$20
.a16
    and #$00FF
    tay
    sep #$20
.a8
    jsr validate_data_target
    bcc wram_command_done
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
    bcc wram_command_done
    jsr load_data_target
    ldx #WRAM_TRANSFER
    jmp start_screen_transfer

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
    jmp check_wram_region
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
    and #$BF
    bne invalid_wram_region
check_low_address:
    cpx #$1800
    bcc invalid_wram_region
    cpx #$2000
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
    ora nmi_target
    ora nmi_target+1
    bne load_jump_target
    ldx #interrupt
    stx nmi_target
load_jump_target:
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
    jsl cartridge_jump
cartridge_return:
    pld
    plb
    plp
    rts
cartridge_jump:
    jml [jump_target]

cartridge_nmi:
    jml [nmi_target]
