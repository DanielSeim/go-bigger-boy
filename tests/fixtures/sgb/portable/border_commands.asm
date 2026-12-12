; SPDX-License-Identifier: GPL-3.0-or-later
; Owned border with asymmetric four-plane tiles and two deliberate overlays.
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
    dw low_tiles, first_map, high_tiles, freeze_and_change
    dw black_viewport, backdrop_viewport, cancel_freeze, replace_map

low_tiles:
    ld hl, freeze
    call send_and_wait
    ld hl, chr_low
    ld de, chr_low_packet
    jp upload_screen_data

first_map:
    ld hl, pct_first
    ld de, pct_packet
    jp upload_screen_data

high_tiles:
    ld hl, chr_high
    ld de, chr_high_packet
    call upload_screen_data
    jp cancel_freeze

freeze_and_change:
    ld hl, freeze
    call send_and_wait
    ld a, 3
    ld [$9841], a
    ret

black_viewport:
    ld hl, black
    jp send_packet

backdrop_viewport:
    ld hl, backdrop
    jp send_packet

cancel_freeze:
    ld hl, normal
    jp send_packet

replace_map:
    ld hl, freeze
    call send_and_wait
    ld hl, pct_replacement
    ld de, pct_packet
    call upload_screen_data
    jp cancel_freeze

INCLUDE "screen_transfer.asm"

chr_low_packet:
    db $99, 0
    ds 14, 0
chr_high_packet:
    db $99, 1
    ds 14, 0
pct_packet:
    db $A1
    ds 15, 0
freeze:
    db $B9, 1
    ds 14, 0
black:
    db $B9, 2
    ds 14, 0
backdrop:
    db $B9, 3
    ds 14, 0
normal:
    db $B9, 0
    ds 14, 0

chr_low:
    ds 32, 0
    REPT 4
        db $F0, $0F
    ENDR
    ds 24, 0
    ds 125 * 32, 0
    ds 16, $FF
    ds 16, 0
ASSERT @ - chr_low == $1000

PUSHS
SECTION "Border upper tiles", ROMX, BANK[1]
chr_high:
    ds 16, 0
    ds 16, $FF
    ds 126 * 32, 0
    ds 32, $FF
ASSERT @ - chr_high == $1000

SECTION "Border map data", ROM0
MACRO border_map
    FOR row, 28
        FOR column, 32
            IF row == 5 && column == 6
                dw 1 | (6 << 10)
            ELIF row == 12 && column == 12
                dw 128 | (5 << 10)
            ELIF row >= 5 && row < 23 && column >= 6 && column < 26
                dw 4 << 10
            ELIF column == 0
                dw 127 | (5 << 10)
            ELIF column == 31
                dw 255 | (6 << 10)
            ELIF row == 27
                dw 128 | (5 << 10)
            ELSE
                dw 1 | ((4 + column % 3) << 10) | ((column & 1) << 14) | ((row & 1) << 15)
            ENDC
        ENDR
    ENDR
    ds 32 * 2, 0
    ds $800 - 29 * 32 * 2, 0
ENDM

; Colors 0 through 15 of a palette, with color 0 deliberately nonwhite.
MACRO border_palette
    dw $4210, \1, \2, \3, \4, 0, 0, 0, \5, 0, 0, 0, \6, 0, 0, \7
ENDM

pct_first:
    border_map
    border_palette $001F, $03E0, $7FE0, $7C00, $03FF, $7C1F, $7FFF
    border_palette $03FF, $7FE0, $001F, $7C1F, $03E0, $7C00, $7FFF
    border_palette $7C1F, $03FF, $03E0, $7FE0, $001F, $7C00, $03FF
    ds $1000 - $860, 0
ASSERT @ - pct_first == $1000

pct_replacement:
    border_map
    border_palette $03FF, $7FE0, $001F, $7C1F, $03E0, $7C00, $7FFF
    border_palette $7C1F, $03FF, $03E0, $7FE0, $001F, $7C00, $03FF
    border_palette $001F, $03E0, $7FE0, $7C00, $03FF, $7C1F, $7FFF
    ds $1000 - $860, 0
ASSERT @ - pct_replacement == $1000

POPS
