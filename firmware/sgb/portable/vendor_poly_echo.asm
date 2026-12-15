; SPDX-License-Identifier: GPL-3.0-or-later
; Store return-fade parameters with the voice's next timed event.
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
    mov a, $4F8B
    or a, $9E
    .byte $c5,$8b,$4f
local_echo_queue_done:
    jmp vendor_track

; Live F7 may change only the mixer parameters. Keep the queue across a
; track-table handoff and publish after the send mask, when the ring is ready.
vendor_publish_echo_parameters:
    mov a, $4F8C
    beq local_echo_parameters_wait
    call vendor_echo_mixer_pending
    bne local_echo_parameters_wait
    mov a, #$00
    .byte $c5,$8c,$4f
    mov $f2, #$0D
    mov a, $3B
    mov $f3, a
    jmp vendor_echo_write_filter
local_echo_parameters_wait:
    ret

vendor_echo_mixer_pending:
    mov a, $4F80
    .byte $05,$8d,$4f         ; OR A,!$4F8D
    ret

; Both originals resume echo sends about 12,000 SPC clocks per unit of
; the new delay after clearing write inhibit. Use six Timer 2 ticks per
; unit. Delay zero can restore the mixer with the write-enable edge.
vendor_delay_echo_mixer:
    mov a, $3A
    asl a
    mov $4B, a
    asl a
    clrc
    adc a, $4B
    .byte $c5,$8d,$4f
    ret

vendor_tick_echo_mix:
    mov a, $4F8D
    beq local_restore_boundary_returns
    .byte $9c,$c5,$8d,$4f     ; DEC A / MOV !$4F8D,A
    bne local_echo_parameters_wait
    jmp vendor_publish_echo_send
local_restore_boundary_returns:
    mov a, $4F84
    beq local_echo_parameters_wait
    mov a, #$00
    .byte $c5,$84,$4f
    jmp vendor_echo_volume

.org $06D4
vendor_clear_echo_queue:
    mov $AC, #$00             ; Voices with a pending return fade.
    mov $B1, #$00             ; Voices with a pending echo send.
    call vendor_reset_echo_off_queue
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
