; SPDX-License-Identifier: GPL-3.0-or-later
; Per-voice envelope settings survive patterns and silent validation.
; The current bounds support applying the envelope to a solo note.
; The envelope settings live in the first four bytes of each 16-byte
; record at $0580, outside parser and upload metadata.
.org $0748
vendor_pitch_envelope:
    mov a, $96
    bne vendor_bad
    mov x, $9A
    mov a, $48
    .byte $d5,$80,$05
    mov a, $49
    .byte $d5,$81,$05
    call vendor_read
    mov x, $9A
    .byte $d5,$82,$05
    call vendor_read
    mov x, $9A
    .byte $d5,$83,$05
    mov $5E, #$01
    jmp vendor_track

vendor_pitch_envelope_off:
    mov x, $9A
    mov a, #$00
    .byte $d5,$80,$05
    jmp vendor_track

vendor_reset_pitch_envelopes:
    .byte $cd,$00             ; MOV X,#0
local_clear_envelope:
    mov a, #$00
    .byte $d5,$80,$05
    .byte $d5,$84,$05         ; Clear each voice's inherited vibrato fade.
    mov a, x
    clrc
    adc a, #$10
    .byte $5d
    cmp x, #$80
    bne local_clear_envelope
    ret

.org $208F
vendor_prepare_pitch_envelope:
    mov a, $3d
    beq local_pitch_envelope_done
    mov x, $9A
    mov a, $0580+x
    beq local_pitch_envelope_done
    mov $1B, a
    mov a, $0582+x
    beq local_pitch_envelope_done
    mov $15, a
    mov a, $0581+x
    mov $14, a
    ; Clamp signed semitone shifts within the pitched-note opcodes.
    call vendor_envelope_offset
    bpl local_envelope_positive
    clrc
    adc a, $42
    bpl local_envelope_low
    bra local_envelope_target
local_envelope_positive:
    clrc
    adc a, $42
    bcs local_envelope_high
    cmp a, #$C8
    bcc local_envelope_target
local_envelope_high:
    mov a, #$C7
    bra local_envelope_target
local_envelope_low:
    mov a, #$80
local_envelope_target:
    mov $16, a
    mov a, $1B
    cmp a, #$F2
    beq local_envelope_from
    jmp vendor_play_pitch_slide
local_envelope_from:
    call vendor_play_pitch_slide
    ; Reverse the prepared trajectory. The new start is audible at KON.
    .byte $fa,$17,$60,$fa,$18,$61
    .byte $fa,$19,$17,$fa,$1A,$18
    .byte $fa,$60,$19,$fa,$61,$1A
    .byte $fa,$17,$60,$fa,$18,$61
    mov a, $1D
    .byte $48,$01
    mov $1D, a
    call vendor_begin_vibrato
    jmp vendor_write_slide_pitch
local_pitch_envelope_done:
    ret

.org $1600
vendor_envelope_offset:
    mov a, $0583+x
    .byte $2d                 ; PUSH A
    mov a, $1B
    cmp a, #$F2
    beq local_negate_envelope
    .byte $ae                 ; POP A
    or a, #$00                ; Restore flags to the signed offset.
    ret
local_negate_envelope:
    .byte $ae,$48,$FF
    clrc
    adc a, #$01
    ret
