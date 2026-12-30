; SPDX-License-Identifier: GPL-3.0-or-later
; Cartridge-authored SNES code changes the viewport backdrop after transfers.
command_input:
    ld a, [previous_keys]
    cpl
    and d
    ld b, a
    ld a, d
    ld [previous_keys], a
    ld a, b
    and a
    ret z
    ld hl, .buttons
.index:
    rra
    jr c, .dispatch
    inc hl
    inc hl
    jr .index
.dispatch:
    ld a, [hli]
    ld h, [hl]
    ld l, a
    jp hl
.buttons:
    dw send_near_code, start_near_code, ordinary_palette, transfer_far_code
    dw blocked_write, start_far_code, transfer_mirror_code, start_mirror_code

send_near_code:
    ld hl, send_hook_boundary
    call send_and_wait
    ld hl, reject_hook_overrun
    call send_and_wait
    ld hl, reject_non_wram_bank
    call send_and_wait
    ld hl, send_hook_tail
    call send_and_wait
    ld hl, send_hook_extension
    call send_and_wait
    ld hl, send_hook_code
    call send_and_wait
    ld hl, send_nmi_handler
    call send_and_wait
    ld hl, send_wram_across_pages
    call send_and_wait
    ld hl, near_code_1
    call send_and_wait
    ld hl, near_code_2
    call send_and_wait
    ld hl, near_code_3
    call send_and_wait
    ld hl, near_code_4
    call send_and_wait
    ld hl, reject_before_wram
    call send_and_wait
    ld hl, install_hook
    jp send_packet
start_near_code:
    ld hl, near_jump
    jp send_packet
ordinary_palette:
    ld hl, green_backdrop
    jp send_packet
transfer_far_code:
    ld hl, far_code
    ld de, far_transfer
    jp transfer_program
blocked_write:
    ld hl, zero_length_guard
    call send_and_wait
    ld hl, excess_length_guard
    call send_and_wait
    ld hl, zero_length_send
    call send_and_wait
    ld hl, excess_length_send
    call send_and_wait
    ld hl, invalid_send
    jp send_packet
start_far_code:
    ld hl, far_jump
    jp send_packet
transfer_mirror_code:
    ld hl, mirror_code
    ld de, mirror_transfer
    jr transfer_program
start_mirror_code:
    ld hl, mirror_jump
    jp send_packet

transfer_program:
    push hl
    push de
    ld hl, freeze
    call send_and_wait
    pop de
    pop hl
    call upload_screen_data
    ld hl, unmask
    jp send_packet

INCLUDE "screen_transfer.asm"

MACRO command_address
    dw (\1) & $FFFF
    db (\1) >> 16
ENDM

near_code_1:
    db $79
    command_address $001700    ; Documented cartridge setup page.
    db 11
    db $AD, $20, $18             ; LDA $1820: updated by the command hook
    db $C9, $12, $D0, $20       ; CMP #$12 / BNE return at $1727.
    db $9C, $22, $18             ; Clear the next NMI's marker.
    db $A9                      ; LDA immediate, split across packets.
    ASSERT @ - near_code_1 == 16
near_code_2:
    db $79
    command_address $7E170B    ; Same page through the full WRAM bank.
    db 11
    db $81, $8D, $00, $42       ; Retain autojoy and enable NMI.
    db $CB                      ; WAI until the next VBlank.
    db $A9, $01, $8D, $00, $42  ; Disable NMI.
    db $AD                      ; LDA $1822, split across packets.
    ASSERT @ - near_code_2 == 16
near_code_3:
    db $79
    command_address $801716
    db 11
    db $22, $18
    db $C9, $C7, $D0, $0B       ; Only paint red if the NMI handler ran.
    db $9C, $21, $21             ; STZ $2121
    db $A9, $1F
    ASSERT @ - near_code_3 == 16
near_code_4:
    db $79
    command_address $001721
    db 7
    db $8D, $22, $21            ; Low byte of red RGB555.
    db $9C, $22, $21            ; High byte.
    db $60
    ds 4, 0
    ASSERT @ - near_code_4 == 16
send_hook_code:
    db $79
    command_address $800A00    ; Lower WRAM mirror, read by the hook in bank $00.
    db 11
    db $AD, $C2, $02, $C9, $12  ; Check current command for JUMP.
    db $D0, $03, $4C, $00, $09  ; Continue in the extension page on JUMP.
    db $60
send_hook_tail:
    db $79
    command_address $BF0860    ; Last mirrored bank, executed through bank $00.
    db 11
    db $AE, $FF, $0A, $E0, $A6  ; Check the last permitted byte in the hook window.
    db $D0, $03, $8D, $20, $18  ; Record command only when the overrun was rejected.
    db $60
send_hook_extension:
    db $79
    command_address $000900    ; Documented SOU_TRN initialization workspace.
    db 10
    db $48, $A9, $39, $8D, $21, $18, $68 ; Preserve A across the marker store.
    db $4C, $60, $08
    ds 1, 0
send_nmi_handler:
    db $79
    command_address $001840
    db 8
    db $48, $A9, $C7, $8D, $22, $18, $68 ; Save A, write the marker, restore A.
    db $40                      ; RTI
    ds 3, 0
    ASSERT @ - send_nmi_handler == 16
send_wram_across_pages:
    db $79
    command_address $0017FF
    db 2, $76, $5A
    ds 9, 0
reject_before_wram:
    db $79
    command_address $0016FF    ; Both bytes must be rejected as one span.
    db 2, $00, $60
    ds 9, 0
send_hook_boundary:
    db $79
    command_address $3F0AFF    ; Last mirror before the non-WRAM bank $40.
    db 1, $A6
    ds 10, 0
reject_hook_overrun:
    db $79
    command_address $000AFF
    db 2, $00, $00
    ds 9, 0
reject_non_wram_bank:
    db $79
    command_address $400AFF    ; An adjacent bank that does not mirror low WRAM.
    db 1, $00
    ds 10, 0
install_hook:
    db $79
    command_address $000800
    db 4, $4C, $00, $0A, $EA  ; Jump to the separately uploaded code.
    ds 7, 0
near_jump:
    db $91
    command_address $001700
    command_address $001840
    ds 9, 0
green_backdrop:
    db $01
    dw $03E0, $56B5, $294A, $0842, $56B5, $294A, $0842
    db 0
far_transfer:
    db $81
    command_address $7FF000
    ds 12, 0
mirror_transfer:
    db $81
    command_address $7EB000
    ds 12, 0
far_jump:
    db $91
    command_address $7FF000
    ds 12, 0
mirror_jump:
    db $91
    command_address $7EB000
    ds 12, 0
invalid_send:
    db $79
    command_address $7FFFFF
    db 2, $FF, $FF
    ds 9, 0
zero_length_send:
    db $79
    command_address $7F2000
    db 0, $A6, $A7, $A8, $A9, $AA, $AB, $AC, $AD, $AE, $AF, $B0
    ASSERT @ - zero_length_send == 16
excess_length_send:
    db $79
    command_address $7F2010
    db 12, $D1, $D2, $D3, $D4, $D5, $D6, $D7, $D8, $D9, $DA, $DB
    ASSERT @ - excess_length_send == 16
zero_length_guard:
    db $79
    command_address $7F200B
    db 1, $6E
    ds 10, 0
excess_length_guard:
    db $79
    command_address $7F201B
    db 1, $6E
    ds 10, 0
freeze:
    db $B9, 1
    ds 14, 0
unmask:
    db $B9, 0
    ds 14, 0

far_code:
    db $AF, $FF, $FF, $7F        ; LDA $7FFFFF: require the last transfer byte.
    db $C9, $A6, $D0, far_return - far_validate_end
far_validate_end:
    db $AF, $0A, $20, $7F        ; LDA $7F200A: final byte of zero-length send.
    db $C9, $B0, $D0, far_return - far_zero_length_end
far_zero_length_end:
    db $AF, $1A, $20, $7F        ; LDA $7F201A: final byte of oversized send.
    db $C9, $DB, $D0, far_return - far_excess_length_end
far_excess_length_end:
    db $AF, $0B, $20, $7F        ; LDA $7F200B: following byte must be untouched.
    db $C9, $6E, $D0, far_return - far_zero_guard_end
far_zero_guard_end:
    db $AF, $1B, $20, $7F        ; LDA $7F201B: following byte must be untouched.
    db $C9, $6E, $D0, far_return - far_excess_guard_end
far_excess_guard_end:
    db $A9, $FE, $8D, $40, $21  ; Request IPL using the resident driver's legacy port.
    db $A2, $00, $00            ; LDX #0: bound the wait for the $AA/$BB signature.
far_poll:
    db $AD, $40, $21, $C9, $AA, $D0, far_poll_next - far_check_bb
far_check_bb:
    db $AD, $41, $21, $C9, $BB, $F0, far_play_marker - far_poll_next
far_poll_next:
    db $CA, $D0, (far_poll - far_poll_end) & $FF
far_poll_end:
    db $80, far_return - far_play_marker
far_play_marker:
    db $9C, $21, $21             ; STZ $2121
    db $9C, $22, $21             ; Low byte of blue RGB555
    db $A9, $7C, $8D, $22, $21  ; High byte
    db $A9, $B4, $8F, $10, $F1, $7F
far_return:
    db $6B                      ; RTL to the firmware.
    ds $0FFF - (@ - far_code), 0
    db $A6
ASSERT @ - far_code == $1000

mirror_code:
    db $AF, $FF, $BF, $7E        ; LDA $7EBFFF: verify the independent upload.
    db $C9, $53, $D0, $11
    db $9C, $21, $21
    db $A9, $1F, $8D, $22, $21  ; Low byte of magenta RGB555
    db $A9, $7C, $8D, $22, $21
    db $A9, $D2, $8F, $10, $B1, $7E
    db $6B
    ds $0FFF - (@ - mirror_code), 0
    db $53
ASSERT @ - mirror_code == $1000
