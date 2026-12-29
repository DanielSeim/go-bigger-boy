; SPDX-License-Identifier: GPL-3.0-or-later
; Upload the observer after boot. Send a marker and then two packets
; without a cartridge-side wait between them.
DEF GBB_WRAM_WITNESS EQU 1
DEF UPLOAD_BLOCKS EQU 13

SECTION "Cartridge entry", ROM0[$0100]
    nop
    jp start
    ds $150 - @, 0

SECTION "Cartridge program", ROM0[$0150]
start:
    di
    ld sp, $FFFE
    ; Wait for either the original or replacement startup to finish.
    ld b, 240
    call wait_frames
    ld b, 240
    call wait_frames
    ld b, 200
    call wait_frames
    ld hl, program
    ld c, UPLOAD_BLOCKS
.install:
    ld b, 8
    call wait_frames
    call send_packet
    dec c
    jr nz, .install
    ld b, 8
    call wait_frames
    ld hl, launch
    call send_packet
    ld b, 6
    call wait_frames
    ld hl, marker
    call send_packet
    ld b, 1
    call wait_frames
    ld hl, stale
    call send_packet
IF !DEF(OMIT_NEWEST)
    ld hl, latest
    call send_packet
ENDC
.hold:
    jr .hold

INCLUDE "display_commands.asm"

program:
FOR index, UPLOAD_BLOCKS
    db $79, LOW($2000 + index * 11), HIGH($2000 + index * 11), $7F, 11
    INCBIN "cartridge_icd2_snes.bin", index * 11, 11
ENDR
launch:
    db $91, $00, $20, $7F
    ds 12, 0
marker:
    db $79, $00, $21, $7F, 1, $46
    ds 10, 0
stale:
    db $79, $01, $21, $7F, 1, $A1
    ds 10, 0
latest:
    db $79, $02, $21, $7F, 1, $B2
    ds 10, 0
