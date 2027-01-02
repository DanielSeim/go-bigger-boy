; SPDX-License-Identifier: GPL-3.0-or-later
; Tempo and song gain use offsets 8–15 of each $0100+voice*16
; tremolo record. No score ticks elapse between commands on one pending event. Keep the
; final fade, the last tempo set before it, and the last set after it.
; $0108/$0109 hold target/duration. With duration zero, target 0 means no
; fade command and target 1 means cancel. $010C/$010D hold the two sets.
; Per-voice masks at $CE/$CF mark present assignments before/after a fade.
.org $1440
vendor_prepare_poly_startup:
    bbs0 $4F, local_prepare_poly_configured
    ; A supplied catalog rearms the clock before preparing the voices.
    ; Keep the already running timer for a resident pair with a rest
    ; or silent tie. For either path, bit 3 marks a phase-only batch.
    ; Other resident chords keep the late arm and bit 2 phase credit.
    mov a, $0512
    bne local_arm_phase_timer
    mov a, $AA
    cmp a, #$02
    bne local_prepare_resident_timer
    mov a, $AB
    cmp a, $96
    beq local_prepare_resident_timer
    mov $4F, #$09
local_prepare_poly_configured:
    jmp vendor_duet_prepare_due
local_prepare_resident_timer:
    jmp vendor_arm_resident_pair
local_arm_phase_timer:
    jmp vendor_arm_catalog_timer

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
    call vendor_begin_tempo_queue
    call vendor_move_queued_tempo
local_store_tempo_fade:
    mov a, $49
    beq local_cancel_tempo
    mov a, $4A
    bra local_store_tempo_target
local_cancel_tempo:
    mov a, #$01
local_store_tempo_target:
    .byte $d5,$08,$01
    mov a, $49
    .byte $d5,$09,$01
    jmp vendor_track

vendor_apply_pending_tempo:
    call vendor_set_tempo_before_fade
    mov a, $0109+x
    bne local_start_fade
    mov a, $0108+x
    beq local_tempo_after_fade
    mov $6D, #$00
    bra local_tempo_after_fade
local_start_fade:
    mov $6D, a
    mov a, $0108+x
    mov $6E, a
    call vendor_start_tempo_fade
    mov x, $9A
local_tempo_after_fade:
    jmp vendor_set_tempo_after_fade

.org $07D8
vendor_queue_tempo:
    mov a, $96
    bne local_queue_tempo_change
    mov a, $49
    jmp vendor_set_solo_tempo
local_queue_tempo_change:
    call vendor_begin_tempo_queue
    mov a, $CF
    or a, $9E
    mov $CF, a
    mov a, $49
    .byte $d5,$0D,$01
    jmp vendor_track

.org $248D
vendor_clear_pattern_modulation:
    mov $5B, #$00             ; Voices with a sounding vibrato envelope.
    mov $A1, #$00             ; Voices with a pending tempo change.
    mov $A2, #$00             ; Voices with a pending song gain change.
    jmp vendor_clear_mixer_queue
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
    call vendor_commit_opening_phase
    jmp vendor_key_with_boundary_echo

.org $23C5
vendor_begin_tempo_queue:
    mov x, $9A
    mov a, $A1
    and a, $9E
    bne local_tempo_queue_ready
    mov a, $A1
    or a, $9E
    mov $A1, a
    mov a, #$00
    .byte $d5,$08,$01,$d5,$09,$01
    mov a, $9E
    .byte $48,$ff
    jmp vendor_clear_tempo_presence
local_tempo_queue_ready:
    ret

; TEMPO_HELPERS
.org $24B5
vendor_set_tempo_before_fade:
    mov a, $010C+x
    mov $4B, a
    mov a, $CE
    jmp vendor_set_present_tempo

.org $2374
vendor_set_tempo_after_fade:
    mov a, $010D+x
    mov $4B, a
    mov a, $CF
    jmp vendor_set_present_tempo

.org $0434
vendor_set_present_tempo:
    and a, $9E
    beq local_tempo_absent
    mov a, $4B
    jmp vendor_set_tempo
local_tempo_absent:
    ret

.org $15F6
vendor_clear_tempo_presence:
    ; A holds the inverted current voice bit.
    mov $4B, a
    .byte $29,$4b,$ce,$29,$4b,$cf ; AND $CE,$4B / AND $CF,$4B
    ret

.org $20F6
vendor_move_queued_tempo:
    mov a, $CF
    and a, $9E
    bne local_tempo_move
    ret
local_tempo_move:
    jmp vendor_fold_tempo_assignment

.org $1615
vendor_clear_tempo_after:
    mov a, $CF
    .byte $44,$9e
    mov $CF, a
    ret

.org $07F2
vendor_fold_tempo_assignment:
    .byte $09,$9e,$ce         ; OR $CE,$9E
    mov a, $010D+x
    .byte $d5,$0C,$01
    jmp vendor_clear_tempo_after

; RESIDENT_PAIR_START
vendor_arm_resident_pair:
    call vendor_duet_prepare_due
    mov $4F, #$05
    jmp vendor_rearm_poly_clock
local_enable_poly_timer:
    mov $F1, #$85
    mov a, $FD
    ret

; RESIDENT_PAIR_PHASE
vendor_commit_opening_phase:
    bbc2 $4F, local_opening_phase_ready
    .byte $52,$4F            ; CLR1 $4F.2: credit the first resident pair only.
    ; Reproduce the fraction left by the observed three-count resident
    ; opening batch. The late arm leaves whole duration ticks pending.
    mov a, #$03
    .byte $EB,$32,$CF         ; MOV Y,$32 / MUL YA.
    mov $41, a
local_opening_phase_ready:

; Due echo setup follows this routine in the extension.
