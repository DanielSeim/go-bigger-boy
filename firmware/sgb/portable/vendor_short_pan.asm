; SPDX-License-Identifier: GPL-3.0-or-later
; The final one-tick E2 takes effect at its timed event, after any
; same-event E1 assignment. Ordinary longer fades keep their own state.

vendor_begin_solo_pan:
    .byte $cd,$00             ; X selects the solo pan record.
    mov a, $49
    cmp a, #$01
    beq local_solo_pan_single_tick
    jmp vendor_begin_mix_slide
local_solo_pan_single_tick:
    call vendor_read
    cmp a, #$15
    bcc local_solo_pan_valid_target
    jmp vendor_bad
local_solo_pan_valid_target:
    .byte $c5,$22,$26         ; Shared solo pan target.
    mov a, #$01
    .byte $c5,$21,$26,$c5,$25,$26 ; Countdown and original duration.
    jmp vendor_track

vendor_setup_solo_modulation:
    mov a, $2621
    cmp a, #$01
    bne local_solo_onset_done
    mov a, $2625
    cmp a, #$01
    bne local_solo_onset_done
    mov a, $2622
    mov $33, a
    mov a, #$00
    .byte $c5,$21,$26
    mov a, $42
    cmp a, #$C8
    beq local_solo_continuation_pan
    cmp a, #$C9
    bne local_solo_onset_done
    ; A tie and rest do not publish note gains through vendor_play.
local_solo_continuation_pan:
    mov a, $9E
    and a, $9F
    bne local_solo_onset_done  ; A resident effect owns this DSP voice.
    call vendor_publish_volume
local_solo_onset_done:
    jmp vendor_begin_tremolo_note

vendor_start_pan_or_find_origin:
    mov a, $0481+x
    cmp a, #$01
    bne local_poly_pan_find_origin
    ; Return the target as the slope origin as well. The original ramp
    ; setup sees a zero delta and leaves the voice outside its active mask.
    mov a, $0482+x
    mov $33, a
    mov a, $42
    cmp a, #$C8
    beq local_poly_continuation_pan
    cmp a, #$C9
    bne local_poly_pan_unity_origin
local_poly_continuation_pan:
    mov a, $9E
    and a, $9F
    bne local_poly_pan_unity_origin
    call vendor_publish_volume
    mov x, $9A
local_poly_pan_unity_origin:
    mov a, $0482+x
    ret
local_poly_pan_find_origin:
    mov a, $BE
    jmp vendor_poly_pan_origin
