; SPDX-License-Identifier: GPL-3.0-or-later
; Silent validation builds a gate mask by timed event index. This handles
; ties reached through the same bounded call/return paths as ordinary notes.
; The concurrent renderer has separate cursors and does not use this table.
; At most 128 events occupy $5D00–$5D7F below the sample storage.
.org $2230
vendor_single_event:
    mov x, $AE
    inc $AE
    mov a, $3d
    bne vendor_single_play_event
    mov a, #$00
    .byte $d5,$00,$5d          ; MOV !$5D00+X,A
    mov a, $42
    cmp a, #$C9
    beq vendor_single_rest
    cmp a, #$C8
    beq vendor_single_tie
    mov $AF, #$01
    call vendor_prepare_pitch_slide
    jmp vendor_track
vendor_single_rest:
    mov $AF, #$00
    jmp vendor_track
vendor_single_tie:
    mov a, $AF
    beq vendor_bad
    .byte $1d                 ; DEC X
    mov a, #$01
    .byte $d5,$00,$5d          ; MOV !$5D00+X,A
    jmp vendor_track
vendor_single_play_event:
    mov a, $5D00+x
    mov $AD, a
    call vendor_play
    jmp vendor_track

vendor_play_tie:
    ; A tie updates duration and release timing without touching KON,
    ; the decoder, pitch, instrument, or voice envelope registers.
    call vendor_gate_length
    jmp vendor_wait
