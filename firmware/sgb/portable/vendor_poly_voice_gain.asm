; SPDX-License-Identifier: GPL-3.0-or-later
; Per-voice slots at $4E90 separate queued ED before EE (offset 1),
; queued EE duration/target (2–3), and the live fade (4–9).
; ED stores its pending value in the normal parser record. The voice's
; committed integer gain is in $2708. $4F85 and $4F8A mask assignments
; after and before EE. $4F86 masks live ramps and $4F89 queued fades.
; $AF tracks voices whose live gain may differ from their prefetched gain.
; A nonzero $4F88 requests a gain refresh after the current song fade tick.
vendor_clear_mixer_queue:
    mov a, #$00
    ; New paired pattern: retain the committed gains and stop their ramps.
    .byte $c5,$85,$4f,$c5,$89,$4f,$c5,$8a,$4f,$c5,$86,$4f
    mov $AF, a
    jmp vendor_clear_echo_queue

vendor_reset_poly_mixer:
    mov a, #$00
    .byte $c5,$86,$4f,$c5,$88,$4f
    jmp vendor_reset_poly_tremolo

vendor_queue_voice_fade:
    call vendor_read
    mov x, $9A
    .byte $d5,$93,$4e
    mov a, $49
    .byte $d5,$92,$4e
    mov a, $4F85
    and a, $9E
    beq local_mark_voice_fade
    mov a, $4F85
    .byte $44,$9e,$c5,$85,$4f ; ED has moved to the earlier side of EE.
    mov a, $34
    .byte $d5,$91,$4e
    mov a, $9E
    .byte $0e,$8a,$4f         ; TSET1 !$4F8A.
local_mark_voice_fade:
    mov a, $9E
    .byte $0e,$89,$4f         ; TSET1 !$4F89.
    mov a, $AF
    or a, $9E
    mov $AF, a
    jmp vendor_track

vendor_set_pending_voice_gain:
    mov a, $9E
    .byte $0e,$85,$4f         ; TSET1 !$4F85.
    jmp vendor_store_track_gain

vendor_clear_pending_voice_gain:
    mov a, $4F85
    and a, $9E
    beq local_pending_voice_gain_clear
    mov a, $4F85
    .byte $44,$9e,$c5,$85,$4f
local_pending_voice_gain_clear:
    jmp vendor_track

vendor_commit_boundary_voice_gain:
    mov a, $AF
    and a, $9E
    beq local_boundary_voice_gain_ready
    mov a, $4F89
    and a, $9E
    beq local_boundary_apply_gain
    mov a, $4E92+x
    beq local_boundary_apply_gain
    ; A positive EE needs a timed event. ED on either side of it
    ; still assigns the parser's latest gain at this track end.
    mov a, $4F85
    .byte $05,$8a,$4f         ; OR A,!$4F8A
    and a, $9E
    bne local_boundary_voice_gain_ready
    mov a, $2708+x
    mov $34, a
    bra local_boundary_voice_gain_ready
local_boundary_apply_gain:
    call vendor_apply_voice_gain
local_boundary_voice_gain_ready:
    jmp vendor_remember_voice_settings

vendor_apply_voice_gain:
    mov a, $34                ; Retain the parser's latest ED value.
    .byte $2d
    mov a, $2708+x
    mov $34, a
    mov a, $4F89
    and a, $9E
    beq local_check_voice_gain_after
    mov a, $4F8A
    and a, $9E
    beq local_apply_voice_fade
    mov a, $4F8A
    .byte $44,$9e,$c5,$8a,$4f
    mov a, $4E91+x
    mov $34, a
local_apply_voice_fade:
    call local_check_voice_ramp
local_check_voice_gain_after:
    mov a, $4F85
    and a, $9E
    beq local_skip_voice_gain_after
    mov a, $4F85
    .byte $44,$9e,$c5,$85,$4f ; EOR A,$9E / MOV !$4F85,A
    .byte $ae
    mov $34, a
    jmp vendor_reassign_voice_fade
local_skip_voice_gain_after:
    .byte $ae
local_voice_gain_onset:
    mov a, $4F89
    and a, $9E
    beq local_voice_gain_done
    mov a, $4F89
    .byte $44,$9e,$c5,$89,$4f
    mov a, $4E92+x
    beq local_voice_gain_done
local_voice_gain_continue:
    call vendor_step_voice_fade
    mov $34, a
    mov a, $9E
    mov $CD, a                ; First step belongs to this voice.
local_voice_gain_done:
    ret
local_check_voice_ramp:
    mov a, $4E92+x
    bne local_start_voice_ramp
    mov a, $9E
    .byte $4e,$86,$4f         ; TCLR1 !$4F86.
    ret
local_start_voice_ramp:
    .byte $d5,$94,$4e
    mov a, $4E93+x
    .byte $d5,$95,$4e
    mov $BD, a
    mov a, $34
    mov $BE, a
    mov a, $4E92+x
    mov $BF, a
    call vendor_compute_voice_gain_step
    mov x, $9A
    mov a, $9E
    .byte $0e,$86,$4f         ; TSET1 !$4F86.
local_voice_gain_ready:
    ret
vendor_compute_voice_gain_step:
    mov a, $BD
    .byte $80,$a4,$BE         ; SETC / SBC A,$BE
    bcc local_voice_fade_down
    mov $BD, #$00
    bra local_voice_ramp_distance
local_voice_fade_down:
    mov $BD, #$01
    .byte $48,$ff,$bc         ; EOR A,#$FF / INC A
local_voice_ramp_distance:
    mov x, $BF
    .byte $8d,$00,$9e        ; MOV Y,#0 / DIV YA,X
    mov $BF, a
    mov a, #$00
    .byte $9e
    mov x, $9A
    .byte $d5,$97,$4e
    mov a, $BF
    .byte $d5,$98,$4e
    mov a, $BD
    .byte $d5,$99,$4e
    mov a, #$00
    .byte $d5,$96,$4e
    ret

vendor_tick_voice_fades:
    call vendor_rewind_voices
local_voice_ramp_tick:
    mov a, $4F86
    and a, $9E
    beq local_voice_ramp_next
    mov a, $2708+x
    mov $34, a
    call vendor_step_voice_fade
    .byte $75,$08,$27        ; CMP A,!$2708+X
    beq local_voice_ramp_next
    .byte $d5,$08,$27
    mov a, $9F
    .byte $48,$ff
    and a, $8F
    and a, $9E
    beq local_voice_ramp_next
    mov a, $A3
    bne local_defer_voice_gain
    call vendor_publish_sounding_gain
    bra local_voice_ramp_next
local_defer_voice_gain:
    mov a, #$01
    .byte $c5,$88,$4f
local_voice_ramp_next:
    call vendor_next_pattern_voice
    bcs local_voice_ramp_tick
local_voice_ramp_done:
    ret

vendor_publish_changed_voice_fades:
    mov a, $4F88
    beq local_voice_ramp_done
    jmp vendor_republish_sounding_gain

vendor_step_voice_fade:
    mov a, $4E94+x
    .byte $9c,$d5,$94,$4e
    bne local_voice_ramp_step
    mov a, $4F86
    .byte $44,$9e,$c5,$86,$4f
    mov a, $4E95+x
    ret
local_voice_ramp_step:
    ; Reassignment preserves the slope. The last step restores the target.
    mov a, $4E99+x
    bne local_voice_ramp_decrease
    mov a, $4E96+x
    clrc
    adc a, $4E97+x
    .byte $d5,$96,$4e
    mov a, $34
    adc a, $4E98+x
    ret
local_voice_ramp_decrease:
    mov a, $4E96+x
    .byte $80,$b5,$97,$4e,$d5,$96,$4e
    mov a, $34
    .byte $b5,$98,$4e
    ret

.org $1AF1
vendor_rewind_after_gain:
    mov a, #$00
    .byte $c5,$88,$4f
    jmp vendor_rewind_voices

.org $0FB8
vendor_reassign_voice_fade:
    ; ED sets the level while keeping the slope of a running fade.
    mov a, #$00
    .byte $d5,$96,$4e
    mov a, $4F89
    and a, $9E
    bne local_reassigned_new_fade
    ; A track-end assignment has no timed event for the extra step.
    mov a, $A0
    and a, $9E
    bne local_reassigned_done
    mov a, $4F86
    and a, $9E
    bne local_reassigned_live_fade
local_reassigned_done:
    ret
local_reassigned_new_fade:
    jmp local_voice_gain_onset
local_reassigned_live_fade:
    jmp local_voice_gain_continue
