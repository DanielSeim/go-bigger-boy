; SPDX-License-Identifier: GPL-3.0-or-later
; Keep a pending EE separate from the live voice-volume ramp.
; $4FF1 holds the target, $4FF2 the duration, and $4FF3 its presence.
; $4FF4 retains the gain used to compute the slope. A later ED
; assignment is the starting level when the timed event begins.
; A positive duration needs a timed event. The track end retains the
; current level and cancels the live ramp before the next phrase.
.org $0E1B
vendor_drop_pending_solo_pan:
    jmp vendor_clear_solo_pan_tail
vendor_drop_pending_solo_pan_value:
    .byte $c5,$e0,$4f         ; E2 on a terminator has no timed event.
    jmp vendor_pattern_done

.org $0E24
vendor_save_solo_fade_origin:
    mov a, $49
    .byte $c5,$f2,$4f
    mov a, $34
    .byte $c5,$f4,$4f
    mov a, #$01
    .byte $c5,$f3,$4f
    jmp vendor_track

.org $1FAE
vendor_store_solo_voice_fade:
    .byte $c5,$f1,$4f
    jmp vendor_save_solo_fade_origin

.org $2289
vendor_clear_solo_voice_fade:
    mov a, #$00
    .byte $c5,$f3,$4f
    ret
vendor_queue_solo_voice_fade:
    call vendor_read
    jmp vendor_store_solo_voice_fade

.org $247C
vendor_finish_pending_solo_voice_fade:
    call vendor_clear_solo_voice_fade
    .byte $c5,$01,$4C,$c5,$0D,$4C ; Stop the live solo pan and voice gain.
    mov x, $9A
    call vendor_remember_voice_settings
    jmp vendor_drop_pending_solo_pan

; SOLO_VOICE_GAIN_EXTENSION
vendor_start_pending_solo_voice_fade:
    mov a, $4FF3
    beq local_solo_fade_empty
    mov a, $4FF2
    .byte $c5,$ec,$4f
    mov $49, a
    .byte $cd,$0c
    mov $BE, #$0C
    mov a, $34
    .byte $2d                 ; PUSH A: current gain after all assignments.
    mov a, $4FF4
    mov $34, a
    mov a, $4FF1
    call vendor_start_mix_slide
    .byte $ae                 ; POP A
    mov $34, a
    jmp vendor_clear_solo_voice_fade
local_solo_fade_empty:
    ret
