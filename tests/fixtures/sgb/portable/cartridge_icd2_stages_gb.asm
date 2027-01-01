; SPDX-License-Identifier: GPL-3.0-or-later
; Leave each receive phase stable for a full guest field.
DEF GBB_WRAM_WITNESS EQU 1
DEF UPLOAD_BLOCKS EQU 120

SECTION "Cartridge entry", ROM0[$0100]
    nop
    jp start
    ds $150 - @, 0

SECTION "Cartridge program", ROM0[$0150]
start:
    di
    ld sp, $FFFE
    ld b, 240
    call wait_frames
    ld b, 240
    call wait_frames
    ld b, 200
    call wait_frames
    ld hl, program
    ld c, UPLOAD_BLOCKS
.install:
    ld b, 6
    call wait_frames
    call send_packet
    dec c
    jr nz, .install
    ld b, 6
    call wait_frames
    ld hl, launch
    call send_packet
    ld de, first_marker
    call send_phases
    ld de, second_marker
    call send_phases
.hold:
    jr .hold

send_phases:
    ld a, $10
    ldh [$FF00], a
.wait_start:
    ldh a, [$FF00]
    bit 0, a
    jr nz, .wait_start
    ld a, $30
    ldh [$FF00], a
    call next_field
    ld h, d
    ld l, e
    call send_packet

    call next_field
    xor a
    ldh [$FF00], a
    ld a, $30
    ldh [$FF00], a
    call next_field
    ld hl, newer
    ld d, [hl]
    inc hl
    ld e, 8
    call send_bits
    ld d, [hl]
    inc hl
    ld e, 7
    call send_bits
    call next_field
    ld e, 1
    call send_bits
    call next_field
    ld c, 14
.remainder:
    ld d, [hl]
    inc hl
    ld e, 8
    call send_bits
    dec c
    jr nz, .remainder
    call next_field
    ld a, $20
    ldh [$FF00], a
    nop
    nop
    nop
    ld a, $30
    ldh [$FF00], a
    ret

next_field:
    ld b, 1
    jp wait_frames

; Match the ordinary packet sender's pulse shape.
send_bits:
    rrc d
    ld a, $10
    jr c, .pulse
    ld a, $20
.pulse:
    ldh [$FF00], a
    nop
    nop
    nop
    ld a, $30
    ldh [$FF00], a
    call pulse_space
    dec e
    jr nz, send_bits
    ret

INCLUDE "display_commands.asm"

program:
FOR index, UPLOAD_BLOCKS
    db $79, LOW($2000 + index * 11), HIGH($2000 + index * 11), $7F, 11
    INCBIN "cartridge_icd2_stages_snes.bin", index * 11, 11
ENDR
launch:
    db $91, $00, $20, $7F
    ds 12, 0
first_marker:
    db $79, $A1, $21, $7F, 1, $46
    ds 10, 0
second_marker:
    db $79, $A1, $21, $7F, 1, $57
    ds 10, 0
newer:
    db $79, $C3, $21, $7F, 1, $B2
    ds 10, 0
