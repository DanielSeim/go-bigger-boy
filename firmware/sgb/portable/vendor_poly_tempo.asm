; SPDX-License-Identifier: GPL-3.0-or-later
; Stored with the pending pattern event. $0588 and $0589 are the target
; and duration. Zero duration with a zero target cancels a fade in place.
; An immediate tempo write replaces the accumulator and keeps the fade.
.org $1494
vendor_tempo_fade_dispatch:
    mov $4A, a
    mov a, $96
    bne local_queue_tempo_fade
    mov a, $49
    mov $6D, a
    beq local_tempo_done
    mov a, $4A
    mov $6E, a
    call vendor_start_tempo_fade
local_tempo_done:
    jmp vendor_track
local_queue_tempo_fade:
    mov x, $9A
    mov a, $49
    beq local_store_tempo_target
    mov a, $4A
local_store_tempo_target:
    .byte $d5,$88,$05
    mov a, $49
    .byte $d5,$89,$05
    bra local_tempo_queued

vendor_queue_tempo:
    mov a, $49
    beq vendor_bad
    mov a, $96
    bne local_queue_tempo_change
    mov a, $49
    jmp vendor_set_solo_tempo
local_queue_tempo_change:
    mov x, $9A
    mov a, $49
    .byte $d5,$88,$05
    mov a, #$00
    .byte $d5,$89,$05
local_tempo_queued:
    call vendor_mark_tempo_pending
    jmp vendor_track
vendor_apply_pending_tempo:
    mov a, $0589+x
    bne local_start_fade
    mov a, $0588+x
    bne local_set_pending_tempo
    mov $6D, #$00
    ret
local_start_fade:
    mov $6D, a
    mov a, $0588+x
    mov $6E, a
    call vendor_start_tempo_fade
    mov x, $9A
    ret
local_set_pending_tempo:
    jmp vendor_set_tempo

.org $248D
vendor_clear_pattern_modulation:
    mov $5B, #$00             ; Voices with a sounding vibrato envelope.
    mov $A1, #$00             ; Voices with a pending tempo change.
    mov $A2, #$00             ; Voices with a pending song gain change.
    jmp vendor_clear_echo_queue
vendor_reset_pending_controls:
    .byte $d5,$49,$05         ; No sounding vibrato until the first note.
    ret
vendor_mark_tempo_pending:
    mov a, $A1
    or a, $9E
    mov $A1, a
    ret
vendor_apply_due_tempos:
    call vendor_rewind_voices
local_due_tempo_voice:
    mov a, $A1
    and a, $9E
    and a, $A9
    beq local_next_tempo_voice
    mov a, $9E
    .byte $48,$ff
    and a, $A1
    mov $A1, a
    call vendor_apply_pending_tempo
local_next_tempo_voice:
    call vendor_next_pattern_voice
    bcs local_due_tempo_voice
    ret

.org $229B
vendor_key_with_tempo:
    mov a, $A1
    beq local_tempo_ready_to_key
    call vendor_apply_due_tempos
local_tempo_ready_to_key:
    call vendor_apply_due_echo_setup
    jmp vendor_key_with_boundary_echo
