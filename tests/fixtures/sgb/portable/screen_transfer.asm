; SPDX-License-Identifier: GPL-3.0-or-later
; Send a 4 KiB block using the alternate tilemap, then restore the viewport.
upload_screen_data:
IF DEF(GBB_ATTRIBUTE_FILE_WITNESS) || DEF(GBB_BORDER_WITNESS) || DEF(GBB_SOUND_TRANSFER_WITNESS) || DEF(GBB_WRAM_WITNESS)
    push de                    ; Command to send after loading the transfer map.
ENDC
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
IF DEF(GBB_ATTRIBUTE_FILE_WITNESS) || DEF(GBB_BORDER_WITNESS) || DEF(GBB_SOUND_TRANSFER_WITNESS) || DEF(GBB_WRAM_WITNESS)
    pop hl
ELSE
    ld hl, transfer
ENDC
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
