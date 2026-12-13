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
IF DEF(GBB_EFFECT_WITNESS)
    ld a, b
    and $03
    jp nz, play_effect_number
    ld a, b
    and $80
    jp nz, play_both
    ld a, b
ELIF DEF(GBB_RESIDENT_MUSIC_WITNESS)
    ld a, b
    and $03
    jp nz, play_resident_number
    ld a, b
ENDC
    ld hl, sound_packets
    ld de, 16
.index:
    rra
    jp c, send_packet
    add hl, de
    jr .index

IF DEF(GBB_EFFECT_WITNESS)
DEF effect_index EQU $C102
DEF effect_packet EQU $C110

play_effect_number:
    ld e, a                      ; Right = A, Left = B.
    ld a, [effect_index]
    inc a
    ld [effect_index], a
    ld d, a
    ld hl, effect_packet
    ld a, $41
    ld [hli], a
    bit 0, e
    ld a, $80
    jr z, .set_a
    ld a, d
.set_a
    ld [hli], a
    bit 1, e
    ld a, $80
    jr z, .set_b
    ld a, d
.set_b
    ld [hli], a
    xor a
    ld [hli], a
    ld a, $80
    ld [hli], a
    ld b, 11
    xor a
.clear
    ld [hli], a
    dec b
    jr nz, .clear
    ld hl, effect_packet
    jp send_packet

play_both:
    ld hl, concurrent_effects
    jp send_packet
ENDC

IF DEF(GBB_RESIDENT_MUSIC_WITNESS)
DEF resident_index EQU $C102
DEF resident_packet EQU $C110

play_resident_number:
    bit 0, a                     ; Right selects the next ID, Left repeats it.
    ld a, [resident_index]
    jr z, .selected
    inc a
    ld [resident_index], a
.selected
    ld [resident_packet + 4], a
    ld hl, resident_select
    ld de, resident_packet
    ld bc, 4
    call copy
    xor a
    ld hl, resident_packet + 5
    ld b, 11
.clear
    ld [hli], a
    dec b
    jr nz, .clear
    ld hl, resident_packet
    jp send_packet

resident_select:
    db $41, $80, $80, $00
ENDC

MACRO sound_packet
    db $41, \1, \2, \3, \4
    ds 11, 0
ENDM

sound_packets:
IF DEF(GBB_EFFECT_WITNESS)
    sound_packet $80, $80, $00, $80
    sound_packet $80, $80, $00, $80
    sound_packet $80, $80, $00, $80 ; Up stops both voices.
    sound_packet $00, $00, $00, $80 ; Down retriggers both selected voices.
    sound_packet $31, $01, $00, $80 ; Out-of-range A must reject the entire packet.
    sound_packet $01, $1A, $00, $80 ; Out-of-range B must reject the entire packet.
    sound_packet $80, $80, $00, $80
concurrent_effects:
    sound_packet $30, $19, $00, $80
ELIF DEF(GBB_RESIDENT_MUSIC_WITNESS)
    sound_packet $80, $80, $00, $00 ; Right and Left handled above.
    sound_packet $80, $80, $00, $00
    sound_packet $80, $80, $00, $00 ; Up keeps the current score.
    sound_packet $80, $80, $00, $80 ; Down stops.
    sound_packet $80, $80, $00, $10 ; A requests an out-of-range ID.
    sound_packet $80, $80, $0C, $00 ; B mutes without stopping.
    sound_packet $80, $80, $00, $00 ; Select unmutes without changing score.
    sound_packet $80, $19, $00, $00 ; Start plays an independent effect.
ELSE
    sound_packet $80, $01, $00, $80 ; Sustained B, pitch 0.
    sound_packet $80, $00, $30, $80 ; B retriggers at pitch 3.
    sound_packet $80, $80, $00, $01 ; Stop effects, play a looping score.
    sound_packet $80, $80, $00, $80 ; Stop score and effects.
    sound_packet $04, $80, $02, $80 ; Decaying effect A.
    sound_packet $80, $02, $00, $80 ; Start a different sustained effect.
    sound_packet $80, $00, $0C, $80 ; Fade to mute.
    sound_packet $80, $00, $00, $80 ; Restore level.
ENDC
