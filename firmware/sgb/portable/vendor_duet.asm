; SPDX-License-Identifier: GPL-3.0-or-later
; The portable scheduler stores one parser context and one timed lookahead
; event per DSP voice. Sixteen-byte slots are indexed by the DSP voice
; register offset. Duration and gate countdowns use the shared score clock.
; Voice record at $2680: cursor lo/hi, duration, articulation, pan, gain,
; instrument, event, call count/target/return, duration left, gate left, mask.

vendor_duet_begin:
    call vendor_clear_pattern_modulation
    .byte $fa,$95,$A7         ; Save the global transpose before priming the voices.
    mov $A0, #$00             ; Parsed track terminators
    mov $A5, #$00             ; Tracks with at least one event
    mov $A8, #$00             ; Latched key-off mask for the current pattern
    mov $A9, #$00             ; Due voices
    mov $AB, #$00             ; Tracks with a note available to tie
    call vendor_prime_poly_clock
    .byte $d8,$C2             ; First active slot offset for timed ticks.
local_load_first_events:
    call vendor_prepare_voice
    mov a, $A0
    and a, $9E
    bne vendor_bad
    call vendor_store_voice
    mov a, $30
    .byte $d5,$8d,$26         ; MOV !$268D+X,A
    mov a, #$00
    .byte $d5,$8e,$26         ; MOV !$268E+X,A
    call vendor_next_pattern_voice
    bcs local_load_first_events
    .byte $fa,$A7,$95
    bbs0 $3d, local_duet_play

    ; Parse each complete track before playback, even tails which will be
    ; clipped when another track ends the pattern.
    call vendor_rewind_voices
poly_validate_voice:
    call vendor_load_voice
    mov a, $9D
    mov $95, a
vendor_validate_events:
    mov a, $A0
    and a, $9E
    bne poly_valid_voice
    call vendor_track
    bra vendor_validate_events
poly_valid_voice:
    mov x, $9A
    call vendor_remember_voice_settings
    call vendor_next_pattern_voice
    bcs poly_validate_voice
    jmp vendor_finish_poly_pattern

local_duet_play:
    mov a, $96
    mov $A9, a
    call vendor_prepare_poly_startup
    call vendor_key_with_tempo
poly_clock_wait:
    ; Finish elapsed mixer work before reading the score clock, and
    ; accept host commands before committing any of the sampled ticks.
    call vendor_effect_clock
    mov a, $FD
    call vendor_sample_poly_clock
    call vendor_service_ports
poly_clock_pulse:
    mov a, $3e
    beq poly_clock_wait
    dec $3e
    call vendor_poly_volume_pulse
poly_clock_tempo:
    mov a, $41
    clrc
    adc a, $32
    mov $41, a
    bcc poly_clock_modulate
    mov a, $5B
    .byte $05,$87,$4f         ; OR A,!$4F87
    beq poly_clock_advance
    mov $5A, #$01
    call vendor_poly_pitch_now
poly_clock_advance:
    call vendor_tick_poly_tremolo
    mov a, $6D
    beq poly_steady_tempo
    call vendor_tempo_fade_tick
poly_steady_tempo:
    mov a, $10
    beq poly_steady_echo
    call vendor_echo_slide_tick
poly_steady_echo:
    ; Only inspect the due mask when it identifies ready events.
    call vendor_prefetch_on_due_edge
    bcc poly_clock_pulse
    mov a, $A9
    beq poly_clock_pulse
    and a, $A0
    bne poly_clock_end_pattern
    call vendor_duet_prepare_due
    call vendor_key_with_tempo
    bra poly_clock_wait
poly_clock_modulate:
    mov a, $5B
    .byte $05,$87,$4f
    beq poly_clock_pulse
    mov $5A, #$00
    call vendor_poly_pitch_now
    bra poly_clock_pulse

poly_clock_end_pattern:
    call vendor_execute_boundary_prefix
    call vendor_finish_boundary
vendor_finish_poly_pattern:
    ; The phrase dispatcher loads its own cursor from $22:$23.
    ; No departing voice parser state is needed after the boundary.
    call vendor_rewind_voices
    mov $5C, #$00             ; Keep the committed pan and end the fade.
    mov $96, #$00
    jmp vendor_pattern_done

vendor_tick_ready_mix:
    ; A ready terminator retires the pattern before its old voice ramps
    ; take this step. The song fade can continue into the following pattern.
    mov a, $A0
    and a, $A9
    bne local_tick_song_fade
vendor_tick_live_mix:
    mov a, $4F86
    beq local_tick_song_fade
    call vendor_tick_voice_fades
local_tick_song_fade:
    mov a, $A3
    beq local_mix_tick_done
    jmp vendor_tick_song_fade
local_mix_tick_done:
    ret

vendor_duet_note:
    mov a, $96
    beq poly_note_single
    mov a, $42
    cmp a, #$C8
    bne poly_note_non_tie
    mov a, $AB
    and a, $9E
    beq vendor_poly_leading_tie
    jmp vendor_prefetch_poly_slide
poly_note_non_tie:
    mov a, $9E
    or a, $A5
    mov $A5, a
    mov a, $42
    cmp a, #$C9
    beq poly_forget_note
    mov a, $9E
    or a, $AB
    mov $AB, a
    jmp vendor_prefetch_poly_slide
poly_forget_note:
    mov a, $9E
    .byte $48,$FF             ; EOR A,#$FF
    and a, $AB
    mov $AB, a
    jmp vendor_prefetch_poly_slide
poly_note_single:
    jmp vendor_single_event

vendor_duet_track_end:
    mov a, $9E
    and a, $A5
    beq vendor_bad
    mov a, $9E
    or a, $A0
    mov $A0, a
    ret

vendor_duet_prepare_due:
    call vendor_prepare_gain_and_rewind
vendor_prepare_due_voice:
    mov a, $9E
    and a, $A9
    beq poly_prepare_due_next
    call vendor_load_voice
    mov x, $9A
    mov a, $BA
    bne poly_prepare_due_pan
vendor_prepare_due_settings:
    call vendor_prepare_due_percussion
    mov x, $9A
    mov a, $AF                ; Voices whose live gain may differ from lookahead.
    and a, $9E
    beq local_voice_gain_idle
    call vendor_apply_voice_gain
local_voice_gain_idle:
    call vendor_remember_voice_settings
    call vendor_commit_global_transpose
    mov a, $9E
    and a, $9F
    bne poly_prepare_due_next
    mov a, $42
    cmp a, #$C9
    beq poly_due_rest
    cmp a, #$C8
    beq poly_due_tie
    mov a, $5C
    and a, $9E
    mov $BB, a                ; Read the live fraction when this voice is fading.
    call vendor_play
    bra poly_prepare_due_next
poly_due_tie:
    ; End a pending pitch envelope before rearming the carried gate.
    call vendor_prepare_poly_tie
    mov a, $40
    bra vendor_prepare_due_gate
poly_due_rest:
    call vendor_publish_gain_then_carried
    and a, $9E
    bne vendor_rearm_carried_gate
    mov x, $9A
    mov a, #$00
    .byte $d5,$49,$05
    mov a, $9E
    or a, $A8
    mov $A8, a
    mov $f2, #$5c
    mov $f3, a
    mov a, #$00
vendor_prepare_due_gate:
    mov x, $9A
    .byte $d5,$8e,$26         ; MOV !$268E+X,A
poly_prepare_due_next:
    call vendor_service_due_voice
    bcs poly_prepare_due_continue
    ret
poly_prepare_due_continue:
    jmp vendor_prepare_due_voice
poly_prepare_due_pan:
    call vendor_apply_poly_pan
    bra vendor_prepare_due_settings

vendor_duet_prefetch:
    ; Between key-on and the next score carry, $A9 still holds the
    ; voices that need a successor. The caller has checked it is nonempty.
    call vendor_rewind_voices
local_prefetch_due_voice:
    mov a, $9E
    and a, $A9
    beq poly_prefetch_next_voice
    call vendor_load_voice
    mov $5D, #$00
    mov $98, #$00             ; Global pitch change for this pending event
    .byte $fa,$95,$A7         ; Save the current global pitch during lookahead
    call vendor_clear_pending_voice_gain
    call vendor_store_voice
    ; The successor is ready before the previous gate can expire.
    mov a, $42
    cmp a, #$C8
    bne poly_prefetch_pitch
    mov a, #$00
    .byte $d5,$8e,$26         ; MOV !$268E+X,A
poly_prefetch_pitch:
    .byte $fa,$A7,$95
poly_prefetch_next_voice:
    call vendor_next_pattern_voice
    bcs local_prefetch_due_voice
    mov $A9, #$00
    ret

vendor_duet_keyon:
    mov a, $96
    beq poly_single_keyon
    call vendor_latch_poly_tremolo
    mov a, $40
    ; The latch selects $9A and returns with that same slot in X.
    .byte $d5,$8e,$26         ; MOV !$268E+X,A
    mov a, $9E
    or a, $9B
    mov $9B, a
    ret

poly_single_keyon:
    jmp vendor_finish_solo_note

; Called with a continuation for the echo queue already on the stack.
; The rate publisher then returns directly to that continuation.
vendor_publish_solo_onset:
    call vendor_count_note
    mov a, $9E
    mov $8F, a
    mov $f2, #$5c
    mov $f3, #$00
    mov $f2, #$4c
    mov $f3, a
    jmp vendor_commit_noise_rate

vendor_echo_mask:
    mov $37, a
    mov a, $96
    or a, $9E
    and a, $37
    ret

vendor_duet_key_pending:
    mov a, $9B
    beq poly_key_ready
    ; Finish note accounting before the adjacent DSP key writes.
poly_count_key:
    lsr a
    bcc poly_not_keyed
    .byte $fd                 ; MOV Y,A
    .byte $3a,$d7             ; INCW $D7.
    .byte $dd                 ; MOV A,Y
poly_not_keyed:
    bne poly_count_key
    mov a, $9B
    or a, $8F
    mov $8F, a
    mov a, $9B
    ; A retrigger replaces only the keyed voices' carried gates.
    .byte $48,$FF             ; EOR A,#$FF
    .byte $fd                 ; MOV Y,A
    and a, $C0
    mov $C0, a
    .byte $dd                 ; MOV A,Y
    and a, $A8
    mov $A8, a
    ; Consume the pending chord before the key writes so the noise rate
    ; can follow KON without another bookkeeping operation.
    mov x, $9B
    mov $9B, #$00
    mov $f2, #$5c
    mov $f3, a
    mov $f2, #$4c
    mov a, x
    mov $f3, a
poly_key_ready:
    jmp vendor_commit_noise_rate

vendor_tick_poly_pattern:
    mov $99, #$00             ; Gates ending on this tick
    mov x, $C2
    clrc                      ; Slot steps stay below $100 and keep C clear.
poly_tick_find_slot:
    mov a, $268F+x
    beq poly_tick_next
    mov a, $268E+x
    beq poly_tick_duration
    .byte $9C,$d5,$8e,$26     ; DEC A / MOV !$268E+X,A
    bne poly_tick_duration
    mov a, $268F+x
    or a, $99
    mov $99, a
poly_tick_duration:
    mov a, $268D+x
    .byte $9C,$d5,$8d,$26     ; DEC A / MOV !$268D+X,A
    bne poly_tick_next
    mov a, $2682+x
    .byte $d5,$8d,$26         ; MOV !$268D+X,A
    mov a, $268F+x
    or a, $A9
    mov $A9, a
poly_tick_next:
    ; Tick slots in place. The normal iterator also publishes the selected
    ; voice in $9A, which the countdown path does not use between slots.
    mov a, x
    adc a, #$10
    mov x, a
    bpl poly_tick_find_slot   ; Slot offsets are $00 through $70.
poly_tick_gate_mask:
    mov a, $9F
    .byte $48,$FF             ; EOR A,#$FF
    and a, $99
    beq poly_tick_done
    or a, $A8
    mov $A8, a
    mov $f2, #$5c
    mov $f3, a
poly_tick_done:
    ret

vendor_select_voice:
    .byte $80,$a8,$20         ; Register number was expressed as voice 2.
    clrc
    adc a, $9A
    mov $f2, a
    ret

vendor_rewind_voices:
    .byte $cd,$00             ; MOV X,#0
    bra vendor_find_pattern_voice
vendor_next_pattern_voice:
    mov a, $9A
    clrc
    adc a, #$10
    .byte $5d                 ; MOV X,A
vendor_find_pattern_voice:
    cmp x, #$80
    bcs poly_no_pattern_voice
    mov a, $268F+x
    bne poly_pattern_voice_found
    .byte $7d                 ; MOV A,X. The in-range CMP above cleared C.
    adc a, #$10
    .byte $5d                 ; MOV X,A
    bra vendor_find_pattern_voice
poly_no_pattern_voice:
    clrc
    ret
poly_pattern_voice_found:
    mov $9E, a
    .byte $d8,$9a             ; MOV $9A,X
    .byte $80                 ; SETC
    ret

vendor_prepare_voice:
    mov x, $9A
    ; Reset this slot's pending vibrato before loading its first event.
    ; X selects this same voice rather than the previous parser index.
    mov a, #$00
    .byte $d5,$49,$05
    mov a, $2680+x
    mov $20, a
    mov a, $2681+x
    mov $21, a
    call vendor_restore_voice_settings
    mov $98, #$00
    mov $90, #$00
    mov $5D, #$00
    jmp vendor_track

; Preserve the parser's live fields across voice switches. The DSP state
; remains in the DSP and countdowns remain in their voice slots.
vendor_store_voice:
    mov x, $9A
    mov a, $20
    .byte $d5,$80,$26          ; MOV !$2680+X,A
    mov a, $21
    .byte $d5,$81,$26          ; MOV !$2681+X,A
    mov a, $30
    .byte $d5,$82,$26          ; MOV !$2682+X,A
    mov a, $31
    .byte $d5,$83,$26          ; MOV !$2683+X,A
    mov a, $33
    .byte $d5,$84,$26          ; MOV !$2684+X,A
    mov a, $B7
    .byte $d5,$04,$27          ; MOV !$2704+X,A
    mov a, $34
    .byte $d5,$85,$26          ; MOV !$2685+X,A
    mov a, $36
    .byte $d5,$86,$26          ; MOV !$2686+X,A
    mov a, $42
    .byte $d5,$87,$26          ; MOV !$2687+X,A
    mov a, $90
    .byte $d5,$88,$26          ; MOV !$2688+X,A
    beq local_store_voice_settings
    mov a, $91
    .byte $d5,$89,$26          ; MOV !$2689+X,A
    mov a, $92
    .byte $d5,$8a,$26          ; MOV !$268A+X,A
    mov a, $93
    .byte $d5,$8b,$26          ; MOV !$268B+X,A
    mov a, $94
    .byte $d5,$8c,$26          ; MOV !$268C+X,A
local_store_voice_settings:
    mov a, $97
    .byte $d5,$00,$27          ; MOV !$2700+X,A
    mov a, $9C
    .byte $d5,$01,$27          ; MOV !$2701+X,A
    mov a, $95
    .byte $d5,$03,$27          ; MOV !$2703+X,A
    mov a, $98
    .byte $d5,$02,$27          ; MOV !$2702+X,A
    mov a, $5D
    bne poly_store_pan
vendor_store_pending_vibrato:
    mov a, $7D
    .byte $d5,$4C,$05
    bne poly_store_vibrato
    ret
poly_store_vibrato:
    jmp vendor_save_pending_vibrato
poly_store_pan:
    jmp vendor_save_pending_pan

vendor_load_voice:
    mov x, $9A
    mov a, $2680+x
    mov $20, a
    mov a, $2681+x
    mov $21, a
    mov a, $2682+x
    mov $30, a
    mov a, $2683+x
    mov $31, a
    mov a, $2684+x
    mov $33, a
    mov a, $2704+x
    mov $B7, a
    mov a, $2685+x
    mov $34, a
    mov a, $2686+x
    mov $36, a
    mov a, $2687+x
    mov $42, a
    ; A reset or completed call has no live target or return address.
    ; Loading only the repetition count suffices in that state.
    mov a, $2688+x
    mov $90, a
    beq local_load_voice_settings
    mov a, $2689+x
    mov $91, a
    mov a, $268A+x
    mov $92, a
    mov a, $268B+x
    mov $93, a
    mov a, $268C+x
    mov $94, a
local_load_voice_settings:
    jmp vendor_load_voice_settings

.org $2998
vendor_count_note:
    inc $d7
    mov a, $d7
    bne local_note_counted
    inc $d8
local_note_counted:
    ret

.org $23E4
vendor_load_voice_settings:
    mov a, $2700+x
    mov $97, a
    mov a, $2701+x
    mov $9C, a
    mov a, $2703+x
    mov $9D, a
    mov a, $054C+x
    mov $7D, a
    bne poly_load_vibrato
    ret
poly_load_vibrato:
    jmp vendor_load_pending_vibrato

; TIMER_BATCH_PHASE
vendor_sample_poly_clock:
    beq local_poly_timer_ready
    bbc3 $4F, local_poly_timer_ready
    .byte $72,$4F,$EB,$32,$CF ; CLR1 $4F.3 / MOV Y,$32 / MUL YA.
    mov $41, a
    mov a, #$00             ; First batch supplies only the opening fraction.
local_poly_timer_ready:
    mov $3E, a
    ret

vendor_arm_catalog_timer:
    mov $4F, #$09
    call vendor_rearm_poly_clock
    jmp vendor_duet_prepare_due
