; SPDX-License-Identifier: GPL-3.0-or-later
; The pad selects one command on a rising edge. The test only sends through
; FF00. It changes the underlying viewport one GB frame after freezing it.
DEF previous_keys EQU $C100
DEF change_tile EQU $C101

IF !DEF(GBB_ATTRIBUTE_WITNESS) && !DEF(GBB_TRANSFER_WITNESS) && !DEF(GBB_ATTRIBUTE_FILE_WITNESS) && !DEF(GBB_BORDER_WITNESS) && !DEF(GBB_MULTIPLAYER_WITNESS) && !DEF(GBB_AUDIO_WITNESS) && !DEF(GBB_SOUND_TRANSFER_WITNESS) && !DEF(GBB_WRAM_WITNESS) && !DEF(GBB_ATTRACTION_WITNESS) && !DEF(GBB_RETAIL_COMMAND_WITNESS)
command_input:
    ld a, [change_tile]
    and a
    jr z, .read_keys
    xor a
    ld [change_tile], a
    ld a, 3
    ld [$9841], a
.read_keys:
    ld a, [previous_keys]
    cpl
    and d
    ld b, a
    ld a, d
    ld [previous_keys], a
    ld a, b
    and a
    ret z
    ld hl, commands
.command_index:
    rra
    jr c, .send
    ld de, 16
    add hl, de
    jr .command_index
.send:
    ld a, [hl]
    cp $B9
    jr nz, .send_other
    inc hl
    ld a, [hld]
    cp 1
    jr nz, .send_other
    ld [change_tile], a
.send_other:
    ld a, [hl]
    cp $19
    call send_packet
    ; Start also sends an empty two-packet ATTR_BLK whose continuation
    ; looks like MASK_EN black. The continuation must not execute as a command.
    ret nz
    ld b, 4
    call wait_frames
    ld hl, empty_block_first
    call send_packet
    ld b, 4
    call wait_frames
    ld hl, mask_black
    call send_packet
    ld b, 4
    call wait_frames
    ld hl, final_palette
    jp send_packet
ENDC

wait_frames:
.visible:
    ldh a, [$FF44]
    cp 144
    jr nc, .visible
.blank:
    ldh a, [$FF44]
    cp 144
    jr c, .blank
    dec b
    jr nz, .visible
    ret

send_packet:
    push af
    xor a
    ldh [$FF00], a
    ld a, $30
    ldh [$FF00], a
    call pulse_space
    ld b, 16
.byte:
    ld a, [hli]
    ld d, a
    ld e, 8
.bit:
    rrc d
    ld a, $10
    jr c, .pulse
    ld a, $20
.pulse:
    ldh [$FF00], a
    nop
    nop
    nop
    ld a, $30
    ldh [$FF00], a
    call pulse_space
    dec e
    jr nz, .bit
    dec b
    jr nz, .byte
    ld a, $20
    ldh [$FF00], a
    nop
    nop
    nop
    ld a, $30
    ldh [$FF00], a
    pop af
    ret

pulse_space:
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    ret

IF !DEF(GBB_ATTRIBUTE_WITNESS) && !DEF(GBB_TRANSFER_WITNESS) && !DEF(GBB_ATTRIBUTE_FILE_WITNESS) && !DEF(GBB_BORDER_WITNESS) && !DEF(GBB_MULTIPLAYER_WITNESS) && !DEF(GBB_AUDIO_WITNESS) && !DEF(GBB_SOUND_TRANSFER_WITNESS) && !DEF(GBB_WRAM_WITNESS) && !DEF(GBB_ATTRACTION_WITNESS) && !DEF(GBB_RETAIL_COMMAND_WITNESS)
commands:
    db $01
    dw $03FF, $001F, $03E0, $7C00, $4210, $4631, $6739
    db 0
    db $B9, 1
    ds 14, 0
mask_black:
    db $B9, 2
    ds 14, 0
    db $B9, 3
    ds 14, 0
    db $B9, 0
    ds 14, 0
    db $09
    dw $7FE0, $6739, $4631, $4210, $4210, $4631, $6739
    db 0
    db $11
    dw $7C1F, $03E0, $7C00, $001F, $4210, $4631, $6739
    db 0
    db $19
    dw $0210, $6739, $4631, $4210, $4210, $4631, $6739
    db 0
empty_block_first:
    db $22
    ds 15, 0
final_palette:
    db $19
    dw $7FFF, $6739, $4631, $4210, $4210, $4631, $6739
    db 0
ENDC
