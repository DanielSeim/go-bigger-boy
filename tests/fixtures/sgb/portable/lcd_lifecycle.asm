; SPDX-License-Identifier: GPL-3.0-or-later
; Right turns off LCD at VBlank; Left turns it back on with a different map.
; Position the restart marker in the final row to detect stale row data.
lcd_lifecycle:
    bit 0, d
    ret z
    xor a
    ldh [$FF40], a
    ld a, 3
    ld [$9841], a
    ld [$9A21], a
.wait_left:
    ld a, $20
    ldh [$FF00], a
    ldh a, [$FF00]
    ldh a, [$FF00]
    bit 1, a
    jr nz, .wait_left
    ld a, $30
    ldh [$FF00], a
    ld a, $91
    ldh [$FF40], a
    ret
