; SPDX-License-Identifier: GPL-3.0-or-later
command_input:
    ld a, [previous_keys]
    cpl
    and d
    and $C0
    ld b, a
    ld a, d
    ld [previous_keys], a
    ld a, b
    and a
    ret z
    ld hl, disable_attraction
    bit 6, a
    jp nz, send_packet
    ld hl, enable_attraction
    jp send_packet

disable_attraction:
    db $61, 1
    ds 14, 0
enable_attraction:
    db $61, 0
    ds 14, 0
