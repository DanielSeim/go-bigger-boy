; SPDX-License-Identifier: GPL-3.0-or-later
; Read JOYP IDs and both key groups. Each player's row shows eight key
; markers and an ID marker at column 8 when that player was observable.
DEF seen_players EQU $C104
DEF player_buttons EQU $C105
DEF started_polling EQU $C109

sample_players:
    ld a, [started_polling]
    and a
    jr nz, .active
    inc a
    ld [started_polling], a
    ld hl, one_player
    call send_packet
.active:
    call poll_players
    call request_players
    push hl
    ld b, 1
    call wait_frames
    call draw_players
    pop hl
    ld a, h
    and a
    jr z, .wait
    call send_packet
.wait:
    ld b, 4
    jp wait_frames

poll_players:
    xor a
    ld hl, seen_players
    REPT 5
        ld [hli], a
    ENDR
    ld a, $30
    ldh [$FF00], a
    ld b, 4
    ld d, 0
.read_player:
    ldh a, [$FF00]
    cpl
    and $03
    ld e, a
    ld a, $20
    ldh [$FF00], a
    call pulse_space
    ldh a, [$FF00]
    cpl
    and $0F
    ld c, a
    ld a, $10
    ldh [$FF00], a
    call pulse_space
    ldh a, [$FF00]
    cpl
    and $0F
    swap a
    or c
    ld hl, player_buttons
    add hl, de
    ld [hl], a
    ld hl, player_flags
    add hl, de
    ld c, [hl]
    ld hl, seen_players
    ld a, [hl]
    or c
    ld [hl], a
    ld a, $30
    ldh [$FF00], a
    dec b
    jr nz, .read_player
    ret

draw_players:
    ld c, 4
    ld hl, $9820
    ld de, player_buttons
.player_row:
    ld a, [de]
    ld b, 8
.button:
    rra
    jr nc, .released
    ld [hl], 3
    jr .next_button
.released:
    ld [hl], 0
.next_button:
    inc hl
    dec b
    jr nz, .button
    ld a, [seen_players]
    rrca
    ld [seen_players], a
    ld a, 0
    jr nc, .draw_id
    ld a, 2
.draw_id:
    ld [hli], a
    push bc
    ld bc, 32 - 9
    add hl, bc
    pop bc
    inc de
    dec c
    jr nz, .player_row
    ret

request_players:
    ; A rising edge on the first pad selects the requested player count.
    ld a, [player_buttons]
    and $0F
    ld d, a
    ld a, [previous_keys]
    cpl
    and d
    ld b, a
    ld a, d
    ld [previous_keys], a
    ld a, b
    bit 0, a
    ld hl, two_players
    ret nz
    bit 1, a
    ld hl, four_players
    ret nz
    bit 2, a
    ld hl, one_player
    ret nz
    bit 3, a
    ld hl, reserved_mode
    ret nz
    ld hl, 0
    ret

player_flags:
    db 1, 2, 4, 8
two_players:
    db $89, 1
    ds 14, 0
four_players:
    db $89, 3
    ds 14, 0
one_player:
    db $89, 0
    ds 14, 0
reserved_mode:
    db $89, 2
    ds 14, 0
