; SPDX-License-Identifier: GPL-3.0-or-later
; Each rising pad edge starts a known attribute workload over the usual tiles.
DEF remaining_packets EQU $C102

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
.next_command:
    ld a, [hl]
    and 7
    ret z
    ld [remaining_packets], a
.next_packet:
    call send_packet
    ld b, 4
    call wait_frames
    ld a, [remaining_packets]
    dec a
    ld [remaining_packets], a
    jr nz, .next_packet
    jr .next_command
.buttons:
    dw set_colors, vertical_split, horizontal_split, line_attributes
    dw block_attributes, row_major, column_major, malformed_control

set_colors:
    db $01
    dw $7FFF, $001F, $03E0, $7C00, $03E0, $7C00, $001F
    db 0
    db $09
    dw $7FFF, $03FF, $7FE0, $7C1F, $7C1F, $03FF, $7FE0
    db 0
    db 0
vertical_split:
    db $31, $12, 5
    ds 13, 0
    db 0
horizontal_split:
    db $31, $67, 4
    ds 13, 0
    db 0
line_attributes:
    db $2A, 17, $80, $20
    ds 12, $1F          ; Invalid columns must leave the map alone.
    db $E0, $53, $91
    ds 13, 0
    db 0
block_attributes:
    db $22, 3
    db 7, $39, 2, 2, 7, 6
    db 1, 0, 0, 0, 1, 1
    db 2, 0, 10, 10, 13, 13
    ds 12, 0
    db 0
row_major:
    db $3E, 0, 0
    dw 360
    db 0
    REPT 30
        db $1B, $E4, $39
    ENDR
    db 0
column_major:
    db $3A, 0, 16
    dw 45
    db 1
    REPT 3
        db $E4, $36, $C9, $6C
    ENDR
    ds 14, 0
    db 0
malformed_control:
    db $21, 1, 4, $10, 4, 4, 15, 15
    ds 8, 0
    db $21, 3, 7, $2A, 0, 0, 19, 17 ; Only one packet for three data sets.
    ds 8, 0
    db $39, 0, 0
    dw 44                           ; Only one packet for 44 entries.
    db 0
    ds 10, $FF
    db 0
