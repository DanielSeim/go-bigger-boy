; SPDX-License-Identifier: GPL-3.0-or-later
; Distinct score pitch tables, split into two blocks. The first upload
; also crosses an IPL token wrap, and the final upload restores the defaults.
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
    dw play_score, load_first_score, load_bad_score, load_second_score
    dw stop_score, reload_defaults, play_score, stop_score

load_first_score:
    ld hl, first_score
    jr transfer_score
load_bad_score:
    ld hl, malformed_score
    jr transfer_score
load_second_score:
    ld hl, second_score
    jr transfer_score
reload_defaults:
    ld hl, default_scores
transfer_score:
    push hl
    ld hl, freeze
    call send_and_wait
    pop hl
    ld de, sound_transfer_packet
    call upload_screen_data
    ld b, 24
    call wait_frames
    ld hl, unmask
    call send_and_wait
play_score:
    ld hl, score_start
    jp send_packet
stop_score:
    ld hl, score_stop
    jp send_packet

INCLUDE "screen_transfer.asm"

sound_transfer_packet:
    db $49
    ds 15, 0
freeze:
    db $B9, 1
    ds 14, 0
unmask:
    db $B9, 0
    ds 14, 0
score_start:
    db $41, $80, $80, $00, $01
    ds 11, 0
score_stop:
    db $41, $80, $80, $00, $80
    ds 11, 0

first_score:
    dw 257, $3000
    ds 257, $A9
    dw 16, $07D0
    ds 16, $04
    dw 0, $0200
    ds $1000 - 285, 0
ASSERT @ - first_score == $1000

PUSHS
SECTION "Additional uploads", ROMX, BANK[1]
malformed_score:
    dw 16, $07D0
    ds 16, $30
    dw 0, $0050                 ; Entry in the IPL/direct page workspace
    ds $1000 - 24, 0
ASSERT @ - malformed_score == $1000
second_score:
    dw 8, $07D0
    ds 8, $18
    dw 8, $07D8
    ds 8, $18
    dw 0, $0200
    ds $1000 - 28, 0
ASSERT @ - second_score == $1000
default_scores:
    dw 16, $07D0
    db $04,$05,$06,$08,$06,$05,$04,$03,$08,$06,$04,$06,$09,$06,$04,$03
    dw 0, $0200
    ds $1000 - 24, 0
ASSERT @ - default_scores == $1000
POPS
