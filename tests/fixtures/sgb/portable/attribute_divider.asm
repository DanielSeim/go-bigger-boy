; SPDX-License-Identifier: GPL-3.0-or-later
; Reset attributes before each division so its colors distinguish an
; accepted offscreen coordinate from an ignored packet.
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
    jr c, .send
    inc hl
    inc hl
    jr .index
.send:
    ld a, [hli]
    ld h, [hl]
    ld l, a
.next:
    ld a, [hl]
    and a
    ret z
    call send_packet
    ld b, 5
    call wait_frames
    jr .next
.buttons:
    dw colors, outside_right, outside_bottom, far_right
    dw far_bottom, last_column, last_row, colors

colors:
    db $01
    dw $7FFF, $001F, $03E0, $7C00, $03E0, $7C00, $001F
    db 0
    db $09
    dw $7FFF, $03FF, $7FE0, $7C1F, $7C1F, $03FF, $7FE0
    db 0
    db 0

MACRO divider
    db $21, 1, 1, 0, 0, 0, 19, 17
    ds 8, 0
    db $31, \1, \2
    ds 14, 0
ENDM
outside_right:
    divider $2D, 20
outside_bottom:
    divider $6D, 18
far_right:
    divider $2D, 255
far_bottom:
    divider $6D, 255
last_column:
    divider $2D, 19
last_row:
    divider $6D, 17
PURGE divider
