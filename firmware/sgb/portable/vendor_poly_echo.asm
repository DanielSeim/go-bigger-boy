; SPDX-License-Identifier: GPL-3.0-or-later
; Pending F8 and F6 commands share the clock but belong to a due voice.
; Per-voice records at $4E10 hold an opcode, duration and two return levels.
.org $0388
vendor_queue_echo_slide:
    call vendor_read
    mov $4B, a
    call vendor_read
    mov x, $9A
    .byte $d5,$13,$4e
    mov a, $4B
    .byte $d5,$12,$4e
    mov a, $49
    beq local_echo_queue_done
    .byte $d5,$11,$4e
    jmp vendor_queue_ordered_echo_slide
vendor_queue_echo_off:
    mov x, $9A
    mov a, #$F6
    .byte $d5,$1b,$4e         ; Last send/disable command for this voice.
local_echo_queue:
    .byte $d5,$10,$4e
    mov a, $AC
    or a, $9E
    mov $AC, a
local_echo_queue_done:
    jmp vendor_track

vendor_key_with_echo:
    mov a, $AC
    and a, $A9
    beq local_key_without_echo
    call vendor_duet_key_pending
vendor_apply_due_echo_motion:
    call vendor_rewind_voices
local_echo_due_voice:
    mov a, $AC
    and a, $A9
    and a, $9E
    beq local_next_echo_voice
    mov a, $4E10+x
    cmp a, #$F6
    beq local_echo_due_off
    ; A fade parsed after this voice's send uses the new return levels.
    call vendor_hold_fade_after_send
    bne local_next_echo_voice
    call vendor_clear_due_echo_motion
    call vendor_apply_echo_slide
    bra local_next_echo_voice
local_echo_due_off:
    call vendor_clear_due_echo_motion
    call vendor_disable_or_defer_echo
local_next_echo_voice:
    call vendor_next_pattern_voice
    bcs local_echo_due_voice
    ret
local_key_without_echo:
    jmp vendor_duet_key_pending

.org $06D4
vendor_clear_echo_queue:
    mov $AC, #$00             ; Voices with a pending echo change.
    mov $B1, #$00             ; Voices with a pending echo send.
    jmp vendor_reset_echo_queue

vendor_echo_off:
    mov a, $96
    bne vendor_queue_echo_off
    call vendor_apply_echo_off
    jmp vendor_track
vendor_apply_echo_off:
    mov $38, #$00
    mov $39, #$00
    mov a, $3d
    beq local_echo_off_done
    mov a, #$00
    .byte $c5,$82,$4f
    jmp vendor_finish_echo_off
local_echo_off_done:
    ret
