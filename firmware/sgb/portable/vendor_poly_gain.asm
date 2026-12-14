; SPDX-License-Identifier: GPL-3.0-or-later
; Song-wide E5 applies before the next notes' DSP gains are published.
.org $22B0
vendor_queue_song_gain:
    mov x, $9A
    mov a, $49
    .byte $d5,$8a,$05
    mov a, #$00
    .byte $d5,$8b,$05
local_mark_song_gain:
    mov a, $A2
    or a, $9E
    mov $A2, a
    jmp vendor_track
vendor_prepare_gain_and_rewind:
    mov a, $A2
    and a, $A9
    beq local_song_gain_done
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
local_song_gain_done:
    jmp vendor_rewind_voices

.org $2632
vendor_song_volume_slide:
    mov a, $96
    bne local_queue_song_fade
    jmp vendor_solo_song_volume_slide
vendor_apply_song_gain:
    mov a, $058B+x
    bne local_start_poly_gain
    mov $A3, #$00
    mov a, $058A+x
    mov $35, a
    ret
local_queue_song_fade:
    call vendor_read
    mov $4A, a
    mov a, $49
    beq local_skip_song_fade
    mov x, $9A
    .byte $d5,$8b,$05
    mov a, $4A
    .byte $d5,$8a,$05
    jmp local_mark_song_gain
local_skip_song_fade:
    jmp vendor_track
local_start_poly_gain:
    mov a, $058B+x
    mov $A3, a
    mov $A4, a
    mov a, $058A+x
    .byte $c5,$00,$4e         ; Target gain, outside score and instrument data.
    mov a, $35
    .byte $c5,$01,$4e         ; Gain at the beginning of the fade.
    ret

.org $0350
vendor_tick_song_fade:
    ; The caller checks the countdown before entering.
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
    bra local_song_fade_update
local_song_fade_target:
    mov a, $4E00
local_song_fade_update:
    cmp a, $35
    beq local_song_fade_unchanged
    mov $35, a
    jmp vendor_republish_sounding_gain
local_song_fade_unchanged:
    jmp vendor_publish_changed_voice_fades

.org $06A0
vendor_republish_sounding_gain:
    call vendor_rewind_after_gain
local_sounding_gain_voice:
    mov a, $A8
    or a, $9F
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
    mov a, $2706+x
    mov $31, a
    mov a, $2708+x
    mov $34, a
    mov a, $2709+x
    mov $36, a
    mov a, $270C+x
    mov $B7, a
    jmp vendor_publish_volume
