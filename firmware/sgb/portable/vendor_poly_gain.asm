; SPDX-License-Identifier: GPL-3.0-or-later
; Song-wide E5 applies before the next notes' DSP gains are published.
.org $22B0
vendor_queue_song_gain:
    mov x, $9A
    mov a, $49
    .byte $d5,$8a,$05
    mov a, $A2
    or a, $9E
    mov $A2, a
    jmp vendor_track
vendor_prepare_gain_and_rewind:
    mov a, $A2
    and a, $A9
    beq local_song_gain_done
    call vendor_rewind_voices
local_gain_voice:
    mov a, $A2
    and a, $A9
    and a, $9E
    beq local_gain_next
    mov a, $058A+x
    mov $35, a
    mov a, $9E
    .byte $48,$ff
    and a, $A2
    mov $A2, a
local_gain_next:
    call vendor_next_pattern_voice
    bcs local_gain_voice
local_song_gain_done:
    jmp vendor_rewind_voices
