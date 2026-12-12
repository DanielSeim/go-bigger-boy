; SPDX-License-Identifier: GPL-3.0-or-later
; The transfer map displays 256 unsigned tiles in 20-tile rows. The
; gameplay map stays at $9800 and is selected again after each transfer.
command_input:
    ld a, [previous_keys]
    cpl
    and d
    ld b, a
    ld a, d
    ld [previous_keys], a
    ld a, b
    and a
    ret z
    ld hl, .buttons
.index:
    rra
    jr c, .dispatch
    inc hl
    inc hl
    jr .index
.dispatch:
    ld a, [hli]
    ld h, [hl]
    ld l, a
    jp hl
.buttons:
    dw before_transfer, setup_freeze, first_transfer, set_while_frozen
    dw cancel_freeze, black_transfer, set_replacement, unmasked_transfer

before_transfer:
    ld hl, select_first
    jp send_packet

setup_freeze:
    ld hl, direct_01
    call send_and_wait
    ld hl, direct_23
    call send_and_wait
    ld hl, divide
    call send_and_wait
    ld hl, columns
    call send_and_wait
    ld hl, freeze
    jp send_packet

first_transfer:
    ld hl, palette_data
    call upload_palettes
    ld b, 2
    call wait_frames
    ld a, 3
    ld [$9841], a             ; Visible only after freeze is cancelled.
    ret

set_while_frozen:
    ld hl, select_first
    jp send_packet

cancel_freeze:
    ld hl, select_reordered
    jp send_packet

black_transfer:
    ld hl, black
    call send_and_wait
    ld hl, replacement_data
    jp upload_palettes

set_replacement:
    ld hl, select_and_unmask
    jp send_packet

unmasked_transfer:
    ld hl, palette_data
    call upload_palettes
    ld hl, select_first
    jp send_packet

upload_palettes:
    push hl
    call lcd_off
    pop hl
    ld de, $8000
    ld bc, $1000
    call copy
    ld hl, $9C00
    ld d, 0
    ld b, 13
.transfer_row:
    ld c, 20
.transfer_tile:
    ld a, d
    ld [hli], a
    inc d
    dec c
    jr nz, .transfer_tile
    ld a, l
    add 12
    ld l, a
    jr nc, .next_row
    inc h
.next_row:
    dec b
    jr nz, .transfer_row
    ld a, $99
    ldh [$FF40], a
    ld hl, transfer
    call send_packet
    ld b, 8
    call wait_frames
    call lcd_off
    ld hl, tiles
    ld de, $8000
    ld bc, 64
    call copy
    ld a, $91
    ldh [$FF40], a
    ret

lcd_off:
    ldh a, [$FF44]
    cp 144
    jr c, lcd_off
    xor a
    ldh [$FF40], a
    ret

send_and_wait:
    call send_packet
    ld b, 4
    jp wait_frames

direct_01:
    db $01
    dw $7FFF, $001F, $03E0, $7C00, $03E0, $7C00, $001F
    db 0
direct_23:
    db $09
    dw $7FFF, $03FF, $7FE0, $7C1F, $7C1F, $03FF, $7FE0
    db 0
divide:
    db $31, $12, 5
    ds 13, 0
columns:
    db $29, 9, $26, $27, $28, $29, $6F, $70, $71, $72, $73
    ds 5, 0
freeze:
    db $B9, 1
    ds 14, 0
black:
    db $B9, 2
    ds 14, 0
transfer:
    db $59
    ds 15, 0
select_first:
    db $51
    dw 511, 0, 257, 40
    db 0
    ds 6, 0
select_reordered:
    db $51
    dw 0, 511, 40, 257
    db $40
    ds 6, 0
select_and_unmask:
    db $51
    dw 511, 0, 257, 40
    db $40
    ds 6, 0

palette_data:
    dw $7FFF, $801F, $03E0, $7C00
    ds 39 * 8, 0
    dw $7C1F, $7FE0, $03FF, $001F
    ds (257 - 41) * 8, 0
    dw $03E0, $7C00, $001F, $03FF
    ds (511 - 258) * 8, 0
    dw $03FF, $7C1F, $7FE0, $03E0
ASSERT @ - palette_data == $1000

replacement_data:
    dw $7FE0, $03E0, $7C00, $001F
    ds 39 * 8, 0
    dw $001F, $03FF, $7C00, $7FE0
    ds (257 - 41) * 8, 0
    dw $7C00, $03FF, $001F, $03E0
    ds (511 - 258) * 8, 0
    dw $7C1F, $001F, $03FF, $7FE0
ASSERT @ - replacement_data == $1000
