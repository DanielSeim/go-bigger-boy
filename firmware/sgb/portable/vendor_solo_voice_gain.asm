; SPDX-License-Identifier: GPL-3.0-or-later
; Keep a pending EE separate from the live voice-volume ramp.
; $5D91 holds the target, $5D92 the duration, and $5D93 its presence.
; $5D94 retains the gain used to compute the slope. A later ED
; assignment is the starting level when the timed event begins.
; A positive duration needs a timed event. The track end retains the
; current level and cancels the live ramp before the next phrase.
.org $0E24
vendor_save_solo_fade_origin:
    mov a, $49
    .byte $c5,$92,$5d
    mov a, $34
    .byte $c5,$94,$5d
    mov a, #$01
    .byte $c5,$93,$5d
    jmp vendor_track

.org $1FAE
vendor_store_solo_voice_fade:
    .byte $c5,$91,$5d
    jmp vendor_save_solo_fade_origin

.org $2289
vendor_clear_solo_voice_fade:
    mov a, #$00
    .byte $c5,$93,$5d
    ret
vendor_queue_solo_voice_fade:
    call vendor_read
    jmp vendor_store_solo_voice_fade

.org $247C
vendor_finish_pending_solo_voice_fade:
    .byte $cd,$0c
    call vendor_cancel_mix_slide
    call vendor_clear_solo_voice_fade
    mov x, $9A
    call vendor_remember_voice_settings
    jmp vendor_pattern_done

; SOLO_VOICE_GAIN_EXTENSION
vendor_start_pending_solo_voice_fade:
    mov a, $5D93
    beq local_solo_fade_empty
    mov a, $5D92
    .byte $c5,$8c,$5d
    mov $49, a
    .byte $cd,$0c
    mov $BE, #$0C
    mov a, $34
    .byte $2d                 ; PUSH A: current gain after all assignments.
    mov a, $5D94
    mov $34, a
    mov a, $5D91
    call vendor_start_mix_slide
    .byte $ae                 ; POP A
    mov $34, a
    jmp vendor_clear_solo_voice_fade
local_solo_fade_empty:
    ret
