; SPDX-License-Identifier: GPL-3.0-or-later
; An F5 after the first voice event belongs to that voice's lookahead
; event. Its return levels and send mask become live after key-on.
.org $5000                   ; Above the uploaded instruments and voice data.
; Resolve the departing voices before the pattern clears their records.
; Their DSP update is published after the next KON.
vendor_queue_boundary_echo:
    mov $C1, #$01
    call vendor_apply_due_echo
    mov $C1, #$00
    ret

vendor_dispatch_echo_send:
    mov a, $96
    beq local_echo_send_initial
    mov a, $A5
    and a, $9E
    beq local_echo_send_initial
    mov x, $9A
    mov a, $49
    .byte $d5,$14,$4e         ; MOV !$4E14+X,A
    call vendor_read
    mov x, $9A
    .byte $d5,$15,$4e
    call vendor_read
    mov x, $9A
    .byte $d5,$16,$4e
    .byte $09,$9E,$B1        ; OR $B1,$9E.
    jmp vendor_queue_echo_send_order
local_echo_send_initial:
    jmp vendor_echo_send_initial

vendor_apply_due_echo:
    mov a, $AC
    or a, $B1
    .byte $05,$8b,$4f         ; OR A,!$4F8B. Pending write inhibit.
    and a, $A9
    beq local_echo_due_done
    call vendor_rewind_voices
local_echo_due_voice:
    mov a, $9E
    and a, $A9
    beq local_echo_due_next
    call vendor_apply_due_echo_slide
    call vendor_apply_due_echo_assignment
local_echo_due_next:
    call vendor_next_pattern_voice
    bcs local_echo_due_voice
local_echo_due_done:
    mov a, $C1
    bne local_echo_update_done
    jmp vendor_publish_echo_parameters
local_echo_update_done:
    ret

vendor_apply_due_echo_assignment:
    mov a, $9E
    .byte $25,$8B,$4F        ; AND A,!$4F8B.
    beq local_echo_only_send
    .byte $4E,$8B,$4F         ; TCLR1 !$4F8B: consume this voice's inhibit.
    mov a, $B1
    and a, $9E
    bne local_echo_send_and_off
    bra local_echo_defer_off
local_echo_only_send:
    mov a, $B1
    and a, $9E
    beq local_echo_update_done
    call vendor_apply_echo_send
    bra local_echo_publish_send
local_echo_send_and_off:
    call vendor_apply_echo_send
    mov a, $4E1B+x
    beq local_echo_publish_send
    ; A running fade steps from the cleared returns. With no fade, the
    ; zero-return pulse is temporary and the send levels stay available.
    mov a, $10
    bne local_echo_clear_fading_returns
    mov a, $C1
    bne local_echo_defer_off
    jmp vendor_mute_boundary_echo
local_echo_clear_fading_returns:
    mov $38, #$00
    mov $39, #$00
local_echo_defer_off:
    jmp vendor_disable_or_defer_echo
local_echo_publish_send:
    jmp vendor_publish_or_defer_echo

vendor_apply_echo_send:
    .byte $49,$9E,$B1         ; EOR $B1,$9E. This bit was tested above.
    mov a, $4E14+x
    call vendor_echo_mask
    mov $37, a
    jmp vendor_load_echo_send_returns

vendor_publish_echo_send:
    call vendor_echo_mixer_pending
    bne local_echo_send_held
    mov $f2, #$4D
    .byte $FA,$37,$F3         ; MOV $F3,$37. Publish the current send mask.
    call vendor_publish_echo_parameters
    jmp vendor_echo_volume
local_echo_send_held:
    ret

; Replay live F7 commands from the first setup in this pending event.
; Keep one parser checkpoint per voice, including the active EF frame.
vendor_dispatch_echo_setup:
    mov a, $96
    beq local_echo_setup_initial
    mov a, $A5
    and a, $9E
    beq local_echo_setup_initial
    mov a, $49
    cmp a, #$10
    bcs local_bad_echo_setup
    mov a, $4F81
    and a, $9E
    bne local_echo_check_operands
    call vendor_checkpoint_echo
local_echo_check_operands:
    call vendor_read         ; Feedback is unrestricted.
    call vendor_read
    cmp a, #$04
    bcs local_bad_echo_setup
    jmp vendor_track
local_echo_setup_initial:
    jmp vendor_echo_setup_initial
local_bad_echo_setup:
    jmp vendor_bad

; The host grants only echo pages above the relocated sample bytes.
; Use the permitted delay for EDL and the address calculation together.
vendor_limit_echo_delay:
    .byte $65,$25,$05         ; CMP A,!$0525
    bcc local_echo_delay_ready
    mov a, $0525
local_echo_delay_ready:
    ret

vendor_apply_due_echo_setup:
    mov a, $4F81
    and a, $A9
    beq local_echo_setup_done
    call vendor_rewind_voices
local_echo_setup_voice:
    mov a, $A9
    and a, $9E
    .byte $25,$81,$4F        ; AND A,!$4F81.
    beq local_echo_setup_next
    .byte $4E,$81,$4F         ; TCLR1 !$4F81; intersection is the current voice bit.
    call vendor_replay_due_echo
local_echo_setup_next:
    call vendor_next_pattern_voice
    bcs local_echo_setup_voice
local_echo_setup_done:
    ret

vendor_apply_echo_setup:
    ; A feedback or filter change can reuse the existing buffer.
    mov $f2, #$7D
    mov a, $f3
    and a, #$0F
    cmp a, $3A
    bne local_echo_resize_ring
    ; The filter is set before KON. Feedback remains part of the mixer
    ; update and must follow the due send after KON.
    jmp vendor_queue_echo_feedback
local_echo_resize_ring:
    bbc0 $3D, local_echo_ring_done
    ; Clear the four registers in order before changing the ring.
    .byte $CD,$03
local_echo_resize_clear:
    mov a, vendor_echo_resize_registers+x
    mov $F2, a
    mov $F3, #$00
    .byte $1D                 ; DEC X.
    bpl local_echo_resize_clear
    mov $f2, #$6C
    mov a, #$20
    call vendor_write_flg
    mov $f2, #$7D
    call vendor_arm_live_echo_guard
    mov a, $3A
    mov $f3, a
    ; End a nonzero ring below the DSP directory and IPL page.
    ; Delay zero uses $FF00–$FF03, outside every selectable sample entry.
    .byte $1c,$1c,$1c         ; ASL A three times.
    .byte $48,$ff             ; EOR A,#$FF = $FF minus eight pages per unit.
    mov $f2, #$6D
    mov $f3, a
    jmp vendor_echo_write_filter
local_echo_ring_done:
    ret

; Timer 2 supplies one tick per 2,048 SPC clocks. $EA/$EB counts the
; cumulative live inhibition, $079F protects the old DSP ring across
; IPL re-entry and $E7 delays the mixer after writeback resumes.
vendor_arm_live_echo_guard:
    bbc0 $4F, local_skip_echo_budget
    call vendor_delay_echo_mixer
    mov a, $f3
    and a, #$0F
    .byte $8d,$06,$cf        ; MOV Y,#6 / MUL YA.
    clrc
    adc a, #$05
    .byte $7a,$ea            ; ADDW YA,$EA.
    bcc local_store_echo_budget
    mov a, #$FF
    .byte $fd                ; Saturate rather than permit early writeback.
local_store_echo_budget:
    .byte $da,$ea            ; MOVW $EA,YA.
local_skip_echo_budget:
    mov a, $f3
vendor_arm_echo_guard:
    ; A is the old EDL. Preserve the longest outstanding safety floor.
    and a, #$0F
    ; Each old delay unit takes eight ticks to traverse. Four extra
    ; ticks cover divider phase and elapsed counts charged together
    ; after arming. Three counts can be pending at the first poll.
    .byte $1c,$1c,$1c
    clrc
    adc a, #$04
    .byte $65,$9f,$07         ; CMP A,!$079F.
    bcc local_echo_guard_ready
    .byte $c5,$9f,$07
local_echo_guard_ready:
    ret

vendor_request_echo_enable:
    mov a, $3D
    beq local_echo_enable_done
    .byte $c5,$82,$4f
    call vendor_echo_ring_wait
    bne local_echo_enable_done
vendor_writeback_enable:
    mov $f2, #$6C
    mov a, #$00
    jmp vendor_write_flg
local_echo_enable_done:
    ret

vendor_tick_echo_ring:
    call vendor_echo_ring_wait
    beq local_echo_tick_mixer
    mov a, $079F
    beq local_tick_live_echo
    .byte $8c,$9f,$07         ; DEC !$079F.
local_tick_live_echo:
    .byte $ba,$ea            ; MOVW YA,$EA.
    beq local_check_echo_floor
    .byte $1a,$ea            ; DECW $EA.
    bne local_echo_enable_done
local_check_echo_floor:
    mov a, $079F
    bne local_echo_enable_done
    mov a, $4F82
    beq local_echo_return_levels
    call vendor_writeback_enable
local_echo_return_levels:
    .byte $02,$ec            ; SET1 $EC.0. Restore feedback with the mixer.
    jmp vendor_publish_echo_send
local_echo_tick_mixer:
    jmp vendor_tick_echo_mix

vendor_reset_echo_runtime:
    mov a, #$00
    ; A new score discards the old mixer requests. The DSP can still be
    ; using its old length, including after an earlier EDL write.
    .byte $c5,$81,$4f,$c5,$82,$4f,$c5,$84,$4f
    mov $EC, a
    mov $E7, a
    .byte $fd,$da,$ea        ; MOV Y,A / MOVW $EA,YA.
    jmp vendor_protect_echo_on_restart

vendor_reset_echo_queue:
    mov a, #$00
    .byte $c5,$81,$4f,$c5,$87,$4f
    .byte $c5,$83,$4f         ; Clear pending percussion along with echo.
    ret

vendor_echo_clock:
    call vendor_tick_echo_ring
    jmp vendor_effect_tick

vendor_refresh_fade_returns:
    ; A pending boundary publishes its returns after the next KON.
    mov a, $C3
    bne local_echo_enable_done
    ; The echo paths publish zero levels themselves.
    mov a, $38
    or a, $39
    beq local_echo_volume_held
vendor_echo_volume_if_ready:
    call vendor_echo_mixer_pending
    bne local_echo_volume_held
    jmp vendor_echo_volume
local_echo_volume_held:
    ret

vendor_disable_or_defer_echo:
    mov a, $C1
    beq local_disable_echo_now
    mov $C3, #$02
    ret
local_disable_echo_now:
    ; During a resize, inhibit writes but retain the pending return levels.
    call vendor_echo_mixer_pending
    beq local_disable_echo_returns
    jmp vendor_mute_boundary_echo
local_disable_echo_returns:
    jmp vendor_apply_echo_off

; A departing F6 inhibits writes and momentarily clears the DSP returns.
; Reserve the last 48 bytes before the per-voice pan records at $0480.
; The logical return levels survive for the next mixer refresh.
.org $0450
vendor_mute_boundary_echo:
    bbc0 $3D, local_echo_mute_done
    mov a, #$00
    .byte $c5,$82,$4f
    mov $f2, #$6C
    mov a, #$20
    call vendor_write_flg
    call vendor_echo_mixer_pending
    bne local_echo_mute_done
    mov $f2, #$4D
    mov a, $37
    mov $f3, a
    mov $f2, #$3C
    mov $f3, #$00
    mov $f2, #$2C
    mov $f3, #$00
    mov a, #$01
    .byte $c5,$84,$4f
local_echo_mute_done:
    ret
.org $0480

; $0502–$0506 hold restart counters, and the next descriptor begins
; at $0510. Keep this helper between them in the resident image.
.org $0507
vendor_echo_ring_wait:
    mov a, $079F
    or a, $EA
    or a, $EB
    ret
.org $0510

.org $078E
vendor_echo_resize_registers:
    .byte $2C,$3C,$0D,$4D
.org $0793
vendor_protect_echo_on_restart:
    mov $f2, #$7D
    mov a, $f3
    beq local_echo_restart_ready
    jmp vendor_arm_echo_guard
local_echo_restart_ready:
    ret

.org $079F
; Loaded as zero with the driver image, retained when the score restarts.
.byte $00
