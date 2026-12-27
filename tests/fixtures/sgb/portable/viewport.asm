; SPDX-License-Identifier: GPL-3.0-or-later
; Owned GB cartridge. The top-left tile shows the boot model. The first eight
; tiles of the next row show Right, Left, Up, Down, A, B, Select, Start.
SECTION "Cartridge entry", ROM0[$0100]
    nop
    jp start
    ds $150 - @, 0

SECTION "Cartridge program", ROM0[$0150]
start:
    di
    ld sp, $FFFE
    ld d, a
    ld a, c
    cp $14
    jr nz, .unknown
    ld a, [$C050]
    cp $FB
    jr nz, .unknown
    ld a, d
    cp $01
    ld a, 1
    jr z, .model
    ld a, d
    cp $FF
    ld a, 2
    jr z, .model
.unknown:
    ld a, 3
.model:
    push af
.wait_blank:
    ldh a, [$FF44]
    cp 144
    jr c, .wait_blank
    xor a
    ldh [$FF40], a
    ld hl, tiles
    ld de, $8000
    ld bc, 64
    call copy
    ld hl, tilemap
    ld de, $9800
    ld bc, 32 * 32
    call copy
    pop af
    ld [$9800], a
    ld a, $E4
    ldh [$FF47], a
    ld a, $91
    ldh [$FF40], a
IF DEF(GBB_COMMAND_WITNESS)
    xor a
    ld [previous_keys], a
    ld [change_tile], a
ENDC
IF DEF(GBB_MULTIPLAYER_WITNESS)
    ld [started_polling], a
ENDC
IF DEF(GBB_EFFECT_WITNESS)
    ld [effect_index], a
ENDC
IF DEF(GBB_RESIDENT_MUSIC_WITNESS)
    ld [resident_index], a
ENDC
IF DEF(GBB_LCD_WITNESS)
    xor a
    ld [countdown], a
ENDC
IF DEF(GBB_VIDEO_RATE_WITNESS)
    xor a
    ld [frame_counter], a
ENDC
IF DEF(GBB_RTC_WITNESS)
    xor a
    ld [rtc_last_a], a
ENDC

.sample:
    ldh a, [$FF44]
    cp 144
    jr c, .sample
IF DEF(GBB_MULTIPLAYER_WITNESS)
    call sample_players
ELSE
IF DEF(GBB_VIDEO_RATE_WITNESS)
    ld a, [frame_counter]
    inc a
    ld [frame_counter], a
IF DEF(GBB_VIDEO_RATE_ALL_ROWS)
    ld hl, $9808
    ld c, 18
.counter_row:
    ld a, [frame_counter]
    ld d, a
    ; Four base-4 digits keep the complete update within GB VBlank.
    REPT 4
        ld a, d
        and 3
        ld [hli], a
        srl d
        srl d
    ENDR
    ld de, 28
    add hl, de
    dec c
    jr nz, .counter_row
ELSE
    ld d, a
    ld hl, $9820
    ld b, 8
    call write_counter
    ld a, [frame_counter]
    ld d, a
    ld hl, $9A00
    ld b, 8
    call write_counter
ENDC
ELSE
    ld a, $20
    ldh [$FF00], a
    ldh a, [$FF00]
    ldh a, [$FF00]
    cpl
    and $0F
    ld d, a
    ld a, $10
    ldh [$FF00], a
    ldh a, [$FF00]
    ldh a, [$FF00]
    cpl
    and $0F
    swap a
    or d
    ld d, a
    ld a, $30
    ldh [$FF00], a
IF DEF(GBB_LCD_WITNESS)
    call lcd_lifecycle
ELIF DEF(GBB_COMMAND_WITNESS)
    call command_input
ELSE
    ld hl, $9820
    ld b, 8
.input_tile:
    xor a
    srl d
    jr nc, .store
    ld a, 3
.store:
    ld [hli], a
    dec b
    jr nz, .input_tile
IF DEF(GBB_BATTERY_WITNESS)
    call battery_marker
ENDC
IF DEF(GBB_RTC_WITNESS)
    call rtc_marker
ENDC
ENDC
ENDC
ENDC
.wait_visible:
    ldh a, [$FF44]
    cp 144
    jr nc, .wait_visible
    jr .sample

copy:
    ld a, [hli]
    ld [de], a
    inc de
    dec bc
    ld a, b
    or c
    jr nz, copy
    ret

IF DEF(GBB_BATTERY_WITNESS)
; Two correlated bytes distinguish a guest save from empty or partial SRAM.
; Start writes the record, Select erases it, and every frame shows its
; current validity in the bottom-right viewport tile.
battery_marker:
    ld a, $0A
    ld [$0000], a
    ld a, [$9827]
    and a
    jr z, .check_erase
    ld a, $5A
    ld [$A017], a
    ld a, $A5
    ld [$BFFE], a
    jr .read
.check_erase:
    ld a, [$9826]
    and a
    jr z, .read
    xor a
    ld [$A017], a
    ld [$BFFE], a
.read:
    ld a, [$A017]
    cp $5A
    jr nz, .empty
    ld a, [$BFFE]
    cp $A5
    ld a, 3
    jr z, .display
.empty:
    xor a
.display:
    ld [$9A33], a
    xor a
    ld [$0000], a
    ret
ENDC

IF DEF(GBB_RTC_WITNESS)
    INCLUDE "rtc.asm"
ENDC

IF DEF(GBB_VIDEO_RATE_WITNESS)
write_counter:
    xor a
    srl d
    jr nc, .store
    ld a, 3
.store:
    ld [hli], a
    dec b
    jr nz, write_counter
    ret
DEF frame_counter EQU $C080
ENDC

IF DEF(GBB_COMMAND_WITNESS)
    INCLUDE "display_commands.asm"
ENDC
IF DEF(GBB_ATTRIBUTE_BOUNDS_WITNESS)
    INCLUDE "attribute_bounds.asm"
ELIF DEF(GBB_ATTRIBUTE_DIVIDER_WITNESS)
    INCLUDE "attribute_divider.asm"
ELIF DEF(GBB_ATTRIBUTE_WITNESS)
    INCLUDE "attribute_commands.asm"
ENDC
IF DEF(GBB_MASKED_PALETTE_WITNESS)
    INCLUDE "masked_palettes.asm"
ELIF DEF(GBB_TRANSFER_WITNESS)
    INCLUDE "palette_transfer.asm"
ENDC
IF DEF(GBB_ATTRIBUTE_ONLY_WITNESS)
    INCLUDE "attribute_only.asm"
ELIF DEF(GBB_ATTRIBUTE_FILE_WITNESS)
    INCLUDE "attribute_files.asm"
ENDC
IF DEF(GBB_BORDER_WITNESS)
    INCLUDE "border_commands.asm"
ENDC
IF DEF(GBB_MULTIPLAYER_WITNESS)
    INCLUDE "multiplayer.asm"
ENDC
IF DEF(GBB_AUDIO_WITNESS)
    INCLUDE "audio_commands.asm"
ENDC
IF DEF(GBB_SOUND_TRANSFER_WITNESS)
    INCLUDE "sound_transfer.asm"
ENDC
IF DEF(GBB_WRAM_WITNESS)
    INCLUDE "wram_commands.asm"
ENDC
IF DEF(GBB_ATTRACTION_WITNESS)
    INCLUDE "attraction_commands.asm"
ENDC
IF DEF(GBB_RETAIL_COMMAND_WITNESS)
    INCLUDE "retail_commands.asm"
ENDC
IF DEF(GBB_MENU_COMMAND_WITNESS)
    INCLUDE "menu_commands.asm"
ENDC
IF DEF(GBB_LCD_WITNESS)
    INCLUDE "lcd_lifecycle.asm"
ENDC

tiles:
    ds 16, 0
    REPT 8
        db $FF, 0
    ENDR
    REPT 8
        db 0, $FF
    ENDR
    ds 16, $FF

tilemap:
    FOR row, 32
        FOR column, 32
            db (row + column * 3) & 3
        ENDR
    ENDR
