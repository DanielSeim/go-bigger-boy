; SPDX-License-Identifier: GPL-3.0-or-later
; Upload distinct palette and attribute banks. Exercise ATTR_SET and PAL_SET
; against the same attribute store, with both freeze and black masking.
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
    dw before_transfer, setup_freeze, first_transfer, set_last_file
    dw reject_invalid_files, set_first_file, replace_and_apply, palettes_only

before_transfer:
    ld hl, last_file
    jp send_packet

setup_freeze:
    ld hl, palette_data
    ld de, palette_transfer
    call upload_screen_data
    ld hl, select_palettes
    call send_and_wait
    ; Allow the host to reacquire the restored tilemap and finish its two
    ; display uploads before requiring the captured picture to freeze.
    ld b, 6
    call wait_frames
    ld hl, freeze
    jp send_packet

first_transfer:
    ld hl, attribute_data
    ld de, attribute_transfer
    call upload_screen_data
    ld b, 2
    call wait_frames
    ld a, 3
    ld [$9841], a
    ret

set_last_file:
    ld hl, last_file
    jp send_packet

reject_invalid_files:
    ld hl, invalid_index
    call send_and_wait
    ld hl, invalid_length
    call send_and_wait
    jp send_packet

set_first_file:
    ld hl, first_file
    jp send_packet

replace_and_apply:
    ld hl, black
    call send_and_wait
    ld hl, replacement_data
    ld de, attribute_transfer
    call upload_screen_data
    ld hl, select_and_apply
    jp send_packet

palettes_only:
    ld hl, select_palettes
    jp send_packet

INCLUDE "screen_transfer.asm"

palette_transfer:
    db $59
    ds 15, 0
attribute_transfer:
    db $A9
    ds 15, 0
freeze:
    db $B9, 1
    ds 14, 0
black:
    db $B9, 2
    ds 14, 0
last_file:
    db $B1, 44
    ds 14, 0
invalid_index:
    db $B1, 45
    ds 14, 0
invalid_length:
    db $B2, 0
    ds 14, 0
    db $B9, 2                   ; A continuation that resembles MASK_EN.
    ds 14, 0
first_file:
    db $B1, $40
    ds 14, 0
select_palettes:
    db $51
    dw 0, 1, 2, 3
    db 0                        ; Leave the attribute map alone.
    ds 6, 0
select_and_apply:
    db $51
    dw 3, 2, 1, 0
    db $C0 | 44                 ; Apply the last file and cancel the black mask.
    ds 6, 0
palette_data:
    dw $7FFF, $001F, $03E0, $7C00
    dw $7FFF, $03E0, $7C00, $001F
    dw $7FFF, $03FF, $7FE0, $7C1F
    dw $03FF, $7C1F, $03FF, $7FE0
    ds $1000 - 32, 0
ASSERT @ - palette_data == $1000

attribute_data:
    REPT 18
        db $1B, $E4, $39, $4E, $93
    ENDR
    ds 43 * 90, $AA
    REPT 9
        db $A5, $1B, $00, $FF, $4E
        db $1B, $55, $AA, $39, $E4
    ENDR
    ds $1000 - 45 * 90, $FF
ASSERT @ - attribute_data == $1000

replacement_data:
    ds 44 * 90, $AA
    REPT 18
        db $E4, $FF, $55, $AA, $1B
    ENDR
    ds $1000 - 45 * 90, $FF
ASSERT @ - replacement_data == $1000
