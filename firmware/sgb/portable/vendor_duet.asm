; SPDX-License-Identifier: GPL-3.0-or-later
; The measured first-ending-track case uses one note or rest on each of
; voices 2 and 3. Parse both tracks before arming KON. Unsupported shapes
; reject during validation, before either voice sounds.
; Appended at $1B00 to the portable SPC image.
vendor_duet_begin:
    mov $96, #$0C
    mov $97, #$00             ; First track duration
    mov $98, #$00             ; First track gate in score ticks
    mov $9A, #$00             ; Voice register offset
    mov $9B, #$00             ; Notes ready to start
    jmp vendor_single_start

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
    mov a, $9A
    bne vendor_duet_play_note
    mov a, $30
    mov $97, a
vendor_duet_play_note:
    mov $40, #$00
    mov a, $3d
    beq vendor_duet_verify_end
    mov a, $42
    cmp a, #$c9
    beq vendor_duet_verify_end
    call vendor_play
vendor_duet_verify_end:
    call vendor_read
    bne vendor_bad
    mov a, $9A
    beq vendor_duet_load_peer
    mov a, $3d
    beq vendor_duet_done
    call vendor_duet_start_both
vendor_duet_done:
    mov a, $3d
    beq vendor_duet_reset
    mov $f2, #$5c
    mov $f3, #$0C
    ; Keep KOF asserted while preparing the following pattern. The next
    ; combined KON clears it, and natural completion releases both voices.
vendor_duet_reset:
    mov $96, #$00
    mov $9A, #$00
    jmp vendor_pattern_done
vendor_duet_load_peer:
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
    jmp vendor_track
vendor_duet_single:
    mov a, $3d
    beq vendor_track
    call vendor_play
    jmp vendor_track

vendor_duet_keyon:
    mov a, $96
    beq vendor_single_keyon
    mov a, $9A
    bne vendor_duet_peer_ready
    mov a, $40
    mov $98, a
    mov $9B, #$04
    ret
vendor_duet_peer_ready:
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

vendor_duet_start_both:
    mov a, $4F
    bne vendor_duet_timer_ready
    mov $f1, #$85
    mov a, $fd
    mov $4F, #$01
vendor_duet_timer_ready:
    mov a, $30
    cmp a, $97
    bcc vendor_duet_duration_ready
    mov a, $97
vendor_duet_duration_ready:
    mov $3f, a
    mov $74, #$00
    mov $75, #$00
    mov $76, #$00
    mov $f2, #$5c
    mov a, $9B
    beq vendor_wait
    .byte $48, $0C            ; EOR A,#$0C
    mov $f3, a                ; Retain release for a voice that has a rest.
    mov $f2, #$4c
    mov a, $9B
    mov $f3, a
    call vendor_count_note
    mov a, $9B
    cmp a, #$0C
    bne vendor_duet_wait
    call vendor_count_note
vendor_duet_wait:
    jmp vendor_wait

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
    mov a, $40
    beq vendor_duet_gate_ready
    dec $40
    bne vendor_duet_gate_ready
    mov a, $99
    or a, #$08
    mov $99, a
vendor_duet_gate_ready:
    mov a, $99
    beq vendor_duet_gate_done
    mov $f2, #$5c
    mov $f3, a
    call vendor_gate_clear
vendor_duet_gate_done:
    ret

vendor_select_voice:
    clrc
    adc a, $9A
    mov $f2, a
    ret
