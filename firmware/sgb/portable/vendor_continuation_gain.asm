; SPDX-License-Identifier: GPL-3.0-or-later
; Publish the owning fade step at a tie or rest without a KON.
vendor_publish_gain_then_gate:
    call vendor_publish_continuation_gain
    jmp vendor_gate_length
vendor_publish_gain_then_carried:
    call vendor_continue_poly_slide
    call vendor_publish_continuation_gain
    mov a, $C0
    ret
vendor_publish_continuation_gain:
    mov a, $C1
    bne local_skip_continuation_gain
    mov a, $CC
    bne local_publish_continuation_gain
    mov a, $CD
    and a, $9E
    beq local_skip_continuation_gain
local_publish_continuation_gain:
    jmp vendor_publish_volume
local_skip_continuation_gain:
    ret

vendor_prepare_due_gain:
    ; These marks only describe the first step of a fade started here.
    mov a, #$00
    mov $CC, a
    mov $CD, a
    mov a, $A2
    and a, $A9
    beq local_skip_queued_song_gain
    jmp vendor_prepare_song_gain
local_skip_queued_song_gain:
    jmp vendor_rewind_voices
