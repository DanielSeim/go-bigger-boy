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
IF DEF(SEED_WAIT)
    ld b, SEED_WAIT
ELSE
    ld b, 48
ENDC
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
IF DEF(STABLE_PAYLOAD)
    ld hl, payload
    ld de, $8000
    ld bc, $1000
.load_tiles:
    ld a, [hli]
    ld [de], a
    inc de
    dec bc
    ld a, b
    or c
    jr nz, .load_tiles
    ld hl, $9800
    ld b, 13
    ld d, 0
.map_row:
    ld c, 20
.map_tile:
    ld a, d
    ld [hli], a
    inc d
    dec c
    jr nz, .map_tile
    ld a, l
    add 12
    ld l, a
    jr nc, .map_row_end
    inc h
.map_row_end:
    dec b
    jr nz, .map_row
ELSE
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
ENDC
IF DEF(LCD_START_DELAY)
    ; Change the guest LCD phase without changing the timed request.
    ld bc, LCD_START_DELAY
.lcd_start_delay:
    dec bc
    ld a, b
    or c
    jr nz, .lcd_start_delay
ENDC
    ld a, $E4
    ldh [$FF47], a
    ld a, $91
    ldh [$FF40], a
    ld b, 2
    call wait_frames
IF DEF(LCD_OFF)
    xor a
    ldh [$FF40], a
ENDC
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
IF DEF(REQUEST_DELAY) && !DEF(STABLE_PAYLOAD)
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
IF DEF(LCD_OFF)
    ; Wait without relying on scanout while the host's blocked capture expires.
    ld d, 12
.wait_without_lcd:
    ld bc, 2508
.wait_guest_clocks:
    dec bc
    ld a, b
    or c
    jr nz, .wait_guest_clocks
    dec d
    jr nz, .wait_without_lcd
    ld a, $A5
    ldh [$FF80], a
.done_disabled:
    jr .done_disabled
ELIF DEF(STABLE_PAYLOAD)
    ; Keep the 4 KiB image stable from before the request through the
    ; entire observation. The phase markers only sample elapsed frames.
    ld b, 5
    call wait_frames
    ld a, $A5
    ldh [$FF80], a
.done_stable:
    jr .done_stable
ELSE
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
IF DEF(SHOW_TRANSFER_RESULT)
    jp show_transfer_result
ELSE
    jr .done
ENDC
ENDC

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

IF DEF(SHOW_TRANSFER_RESULT)
; Report the result only after the A5 completion marker. The reader runs
; from SNES WRAM and leaves all three observed destination bytes intact.
show_transfer_result:
    ld hl, status_packets
    ld c, 8
.status_block:
    ld b, 5
    call wait_frames
    call send_packet
    dec c
    jr nz, .status_block
    ld b, 5
    call wait_frames
    ld hl, status_jump
    call send_packet
.status_hold:
    jr .status_hold

status_packets:
FOR index, 8
    db $79, LOW($4000 + index * 11), HIGH($4000 + index * 11), $7F, 11
    INCBIN "transfer_readback.bin", index * 11, 11
ENDR
status_jump:
    db $91, $00, $40, $7F
    ds 12, 0
ENDC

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

IF DEF(STABLE_PAYLOAD)
payload:
    FOR tile, 256
        FOR line, 8
            db tile ^ (line * 17), (tile * 3 + line * 37) & $FF
        ENDR
    ENDR
ENDC
