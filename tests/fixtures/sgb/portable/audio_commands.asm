; SPDX-License-Identifier: GPL-3.0-or-later
; A rising button edge sends one SOUND packet. The GB APU stays silent.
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
    ld hl, sound_packets
    ld de, 16
.index:
    rra
    jp c, send_packet
    add hl, de
    jr .index

MACRO sound_packet
    db $41, \1, \2, \3, \4
    ds 11, 0
ENDM

sound_packets:
    sound_packet $80, $01, $00, $80 ; Sustained B, pitch 0.
    sound_packet $80, $00, $30, $80 ; B retriggers at pitch 3.
    sound_packet $80, $80, $00, $01 ; Stop effects, play a looping score.
    sound_packet $80, $80, $00, $80 ; Stop score and effects.
    sound_packet $04, $80, $02, $80 ; Decaying effect A.
    sound_packet $80, $02, $00, $80 ; Start a different sustained effect.
    sound_packet $80, $00, $0C, $80 ; Fade to mute.
    sound_packet $80, $00, $00, $80 ; Restore level.
