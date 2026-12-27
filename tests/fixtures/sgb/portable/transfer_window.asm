; SPDX-License-Identifier: GPL-3.0-or-later
; Each guest frame stamps its number into the low plane of tile zero.
SECTION "Header", ROM0[$0100]
    nop
    jp start
    ds $150 - @, 0

SECTION "Program", ROM0[$0150]
start:
    di
    ld sp, $FFFE
    ld b, 48
    call wait_frames
    ld hl, seed_first
    call send_packet
    ld b, 2
    call wait_frames
    ld hl, seed_last
    call send_packet
    ld b, 2
    call wait_frames
    xor a
    ldh [$FF40], a
    ld hl, $8000
    ld bc, $1000
.clear:
    xor a
    ld [hli], a
    dec bc
    ld a, b
    or c
    jr nz, .clear
    ld hl, $9800
    ld bc, 32 * 32
.map:
    xor a
    ld [hli], a
    dec bc
    ld a, b
    or c
    jr nz, .map
    ld a, $E4
    ldh [$FF47], a
    ld a, $91
    ldh [$FF40], a
    ld b, 2
    call wait_frames
IF DEF(REQUEST_DELAY)
    ; Move the request relative to the preceding Game Boy VBlank. Each
    ; iteration is 28 T-cycles except the final untaken branch.
    ld bc, REQUEST_DELAY
.request_delay:
    dec bc
    ld a, b
    or c
    jr nz, .request_delay
ENDC
    ld a, $57
    ldh [$FF80], a
    ld hl, transfer
    call send_packet
IF DEF(REQUEST_DELAY)
    ; Make the first stamp during VBlank even for a request during draw.
    ld b, 1
    call wait_frames
ENDC
IF DEF(FOLLOW_UP)
IF FOLLOW_UP != 0
    ld b, FOLLOW_UP
    call wait_frames
ENDC
    ld hl, follow_up
    call send_packet
ENDC
    ld h, 1
.phase:
    ld a, h
    ldh [$FF80], a
IF DEF(FOLLOW_UP)
    ; Leave the whole transfer image unmarked in the ordering control.
    cp 8
    ld a, 0
    jr nz, .tile_ready
    ld a, $FF
.tile_ready:
ELSE
    ld b, a
    sla a
    sla a
    sla a
    sla a
    or b
ENDC
    call write_tile
    ld b, 1
    call wait_frames
    inc h
    ld a, h
    cp 8
    jr nz, .phase
    ld a, $A5
    ldh [$FF80], a
.done:
    jr .done

write_tile:
    push hl
    ld hl, $8000
    ld b, 8
.next_line:
    ld [hli], a
    inc hl
    dec b
    jr nz, .next_line
    pop hl
    ret

seed_first:
    db $79, $00, $20, $7F, 1, $76
    ds 10, 0
seed_last:
    db $79, $FF, $2F, $7F, 1, $89
    ds 10, 0
IF DEF(FOLLOW_UP)
follow_up:
    db $79, $FF, $2F, $7F, 2, $A6, $3C
    ds 9, 0
ENDC
transfer:
    db $81, $00, $20, $7F
    ds 12, 0

DEF GBB_WRAM_WITNESS EQU 1
INCLUDE "display_commands.asm"
