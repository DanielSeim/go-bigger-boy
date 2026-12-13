; SPDX-License-Identifier: GPL-3.0-or-later
; An F5 after the first voice event belongs to that voice's lookahead
; event. Its return levels and send mask become live after key-on.
.org $5000                   ; Above the uploaded instruments and voice data.
vendor_queue_echo_send_order:
    mov a, #$00
    .byte $d5,$1b,$4e
    jmp vendor_track

; The boundary handlers queue one DSP update after KON. Resolve F5/F6
; precedence before they clear the per-voice pending commands.
vendor_queue_boundary_echo:
    mov $C1, #$01
    call vendor_boundary_echo_order
    .byte $2d                 ; PUSH A
    call vendor_apply_due_echo_motion
    call vendor_apply_due_echo_send
    .byte $ae                 ; POP A
    cmp a, #$00
    beq local_deferred_echo_ready
    mov $C3, a
local_deferred_echo_ready:
    mov $C1, #$00
    ret

vendor_boundary_echo_order:
    .byte $8d,$00             ; MOV Y,#0
    mov a, $AC
    and a, $A9
    beq local_echo_order_done
    mov a, $B1
    and a, $A9
    beq local_echo_order_done
    call vendor_rewind_voices
    bcc local_echo_order_done
local_echo_order_voice:
    mov a, $9E
    and a, $A9
    beq local_echo_order_next
    and a, $AC
    beq local_echo_order_send
    mov a, $4E10+x
    cmp a, #$F6
    bne local_echo_order_send
    mov a, $9E
    and a, $B1
    beq local_echo_order_disable
    mov a, $4E1B+x
    beq local_echo_order_enable
local_echo_order_disable:
    .byte $8d,$02             ; MOV Y,#2
    bra local_echo_order_next
local_echo_order_send:
    mov a, $9E
    and a, $B1
    beq local_echo_order_next
local_echo_order_enable:
    .byte $8d,$00             ; MOV Y,#0
local_echo_order_next:
    call vendor_next_pattern_voice
    bcs local_echo_order_voice
local_echo_order_done:
    .byte $dd                 ; MOV A,Y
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
    mov a, $B1
    or a, $9E
    mov $B1, a
    jmp vendor_queue_echo_send_order
local_echo_send_initial:
    jmp vendor_echo_send_initial

vendor_key_with_echo_send:
    mov a, $B1
    beq vendor_key_with_echo
    call vendor_key_with_echo
vendor_apply_due_echo_send:
    call vendor_rewind_voices
local_echo_send_voice:
    mov a, $B1
    and a, $A9
    and a, $9E
    beq local_echo_send_next
    mov a, $B1
    .byte $44,$9E             ; EOR A,$9E. This bit was just tested above.
    mov $B1, a
    mov a, $4E14+x
    call vendor_echo_mask
    mov $37, a
    mov a, $4E15+x
    mov $38, a
    mov a, $4E16+x
    mov $39, a
    mov $10, #$00             ; Replace any older echo-return interpolation.
    call vendor_publish_or_defer_echo
local_echo_send_next:
    call vendor_next_pattern_voice
    bcs local_echo_send_voice
    ret

vendor_publish_echo_send:
    mov a, $4F80
    bne local_echo_send_held
    mov $f2, #$4D
    mov a, $37
    mov $f3, a
    jmp vendor_echo_volume
local_echo_send_held:
    ret

; Live F7 is queued per voice. Before the due key-on, inhibit the old
; ring and change both parameters. The old delay bounds the time before
; the S-DSP can adopt the new ring length.
vendor_dispatch_echo_setup:
    mov a, $96
    beq local_echo_setup_initial
    mov a, $A5
    and a, $9E
    beq local_echo_setup_initial
    mov a, $49
    cmp a, #$10
    bcs vendor_bad
    call vendor_limit_echo_delay
    mov x, $9A
    .byte $d5,$17,$4e         ; Delay, feedback and filter ID.
    call vendor_read
    mov x, $9A
    .byte $d5,$18,$4e
    call vendor_read
    cmp a, #$04
    bcs vendor_bad
    mov x, $9A
    .byte $d5,$19,$4e
    mov a, $4F81
    or a, $9E
    .byte $c5,$81,$4f         ; MOV !$4F81,A
    jmp vendor_track
local_echo_setup_initial:
    jmp vendor_echo_setup_initial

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
    mov a, $4F81
    and a, $A9
    and a, $9E
    beq local_echo_setup_next
    mov a, $4F81
    .byte $44,$9E,$c5,$81,$4f
    mov a, $4E17+x
    mov $3A, a
    mov a, $4E18+x
    mov $3B, a
    mov a, $4E19+x
    mov $3C, a
    call vendor_configure_echo_ring
local_echo_setup_next:
    call vendor_next_pattern_voice
    bcs local_echo_setup_voice
local_echo_setup_done:
    ret

vendor_configure_echo_ring:
    mov a, $3d
    beq local_echo_ring_done
    mov $f2, #$4D
    mov $f3, #$00
    mov $f2, #$0D
    mov $f3, #$00
    mov $f2, #$2C
    mov $f3, #$00
    mov $f2, #$3C
    mov $f3, #$00
    mov $f2, #$6C
    mov a, #$20
    call vendor_write_flg
    mov $f2, #$7D
    mov a, $f3
    and a, #$0F
    ; Timer 2 counts $80 periods of 16 SPC clocks. Each old delay
    ; unit is eight timer ticks. Reserve two ticks for the counter
    ; phase, the count already read by the effect-clock loop, and the
    ; next DSP sample, which can still use the old address.
    .byte $1c,$1c,$1c
    clrc
    adc a, #$03
    .byte $c5,$80,$4f
    mov a, $3A
    mov $f3, a
    ; One guard page below the reserved IPL page after the ring.
    .byte $1c,$1c,$1c         ; ASL A three times.
    mov $4B, a
    mov a, #$FF
    .byte $80,$a4,$4b         ; SEC / SBC A,$4B
    mov $f2, #$6D
    mov $f3, a
    call vendor_echo_write_filter
local_echo_ring_done:
    ret

vendor_request_echo_enable:
    mov a, $3d
    beq local_echo_enable_done
    mov a, #$01
    .byte $c5,$82,$4f
    mov a, $4F80
    bne local_echo_enable_done
    mov $f2, #$6C
    mov a, #$00
    call vendor_write_flg
local_echo_enable_done:
    ret

vendor_tick_echo_ring:
    mov a, $4F80
    beq vendor_restore_boundary_returns
    .byte $9c,$c5,$80,$4f     ; DEC A / MOV !$4F80,A
    bne local_echo_enable_done
    mov a, $4F82
    beq local_echo_return_levels
    mov $f2, #$6C
    mov a, #$00
    call vendor_write_flg
local_echo_return_levels:
    mov $f2, #$0D
    mov a, $3B
    mov $f3, a
    jmp vendor_publish_echo_send

vendor_reset_echo_runtime:
    mov a, #$00
    .byte $c5,$80,$4f,$c5,$81,$4f,$c5,$82,$4f,$c5,$84,$4f
    ret

vendor_reset_echo_queue:
    mov a, #$00
    .byte $c5,$81,$4f,$c5,$00,$57
    jmp vendor_reset_percussion_pending

vendor_echo_clock:
    call vendor_tick_echo_ring
    jmp vendor_effect_tick

vendor_echo_volume_if_ready:
    mov a, $4F80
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
    jmp vendor_apply_echo_off

vendor_restore_boundary_returns:
    mov a, $4F84
    beq local_echo_volume_held
    mov a, #$00
    .byte $c5,$84,$4f
    jmp vendor_echo_volume

; A departing F6 inhibits writes and momentarily clears the DSP returns.
; Reserve the last 48 bytes before the per-voice pan records at $0480.
; The logical return levels survive for the next mixer refresh.
.org $0450
vendor_mute_boundary_echo:
    mov a, $3d
    beq local_echo_mute_done
    mov a, #$00
    .byte $c5,$82,$4f
    mov $f2, #$6C
    mov a, #$20
    call vendor_write_flg
    mov a, $4F80
    bne local_echo_mute_done
    mov $f2, #$4D
    mov a, $37
    mov $f3, a
    mov $f2, #$2C
    mov $f3, #$00
    mov $f2, #$3C
    mov $f3, #$00
    mov a, #$01
    .byte $c5,$84,$4f
local_echo_mute_done:
    ret
.org $0480
