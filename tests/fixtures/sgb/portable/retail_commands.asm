; SPDX-License-Identifier: GPL-3.0-or-later
command_input:
    ld a, [previous_keys]
    cpl
    and d
    and $3F
    ld b, a
    ld a, d
    ld [previous_keys], a
    ld a, b
    and a
    ret z
    ld hl, retail_packets
.packet:
    rra
    jp c, send_packet
    ld de, 16
    add hl, de
    jr .packet

retail_packets:
    ; Right: an observable PAL01 control before the prototype commands.
    db $01
    dw $03FF, $001F, $03E0, $7C00, $4210, $4631, $6739
    db 0
    ; Left, Up: enable the provisional test and OBJ features.
    db $69, 1
    ds 14, 0
    db $C1, 3, 0, 0
    ds 12, 0
    ; Down, A: disable both.
    db $69, 0
    ds 14, 0
    db $C1, 0, 0, 0
    ds 12, 0
    ; B: prove that ordinary packet processing still works.
    db $01
    dw $7FE0, $001F, $03E0, $7C00, $4210, $4631, $6739
    db 0
