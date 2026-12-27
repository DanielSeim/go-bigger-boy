; SPDX-License-Identifier: GPL-3.0-or-later
; Validate the solo event stream before any key-on. At playback, compute
; the hold flag from the validated successor without publishing its controls.
.org $2230
vendor_single_note_event:
    mov a, $3d
    bne local_single_play_event
    mov a, $42
    cmp a, #$C9
    beq local_single_rest
    cmp a, #$C8
    beq local_single_tie
    mov $AF, #$01
    call vendor_prepare_pitch_slide
    jmp vendor_track
local_single_rest:
    mov $AF, #$00
    jmp vendor_track
local_single_tie:
    mov a, $AF
    beq vendor_bad
    jmp vendor_track
local_single_play_event:
    call vendor_peek_solo_tie
    mov $AD, a
    call vendor_play
    jmp vendor_track

vendor_play_tie:
    call vendor_gate_length
    jmp vendor_wait

.org $1400
vendor_count_timed_event:
    inc $46
    bne local_count_accepted
    inc $71
local_count_accepted:
    jmp vendor_mark_phrase_progress

.org $0E3A
vendor_single_event:
    mov a, $5F
    bne local_single_leading_done
    inc $5F
    mov a, $42
    cmp a, #$C8
    bne local_single_leading_done
    call vendor_convert_leading_tie
local_single_leading_done:
    jmp vendor_single_note_event

.org $0712
vendor_convert_leading_tie:
    ; A tie at the opening of a later pattern consumes a silent slot.
    jmp vendor_convert_wide_leading_tie

.org $0690
vendor_poly_leading_tie:
    ; A tie after a rest inside the pattern still fails validation.
    mov a, $A5
    and a, $9E
    bne vendor_bad
    call vendor_convert_leading_tie
    jmp poly_note_non_tie

.org $11EE
vendor_convert_wide_leading_tie:
    mov a, $AE
    bne local_wide_leading_tie
    mov a, $45
    or a, $B3                 ; Bit 1 is set after the loop budget renews.
    lsr a                     ; The first phrase has only bit 0 set.
    beq local_wide_leading_bad
local_wide_leading_tie:
    mov $42, #$C9
    ret
local_wide_leading_bad:
    jmp vendor_bad
