; SPDX-License-Identifier: GPL-3.0-or-later
; Run ready events in voice order up to the first ready terminator.
; A following starting note can replace the prepared pitch before KON.
.org $1200                   ; After catalog validation, before pitch helpers.
vendor_execute_boundary_prefix:
    mov a, $A0
    and a, $A9
    .byte $2D                 ; PUSH A: all ready terminators before filtering.
    .byte $48,$FF             ; EOR A,#$FF
    mov $A6, a
    .byte $48,$FF
    .byte $9C                 ; DEC A: (ends - 1) & ~ends gives the lower bits.
    and a, $A6
    and a, $A9
    ; Keep the terminating voice in a separate mask for its own tail.
    mov $A9, a
    beq vendor_boundary_tail
    call vendor_prepare_boundary_due
vendor_boundary_tail:
    call vendor_rewind_voices
vendor_boundary_find_end:
    .byte $AE,$2D             ; POP A / PUSH A
    and a, $9E
    bne vendor_boundary_commit_end
    call vendor_next_pattern_voice
    bcs vendor_boundary_find_end
    .byte $AE
    ret
vendor_boundary_commit_end:
    .byte $AE
    call vendor_load_voice
    mov x, $9A
    jmp vendor_commit_boundary_tail

.org $1550
; $C0 holds carried voices until the returning note/rest. The transient
; $9B KON mask can cross one pattern entry, then clears at the normal KON.
; $C1 suppresses DSP gain writes only while running the departing prefix.
vendor_prepare_boundary_due:
    mov $C1, #$01
    call vendor_duet_prepare_due
    mov $C1, #$00
    ret

vendor_finish_boundary:
    ; A peer can end the pattern while a keyed voice still has an open
    ; gate. Carry it just like a note prepared at the boundary. The DSP
    ; already received the key-offs in $A8, so no release is due here.
    mov a, $A8
    .byte $48,$FF             ; EOR A,#$FF
    and a, $8F
    mov $8F, a                ; Keep tracking the sounding voices for STOP.
    mov a, $9B
    or a, $8F
    mov $C0, a
    ret

vendor_clear_carried_voice:
    mov a, $9E
    .byte $48,$FF
    and a, $C0
    mov $C0, a
    ret

vendor_select_solo_renderer:
    mov a, $96
    beq local_boundary_single
    mov a, $C0
    bne vendor_duet_begin
local_boundary_single:
    mov $96, #$00
    jmp vendor_single_start

vendor_rearm_carried_gate:
    call vendor_clear_carried_voice
    call vendor_gate_length
    mov a, $40
    jmp vendor_prepare_due_gate

.org $0E4C
vendor_complete_pattern_score:
    ; Only an exchange at an actual pattern end can leave a pending KON.
    call vendor_release
    mov a, $9B
    beq local_score_complete
    mov $A8, #$00             ; The release has already cleared DSP KOF.
    call vendor_duet_key_pending
local_score_complete:
    jmp vendor_flush_boundary_echo

.org $1A28
vendor_commit_boundary_tail:
    call vendor_commit_boundary_mixer
    mov a, $9E
    or a, $A9
    mov $A9, a
    mov a, $A2
    and a, $9E
    beq local_boundary_tempo
    call vendor_apply_song_gain
local_boundary_tempo:
    call vendor_apply_due_tempos
    jmp vendor_defer_boundary_echo

.org $0788
vendor_commit_boundary_mixer:
    ; A terminator without E1 keeps the live pan, not its lookahead value.
    call vendor_apply_poly_pan
    jmp vendor_commit_boundary_voice_gain

.org $207D
vendor_save_pending_pan:
    mov a, $A0
    and a, $9E
    bne vendor_mask_terminator_pan
    mov a, $5D
    jmp vendor_store_pending_pan

.org $1343
vendor_mask_terminator_pan:
    ; A positive E2 has no event to start it. Keep an E1 on either side.
    mov a, $5D
    and a, #$05
    beq local_cancel_or_hold_pan
    mov a, #$01
    bra local_store_terminator_pan
local_cancel_or_hold_pan:
    mov a, $5D
    and a, #$80
local_store_terminator_pan:
    jmp vendor_store_pending_pan

.org $1AE8
vendor_defer_boundary_echo:
    ; Only the first due terminator's parsed controls survive the handoff.
    call vendor_commit_global_transpose
    call vendor_apply_due_echo_setup
    jmp vendor_queue_boundary_echo

.org $0FE8
vendor_publish_or_defer_echo:
    mov a, $C1
    beq local_publish_boundary_echo
    mov $C3, #$01             ; Flush after the next pattern publishes KON.
    ret
local_publish_boundary_echo:
    call vendor_request_echo_enable
    jmp vendor_publish_echo_send

vendor_wait_after_boundary_echo:
    call vendor_flush_boundary_echo
vendor_wait_after_echo_parameters:
    call vendor_publish_echo_parameters
    jmp vendor_wait

.org $235C
vendor_key_with_boundary_echo:
    call vendor_duet_key_pending
    call vendor_flush_boundary_echo
    jmp vendor_apply_due_echo

vendor_flush_boundary_echo:
    mov a, $C3
    beq local_boundary_echo_done
    jmp vendor_publish_boundary_echo_action
local_boundary_echo_done:
    ret

.org $28E8
vendor_publish_boundary_echo_action:
    mov $C3, #$00
    cmp a, #$02
    beq local_boundary_returns_muted
    call vendor_request_echo_enable
    jmp vendor_publish_echo_send
local_boundary_returns_muted:
    jmp vendor_mute_boundary_echo
