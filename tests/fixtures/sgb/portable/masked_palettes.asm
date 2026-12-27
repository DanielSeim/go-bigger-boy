; SPDX-License-Identifier: GPL-3.0-or-later
; Compare direct palettes, queued palette changes and stored palette loads
; while the LCD remains enabled between commands outside the upload.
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
    dw set_initial, freeze, black, color_zero, set_pending, load_stored, cancel, set_stored

set_initial:
    ld hl, palette_initial
    jp send_packet
set_pending:
    ld hl, palette_pending
    jp send_packet
freeze:
    ld hl, freeze_packet
    jp send_packet
black:
    ld hl, black_packet
    jp send_packet
color_zero:
    ld hl, color_zero_packet
    jp send_packet
cancel:
    ld hl, cancel_packet
    jp send_packet
set_stored:
    ld hl, select_stored
    jp send_packet
load_stored:
    ld hl, palette_data
    jp upload_screen_data

INCLUDE "screen_transfer.asm"

palette_initial:
    db $01
    dw $03FF, $001F, $03E0, $7C00, $03E0, $7C00, $001F
    db 0
palette_pending:
    db $01
    dw $7FE0, $7C1F, $03FF, $001F, $03E0, $7C00, $001F
    db 0
freeze_packet:
    db $B9, 1
    ds 14, 0
black_packet:
    db $B9, 2
    ds 14, 0
color_zero_packet:
    db $B9, 3
    ds 14, 0
cancel_packet:
    db $B9, 0
    ds 14, 0
transfer:
    db $59
    ds 15, 0
select_stored:
    db $51
    ds 15, 0
palette_data:
    REPT 512
        dw $7C1F, $7FE0, $03FF, $03E0
    ENDR
