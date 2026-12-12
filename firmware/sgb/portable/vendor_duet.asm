; SPDX-License-Identifier: GPL-3.0-or-later
; Two independent timing/parser contexts share the song clock and controls.
; The silent pass validates both streams to their terminators. Live playback
; keeps one parsed successor per voice and only programs a due note.
; Appended at $1B00 to the portable SPC image.
vendor_duet_begin:
    mov $96, #$0C
    mov $9A, #$00             ; Voice register offset
    mov $A0, #$00             ; Voices whose parsed successor is a terminator
    mov $98, #$00             ; Voice 2 gate in score ticks
    mov $A1, #$00             ; Voice 3 gate in score ticks
    mov $A2, #$00             ; Voice 2 duration remaining
    mov $A3, #$00             ; Voice 3 duration remaining
    mov $9B, #$00             ; Pending key-on mask
    mov $A5, #$00             ; Tracks that have parsed a timed event
    mov a, $3d
    beq vendor_duet_parse_first
    mov $A8, #$0C
    mov $f2, #$5c
    mov $f3, #$0C
vendor_duet_parse_first:
    mov a, $24
    mov $20, a
    mov a, $25
    mov $21, a
    mov $30, #$00
    mov $90, #$00
    call vendor_track
    call vendor_duet_store
    mov $9A, #$10
    mov a, $9C
    mov $20, a
    mov a, $9D
    mov $21, a
    mov $30, #$00
    mov $31, #$7F
    mov $33, #$0A
    mov $34, #$7F
    mov $36, #$02
    mov $90, #$00
    call vendor_track
    call vendor_duet_store
    mov a, $3d
    bne vendor_duet_play
    ; Rehearsal has no sound timing or timer reads. Check every event in
    ; each stream, including events that can be clipped by an earlier end.
    mov $9A, #$00
    call vendor_duet_load
vendor_duet_validate_first:
    mov a, $A0
    and a, #$04
    bne vendor_duet_validate_peer
    call vendor_track
    bra vendor_duet_validate_first
vendor_duet_validate_peer:
    mov $9A, #$10
    call vendor_duet_load
vendor_duet_validate_second:
    mov a, $A0
    and a, #$08
    bne vendor_duet_finish
    call vendor_track
    bra vendor_duet_validate_second

vendor_duet_play:
    mov $A9, #$0C
    mov a, $AB
    mov $A2, a
    mov a, $AC
    mov $A3, a
    call vendor_duet_prepare_due
    mov a, $4F
    bne vendor_duet_first_onset
    ; Establish the first phase before publishing KON so the timer can
    ; count while the key-on and next-event preparation use the SPC bus.
    mov $f1, #$85
    mov a, $fd
    mov $4F, #$01
vendor_duet_first_onset:
    call vendor_duet_key_pending
    call vendor_duet_prefetch
vendor_duet_wait:
    call vendor_service
    mov a, $3e
    bne vendor_duet_pulse
    mov a, $fd
    mov $3e, a
vendor_duet_pulse:
    mov a, $3e
    beq vendor_duet_wait
    dec $3e
    mov a, $41
    clrc
    adc a, $32
    mov $41, a
    bcc vendor_duet_pulse
    call vendor_duet_gate
    dec $A2
    dec $A3
    mov a, $A2
    bne vendor_duet_check_peer
    mov a, $A0
    and a, #$04
    bne vendor_duet_end_pattern
    mov a, $AB
    mov $A2, a
    mov a, $A9
    or a, #$04
    mov $A9, a
vendor_duet_check_peer:
    mov a, $A3
    bne vendor_duet_publish
    mov a, $A0
    and a, #$08
    bne vendor_duet_end_pattern
    mov a, $AC
    mov $A3, a
    mov a, $A9
    or a, #$08
    mov $A9, a
vendor_duet_publish:
    call vendor_duet_prepare_due
    call vendor_duet_key_pending
    call vendor_duet_prefetch
    jmp vendor_duet_wait
vendor_duet_end_pattern:
    mov $f2, #$5c
    mov $f3, #$0C
vendor_duet_finish:
    ; Restore the first track's controls for following channel-2 patterns.
    mov $9A, #$00
    call vendor_duet_load
    mov $96, #$00
    jmp vendor_pattern_done

vendor_select_tracks:
    mov $9A, #$00             ; Voice register offset
    mov $9E, #$04             ; Hardware key mask for a single track
    mov a, $9C
    or a, $9D
    beq vendor_single_start
    mov a, $24
    or a, $25
    bne vendor_duet_begin
    mov $9A, #$10
    mov $9E, #$08
    mov a, $9C
    mov $24, a
    mov a, $9D
    mov $25, a
    jmp vendor_single_start

vendor_duet_note:
    mov a, $96
    beq vendor_duet_single
    mov a, $42
    cmp a, #$C8
    bne vendor_duet_non_tie
    jmp vendor_bad            ; Paired tie timing needs its own qualification.
vendor_duet_non_tie:
    call vendor_duet_mask
    or a, $A5
    mov $A5, a
    mov a, $30
    mov x, $9A
    cmp x, #$00
    bne vendor_duet_peer_duration
    mov $AB, a
    ret
vendor_duet_peer_duration:
    mov $AC, a
    ret
vendor_duet_rest:
    mov a, $9A
    bne vendor_duet_peer_rest
    mov $98, #$00
    bra vendor_duet_release_rest
vendor_duet_peer_rest:
    mov $A1, #$00
vendor_duet_release_rest:
    call vendor_duet_mask
    or a, $A8
    mov $A8, a
    mov $f2, #$5c
    mov $f3, a
    ret

vendor_duet_prepare_due:
    mov a, $A9
    and a, #$04
    beq vendor_duet_prepare_peer
    mov $9A, #$00
    call vendor_duet_load
    call vendor_duet_prepare_event
vendor_duet_prepare_peer:
    mov a, $A9
    and a, #$08
    beq vendor_duet_prepared
    mov $9A, #$10
    call vendor_duet_load
    call vendor_duet_prepare_event
vendor_duet_prepared:
    ret

vendor_duet_prepare_event:
    mov a, $42
    cmp a, #$c9
    beq vendor_duet_rest
    jmp vendor_play

vendor_duet_prefetch:
    mov a, $A9
    and a, #$04
    beq vendor_duet_prefetch_peer
    mov $9A, #$00
    call vendor_duet_load
    call vendor_track
    call vendor_duet_store
vendor_duet_prefetch_peer:
    mov a, $A9
    and a, #$08
    beq vendor_duet_prefetched
    mov $9A, #$10
    call vendor_duet_load
    call vendor_track
    call vendor_duet_store
vendor_duet_prefetched:
    mov $A9, #$00
    ret

; The current lookahead profile admits ordinary track-local setup and finite
; calls. Tempo, global volume and echo commands can also occur in the initial
; setup, but later paired events need independently scheduled shared controls.
vendor_duet_shared_control:
    mov a, $96
    beq vendor_duet_control_ready
    mov a, $9A
    beq vendor_duet_control_first
    mov a, $A5
    and a, #$08
    bra vendor_duet_control_check
vendor_duet_control_first:
    mov a, $A5
    and a, #$04
vendor_duet_control_check:
    bne vendor_bad
vendor_duet_control_ready:
    ret

vendor_duet_track_end:
    call vendor_duet_mask
    mov $A6, a
    and a, $A5
    ; A populated track requires at least one event.
    beq vendor_bad
    mov a, $A6
    or a, $A0
    mov $A0, a
    ret

vendor_duet_mask:
    mov a, $9A
    beq vendor_duet_mask_first
    mov a, #$08
    ret
vendor_duet_mask_first:
    mov a, #$04
    ret
vendor_duet_single:
    jmp vendor_single_event

vendor_duet_keyon:
    mov a, $96
    beq vendor_single_keyon
    mov a, $9A
    bne vendor_duet_peer_ready
    mov a, $40
    mov $98, a
    mov a, $9B
    or a, #$04
    mov $9B, a
    ret
vendor_duet_peer_ready:
    mov a, $40
    mov $A1, a
    mov a, $9B
    or a, #$08
    mov $9B, a
    ret
vendor_single_keyon:
    mov $f2, #$5c
    mov $f3, #$00
    mov $f2, #$4c
    mov a, $9E
    mov $f3, a
    call vendor_count_note
    jmp vendor_wait

vendor_echo_mask:
    mov $37, a
    mov a, $96
    or a, $9E
    and a, $37
    ret

vendor_duet_key_pending:
    mov a, $9B
    beq vendor_duet_key_ready
    .byte $48, $FF            ; EOR A,#$FF
    and a, $A8
    mov $A8, a
    mov $f2, #$5c
    mov $f3, a
    mov $f2, #$4c
    mov a, $9B
    mov $f3, a
    call vendor_count_note
    mov a, $9B
    cmp a, #$0C
    bne vendor_duet_key_ready
    call vendor_count_note
vendor_duet_key_ready:
    mov $9B, #$00
    ret

vendor_count_note:
    inc $d7
    mov a, $d7
    bne vendor_note_counted
    inc $d8
vendor_note_counted:
    ret

vendor_duet_gate:
    mov $99, #$00
    mov a, $98
    beq vendor_duet_peer_gate
    dec $98
    bne vendor_duet_peer_gate
    mov $99, #$04
vendor_duet_peer_gate:
    mov a, $A1
    beq vendor_duet_gate_ready
    dec $A1
    bne vendor_duet_gate_ready
    mov a, $99
    or a, #$08
    mov $99, a
vendor_duet_gate_ready:
    mov a, $99
    beq vendor_duet_gate_done
    or a, $A8
    mov $A8, a
    mov $f2, #$5c
    mov $f3, a
vendor_duet_gate_done:
    ret

vendor_select_voice:
    clrc
    adc a, $9A
    mov $f2, a
    ret

; Per-voice parser cursors, timing, instrument, pan, volume and call state.
; Two 16-byte context slots at $B0 and $C0. Song volume, tempo and echo
; controls remain shared. $9A also selects the corresponding DSP voice.
vendor_duet_store:
    mov x, $9A
    mov a, $20
    mov $b0+x, a
    mov a, $21
    mov $b1+x, a
    mov a, $30
    mov $b2+x, a
    mov a, $31
    mov $b3+x, a
    mov a, $33
    mov $b4+x, a
    mov a, $34
    mov $b5+x, a
    mov a, $36
    mov $b6+x, a
    mov a, $42
    mov $b7+x, a
    mov a, $90
    mov $b8+x, a
    mov a, $91
    mov $b9+x, a
    mov a, $92
    mov $ba+x, a
    mov a, $93
    mov $bb+x, a
    mov a, $94
    mov $bc+x, a
    ret

vendor_duet_load:
    mov x, $9A
    mov a, $b0+x
    mov $20, a
    mov a, $b1+x
    mov $21, a
    mov a, $b2+x
    mov $30, a
    mov a, $b3+x
    mov $31, a
    mov a, $b4+x
    mov $33, a
    mov a, $b5+x
    mov $34, a
    mov a, $b6+x
    mov $36, a
    mov a, $b7+x
    mov $42, a
    mov a, $b8+x
    mov $90, a
    mov a, $b9+x
    mov $91, a
    mov a, $ba+x
    mov $92, a
    mov a, $bb+x
    mov $93, a
    mov a, $bc+x
    mov $94, a
    ret
