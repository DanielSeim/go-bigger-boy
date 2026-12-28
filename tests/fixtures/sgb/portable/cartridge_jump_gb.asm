; SPDX-License-Identifier: GPL-3.0-or-later
; Owned SGB cartridge sending a far JUMP and an independent follow-up.
DEF GBB_WRAM_WITNESS EQU 1

SECTION "Cartridge entry", ROM0[$0100]
    nop
    jp start
    ds $150 - @, 0

SECTION "Cartridge program", ROM0[$0150]
start:
    di
    ld sp, $FFFE
    ; Wait for both the original and the replacement splash to finish.
    ld b, 240
    call wait_frames
    ld b, 240
    call wait_frames
    ld b, 200
    call wait_frames
    ld hl, trampoline
    call send_packet
    ld b, 8
    call wait_frames
    ld hl, program_1
    call send_packet
    ld b, 8
    call wait_frames
    ld hl, program_2
    call send_packet
    ld b, 8
    call wait_frames
    ld hl, program_3
    call send_packet
    ld b, 8
    call wait_frames
    ld hl, program_4
    call send_packet
    ld b, 8
    call wait_frames
    ld hl, program_5
    call send_packet
    ld b, 8
    call wait_frames
    ld hl, clear_marker
    call send_packet
    ld b, 8
    call wait_frames
    ; Install the hook tail before the hook's first instruction.
    ld hl, hook_end
    call send_packet
    ld b, 8
    call wait_frames
    ld hl, hook_start
    call send_packet
    ld b, 8
    call wait_frames
    ld hl, initial_palette
    call send_packet
    ld b, 8
    call wait_frames
    ld hl, launch
    call send_packet
    ld b, 110
    call wait_frames
    ld hl, follow_up
    call send_packet
.idle:
    jr .idle

INCLUDE "display_commands.asm"

trampoline:
    db $79, $40, $18, $00, 1, $60 ; RTS in cartridge-owned bank-zero WRAM
    ds 10, 0
program_1:
    db $79, $00, $20, $7F, 11
    INCBIN "cartridge_jump_snes.bin", 0, 11
program_2:
    db $79, $0B, $20, $7F, 11
    INCBIN "cartridge_jump_snes.bin", 11, 11
program_3:
    db $79, $16, $20, $7F, 11
    INCBIN "cartridge_jump_snes.bin", 22, 11
program_4:
    db $79, $21, $20, $7F, 11
    INCBIN "cartridge_jump_snes.bin", 33, 11
program_5:
    db $79, $2C, $20, $7F, 11
    INCBIN "cartridge_jump_snes.bin", 44, 11
clear_marker:
    db $79, $40, $20, $7F, 1, 0
    ds 10, 0
hook_end:
    db $79, $0B, $08, $00, 11
    INCBIN "cartridge_jump_snes.bin", 66, 11
hook_start:
    db $79, $00, $08, $00, 11
    INCBIN "cartridge_jump_snes.bin", 55, 11
initial_palette:
    db $09                        ; PAL23 bypasses the PAL01 gate.
    dw $03E0, $03E0, $03E0, $03E0, $03E0, $03E0, $03E0
    db 0
launch:
IF SKIP_JUMP
    ; Run an ordinary command to keep the packet count and cadence constant.
    db $C9
    ds 15, 0
ELSE
    db $91, $00, $20, $7F
    ds 12, 0
ENDC
follow_up:
    db $01                        ; Change shared backdrop to red.
    dw $001F, $001F, $001F, $001F, $001F, $001F, $001F
    db 0
