; SPDX-License-Identifier: GPL-3.0-or-later
; Start a single link byte on A. The external side must arm first.
SECTION "Serial interrupt", ROM0[$0058]
    push af
    ldh a, [$FF01]
    ld [$C001], a
    ld a, $7E
    ld [$C000], a
    pop af
    reti

SECTION "Header", ROM0[$0100]
    nop
    jp start
    ds $150 - @, 0

SECTION "Program", ROM0[$0150]
start:
    di
    ld sp, $DFFF
    xor a
    ldh [$FF0F], a
    ld [$FFFF], a
    ld [$C000], a
    ld [$C001], a
    ldh [$FF02], a
    call lcd_off
    ld hl, $9800
    ld bc, 32 * 32
.clear:
    ld [hl], ' '
    inc hl
    dec bc
    ld a, b
    or c
    jr nz, .clear
    ld hl, font
    ld de, $8200
    ld bc, font_end - font
.font:
    ld a, [hli]
    ld [de], a
    inc de
    dec bc
    ld a, b
    or c
    jr nz, .font
    ld hl, waiting_text
    ld de, $9820
    call draw_text
    xor a
    ldh [$FF42], a
    ldh [$FF43], a
    ld a, $E4
    ldh [$FF47], a
    ld a, $91
    ldh [$FF40], a
    ld a, $52               ; Display and polling loop are ready.
    ld [$C002], a
.await_start:
    ld a, $10
    ldh [$FF00], a
    ldh a, [$FF00]
    ldh a, [$FF00]
    bit 0, a
    jr nz, .await_start
    ld a, $30
    ldh [$FF00], a

    xor a
    ldh [$FF0F], a
    ld a, $08
    ld [$FFFF], a
    ld a, SEND_BYTE
    ldh [$FF01], a
    ld a, $80 + CLOCK_OWNER
    ldh [$FF02], a
    ei
    halt
    di
    xor a
    ld [$FFFF], a

    call lcd_off
    ld hl, done_text
    ld de, $9840
    call draw_text
    ld a, [$C001]
    swap a
    and $0F
    call nibble
    ld [$9844], a
    ld a, [$C001]
    and $0F
    call nibble
    ld [$9845], a
    ld a, $91
    ldh [$FF40], a
    ld a, $53               ; Both received digits are visible in VRAM.
    ld [$C002], a
.done:
    jr .done

nibble:
    add '0'
    cp '9' + 1
    ret c
    add 'A' - '9' - 1
    ret

lcd_off:
    ldh a, [$FF40]
    bit 7, a
    ret z
.vblank:
    ldh a, [$FF44]
    cp 144
    jr c, .vblank
    xor a
    ldh [$FF40], a
    ret

draw_text:
.text:
    ld a, [hli]
    and a
    ret z
    ld [de], a
    inc de
    jr .text

waiting_text:
IF CLOCK_OWNER
    db "CLOCK INT  A START", 0
ELSE
    db "CLOCK EXT  A ARM", 0
ENDC
done_text:
    db "RX: 00  IRQ DONE", 0
font:
    INCBIN "serial_font.bin"
font_end:
