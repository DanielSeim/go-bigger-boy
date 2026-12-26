; SPDX-License-Identifier: GPL-3.0-or-later
; Reset attributes between rectangles so the last command is visible
; independently of the preceding case.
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
    dw colors, right_edge, bottom_edge, both_edges
    dw wholly_outside, far_edge, in_range, colors

colors:
    db $01
    dw $7FFF, $001F, $03E0, $7C00, $03E0, $7C00, $001F
    db 0
    db $09
    dw $7FFF, $03FF, $7FE0, $7C1F, $7C1F, $03FF, $7FE0
    db 0
    db 0

MACRO rectangle
    ; Restore the whole viewport to palette 0 before sending the case.
    db $21, 1, 1, 0, 0, 0, 19, 17
    ds 8, 0
    db $21, 1, \1, $39, \2, \3, \4, \5
    ds 9, 0
ENDM
right_edge:
    rectangle 7, 16, 2, 20, 6
bottom_edge:
    rectangle 7, 3, 14, 7, 18
both_edges:
    rectangle 7, 16, 14, 20, 18
wholly_outside:
    rectangle 4, 20, 18, 21, 19
far_edge:
    rectangle 7, 16, 14, 255, 255
in_range:
    rectangle 7, 16, 2, 19, 6
PURGE rectangle
