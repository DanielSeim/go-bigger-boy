; SPDX-License-Identifier: GPL-3.0-or-later
; Owned SGB cartridge with independently authored SNES caller and image data.
DEF GBB_WRAM_WITNESS EQU 1
DEF packet EQU $C100
DEF source EQU $C110
DEF bytes_left EQU $C112

SECTION "Cartridge entry", ROM0[$0100]
    nop
    jp start
    ds $150 - @, 0

SECTION "Cartridge program", ROM0[$0150]
start:
    di
    ld sp, $FFFE
    call lcd_off
    ld hl, sample
    ld de, $8000
    ld bc, $1000
.copy_image:
    ld a, [hli]
    ld [de], a
    inc de
    dec bc
    ld a, b
    or c
    jr nz, .copy_image
    ld hl, $9C00
    ld d, 0
    ld b, 13
.row:
    ld c, 20
.tile:
    ld a, d
    ld [hli], a
    inc d
    dec c
    jr nz, .tile
    ld a, l
    add 12
    ld l, a
    jr nc, .next_row
    inc h
.next_row:
    dec b
    jr nz, .row
    ld a, $E4
    ldh [$FF47], a
    ld a, $99
    ldh [$FF40], a
    ld b, 60
    call wait_frames

    ld a, $79
    ld [packet], a
    ld a, $50
    ld [packet + 1], a
    ld a, $18
    ld [packet + 2], a
    xor a
    ld [packet + 3], a
    ld a, LOW(snes_code)
    ld [source], a
    ld a, HIGH(snes_code)
    ld [source + 1], a
    ld a, HIGH(snes_code_end - snes_code)
    ld [bytes_left + 1], a
    ld a, LOW(snes_code_end - snes_code)
    ld [bytes_left], a
.upload:
    ld hl, packet + 4
    ld a, 11
    ld [hli], a
    ld a, [source]
    ld e, a
    ld a, [source + 1]
    ld d, a
    ld b, 11
.copy_code:
    ld a, [de]
    ld [hli], a
    inc de
    dec b
    jr nz, .copy_code
    ld a, e
    ld [source], a
    ld a, d
    ld [source + 1], a
    ld hl, packet
    call send_packet
    ld hl, packet + 1
    ld a, [hl]
    add 11
    ld [hli], a
    jr nc, .remaining
    inc [hl]
.remaining:
    ld b, 4
    call wait_frames
    ld hl, bytes_left
    ld a, [hl]
    sub 11
    ld [hli], a
    ld a, [hl]
    sbc 0
    ld [hld], a
    or [hl]
    jr nz, .upload

IF LCD_DISABLED
    call lcd_off
ENDC
    ld hl, jump_packet
    call send_packet
IF !LCD_DISABLED
    ld b, 10
    call wait_frames
    ld hl, poll_packet
    call send_packet
ENDC
.idle:
    jr .idle

lcd_off:
    ldh a, [$FF44]
    cp 144
    jr c, lcd_off
    xor a
    ldh [$FF40], a
    ret

INCLUDE "display_commands.asm"

jump_packet:
    db $91, $50, $18, 0
    ds 12, 0
poll_packet:
    db $C9, 0
    ds 13, 0
    db $48

snes_code:
    INCBIN "cartridge_abi_snes.bin"
    ds (11 - (@ - snes_code) % 11) % 11, 0
snes_code_end:
ASSERT snes_code_end - snes_code <= $7B0

sample:
    FOR offset, 0, $1000, 2
        dw offset ^ $A69C
    ENDR
