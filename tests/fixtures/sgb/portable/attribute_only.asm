; SPDX-License-Identifier: GPL-3.0-or-later
; Upload one attribute bank with palette one on every tile. Establish
; colors directly, without depositing any palettes in the PAL_TRN store.
command_input:
    ld a, [previous_keys]
    cpl
    and d
    ld b, a
    ld a, d
    ld [previous_keys], a
    ld a, b
    bit 0, a
    jr nz, set_up
    bit 1, a
    jr nz, apply_with_pal_set
    bit 2, a
    jr nz, apply_with_attr_set
    ret
set_up:
    ld hl, direct_01
    call send_and_wait
    ld hl, attribute_data
    ld de, attribute_transfer
    jp upload_screen_data
apply_with_pal_set:
    ld hl, palette_set
    jp send_packet
apply_with_attr_set:
    ld hl, attribute_set
    jp send_packet

INCLUDE "screen_transfer.asm"
direct_01:
    db $01
    dw $7FFF, $001F, $03E0, $7C00, $03E0, $7C00, $001F
    db 0
attribute_transfer:
    db $A9
    ds 15, 0
palette_set:
    db $51
    dw 0, 0, 0, 0
    db $80
    ds 6, 0
attribute_set:
    db $B1, 0
    ds 14, 0
attribute_data:
    ds $1000, $55
