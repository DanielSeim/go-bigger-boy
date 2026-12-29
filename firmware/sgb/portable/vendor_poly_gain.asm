; SPDX-License-Identifier: GPL-3.0-or-later
; E5 and E6 apply before the next notes' DSP gains are published.
; Queued gain values at $5D2A/$5D2B/$5D2E/$5D2F are indexed
; by the voice's 16-byte DSP register offset.
; With no score tick between commands, keep the last fade and the last
; assignment on either side of it. $4E90+x stores the three presence bits.
.org $22B0
vendor_queue_song_gain:
    call vendor_begin_song_gain_queue
    mov a, $49
    .byte $d5,$2F,$5d
    mov a, $4E90+x
    or a, #$04
    .byte $d5,$90,$4e
    jmp vendor_track
vendor_begin_song_gain_queue:
    mov x, $9A
    mov a, $A2
    and a, $9E
    bne local_song_gain_queued
    mov a, $A2
    or a, $9E
    mov $A2, a
    mov a, #$00
    .byte $d5,$90,$4e
local_song_gain_queued:
    ret
vendor_prepare_gain_and_rewind:
    jmp vendor_prepare_due_gain
vendor_prepare_song_gain:
    call vendor_rewind_voices
local_gain_voice:
    mov a, $A2
    and a, $A9
    and a, $9E
    beq local_gain_next
    call vendor_apply_song_gain
    mov a, $9E
    .byte $48,$ff
    and a, $A2
    mov $A2, a
local_gain_next:
    call vendor_next_pattern_voice
    bcs local_gain_voice
    mov a, $CC
    beq local_song_queue_done
    jmp vendor_publish_held_peers
local_song_queue_done:
    jmp vendor_rewind_voices

.org $2632
vendor_song_volume_slide:
    mov a, $96
    bne local_queue_song_fade
    jmp vendor_solo_song_volume_slide
local_queue_song_fade:
    call vendor_read
    mov $4A, a
    call vendor_begin_song_gain_queue
    mov a, $49
    .byte $d5,$2B,$5d
    mov a, $4A
    .byte $d5,$2A,$5d
    mov a, $4E90+x
    and a, #$04
    beq local_keep_pre_fade_gain
    mov a, $5D2F+x
    .byte $d5,$2E,$5d
    mov a, #$01
    bra local_queue_song_fade_flag
local_keep_pre_fade_gain:
    mov a, $4E90+x
local_queue_song_fade_flag:
    or a, #$02
    .byte $d5,$90,$4e
    jmp vendor_track

vendor_apply_song_gain:
    jmp vendor_apply_queued_song_gain

.org $0350
vendor_tick_song_fade:
    jmp vendor_update_song_fade
vendor_step_song_fade:
    dec $A3
    beq local_song_fade_target
    ; Interpolate between endpoints as weighted integers. The weights
    ; sum to the original duration, so the two products fit 16 bits.
    mov a, $4E01
    .byte $eb,$a3,$cf         ; MOV Y,$A3 / MUL YA
    mov $BE, a
    .byte $dd                 ; MOV A,Y
    mov $BF, a
    mov a, $A4
    .byte $80,$a4,$a3,$fd     ; SETC / SBC A,$A3 / MOV Y,A
    mov a, $4E00
    .byte $cf
    clrc
    adc a, $BE
    .byte $2d,$dd             ; PUSH A / MOV A,Y
    adc a, $BF
    .byte $fd,$ae             ; MOV Y,A / POP A
    mov x, $A4
    .byte $9e                 ; DIV YA,X
    jmp vendor_advance_song_gain
local_song_fade_target:
    mov a, $4E00
    ret

.org $06A0
vendor_republish_sounding_gain:
    call vendor_rewind_after_gain
local_sounding_gain_voice:
    mov a, $9F
    .byte $48,$ff
    and a, $8F
    and a, $9E
    beq local_gain_next_voice
    call vendor_publish_sounding_gain
local_gain_next_voice:
    call vendor_next_pattern_voice
    bcs local_sounding_gain_voice
    ret

vendor_publish_sounding_gain:
    mov a, $2707+x
    mov $33, a
vendor_publish_pan_at_position:
    mov a, $2706+x
    mov $31, a
    mov a, $2708+x
    mov $34, a
    mov a, $2709+x
    mov $36, a
    mov a, $270C+x
    mov $B7, a
    jmp vendor_publish_volume

vendor_publish_held_peers:
    ; Refresh a held peer on the same score tick without retriggering it.
    ; Due notes and continuations publish through their own event path.
    mov a, $C1
    bne local_held_peer_done
    call vendor_rewind_voices
local_held_peer_loop:
    mov a, $A9
    or a, $9F
    .byte $48,$ff
    and a, $8F
    and a, $9E
    beq local_song_onset_next
    call vendor_publish_sounding_gain
local_song_onset_next:
    call vendor_next_pattern_voice
    bcs local_held_peer_loop
local_held_peer_done:
    jmp vendor_rewind_voices

vendor_apply_queued_song_gain:
    mov a, $4E90+x
    and a, #$01
    beq local_apply_song_fade
    mov a, $5D2E+x
    mov $35, a
local_apply_song_fade:
    mov a, $4E90+x
    and a, #$02
    beq local_apply_song_gain_after
    mov a, $5D2B+x
    mov $A3, a                ; Zero length stops a running fade.
    beq local_apply_song_gain_after
    call local_start_poly_gain
    mov a, $4E90+x
    and a, #$04
    beq local_advance_song_gain_onset
    mov a, $5D2F+x
    mov $35, a
local_advance_song_gain_onset:
    call vendor_step_song_fade
    mov $35, a
    mov a, $9E
    mov $CC, a                ; First step needs publishing to held voices.
    mov x, $9A
    ret
local_apply_song_gain_after:
    mov a, $4E90+x
    and a, #$04
    beq local_queued_song_gain_done
    mov a, $5D2F+x
    mov $35, a
local_queued_song_gain_done:
    ret

local_start_poly_gain:
    mov $A4, a
    mov a, $5D2A+x
    .byte $c5,$00,$4e         ; Target gain, outside score and instrument data.
    mov a, $35
    .byte $c5,$01,$4e         ; Gain at the beginning of the fade.
    .byte $c5,$02,$4e         ; Previous interpolated level.
    ret

vendor_advance_song_gain:
    ; Apply each change along the original interpolation to the live
    ; level. Mid-fade E5 changes the live level without changing that
    ; step or the final target.
    mov $BE, a
    .byte $80,$a5,$02,$4e     ; SETC / SBC A,!$4E02
    bcc local_song_gain_decrease
    clrc
    adc a, $35
    bcc local_song_gain_step_done
    mov a, #$FF
    bra local_song_gain_step_done
local_song_gain_decrease:
    clrc
    adc a, $35
    bcs local_song_gain_step_done
    mov a, #$00
local_song_gain_step_done:
    .byte $2d                 ; PUSH A
    mov a, $BE
    .byte $c5,$02,$4e,$ae     ; MOV !$4E02,A / POP A
    ret

.org $2AF1
vendor_update_song_fade:
    call vendor_step_song_fade
    cmp a, $35
    beq local_song_fade_unchanged
    mov $35, a
    jmp vendor_republish_sounding_gain
local_song_fade_unchanged:
    jmp vendor_publish_changed_voice_fades
