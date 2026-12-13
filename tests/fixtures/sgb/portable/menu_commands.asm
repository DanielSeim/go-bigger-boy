; SPDX-License-Identifier: GPL-3.0-or-later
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
    ld hl, menu_packets
.packet:
    rra
    jp c, send_packet
    ld de, 16
    add hl, de
    jr .packet

menu_packets:
    ; Right and Left select two visible game palette commands.
    db $01
    dw $7FE0, $001F, $03E0, $7C00, 0, 0, 0
    db 0
    db $01
    dw $7C1F, $7C00, $03E0, $001F, 0, 0, 0
    db 0
    ; Up and Down enable and disable game priority.
    db $C9, 1
    ds 14, 0
    db $C9, 0
    ds 14, 0
    ; A prevents player colors, B prevents mapping changes.
    db $71, 1
    ds 14, 0
    db $71, 2
    ds 14, 0
    ; Select re-enables all settings, Start locks later packets out.
    db $71, 0
    ds 14, 0
    db $71, 4
    ds 14, 0
