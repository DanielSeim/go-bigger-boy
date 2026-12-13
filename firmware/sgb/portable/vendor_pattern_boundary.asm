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
    mov $f2, #$5c
    mov a, $C0
    .byte $48,$FF             ; EOR A,#$FF
    and a, $8F
    mov $f3, a                ; Release departing voices, excluding held ones.
    mov a, $8F
    and a, $C0
    mov $8F, a
    mov a, $9B
    or a, $C0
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

.org $0E48
vendor_complete_pattern_score:
    ; Only an exchange at an actual pattern end can leave a pending KON.
    call vendor_release
    mov a, $9B
    beq local_score_complete
    mov $A8, #$00             ; The release has already cleared DSP KOF.
    jmp vendor_duet_key_pending
local_score_complete:
    ret

.org $1A28
vendor_commit_boundary_tail:
    call vendor_remember_voice_settings
    mov a, $9E
    or a, $A9
    mov $A9, a
    mov a, $A2
    and a, $9E
    beq local_boundary_tempo
    call vendor_apply_song_gain
local_boundary_tempo:
    call vendor_apply_due_tempos
    ; Publish the departing pattern's sends before its pending queues are
    ; reset. The next pattern's entries may replace these at its onset.
    jmp vendor_apply_due_echo_send
