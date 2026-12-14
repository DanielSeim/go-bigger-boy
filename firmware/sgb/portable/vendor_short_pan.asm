; SPDX-License-Identifier: GPL-3.0-or-later
; E2 takes its first step at the owning event, after any same-event E1.

vendor_begin_solo_pan:
    .byte $cd,$00             ; X selects the solo pan record.
vendor_queue_solo_mix:
    mov a, $49
    .byte $d5,$80,$5d         ; Timed command, past the 128-entry tie history.
    cmp x, #$00
    bne local_solo_mix_initialize
    cmp a, #$01
    beq local_solo_pan_single_tick
local_solo_mix_initialize:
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
    mov $BE, #$00
    mov $BC, #$00
    .byte $cd,$00
local_solo_mix_onset:
    mov a, $5D80+x
    beq local_solo_next_mixer
    mov a, #$00
    .byte $d5,$80,$5d
    call vendor_mix_step_record
local_solo_next_mixer:
    mov a, x
    clrc
    adc a, #$06
    mov x, a
    mov $BC, a
    cmp x, #$12
    bne local_solo_mix_onset
    mov a, $BE
    beq local_solo_onset_done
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

vendor_mark_mix_change:
    mov x, $BC
    mov a, #$01
    cmp x, #$00
    bne local_mix_mark_change
    asl a
local_mix_mark_change:
    or a, $BE
    mov $BE, a
    ret

vendor_publish_mix_step:
    ; Pan updates the gains on rests too. Preserve the existing rest
    ; silence for changes to song or voice level alone.
    mov a, $42
    cmp a, #$C9
    bne local_mix_check_owner
    mov a, $BE
    and a, #$02
    beq local_mix_publish_done
local_mix_check_owner:
    mov a, $9E
    and a, $9F
    bne local_mix_publish_done
    jmp vendor_publish_volume
local_mix_publish_done:
    ret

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

vendor_step_poly_pan:
    mov a, $0485+x
    clrc
    adc a, $0486+x
    .byte $d5,$85,$04
    mov a, $2707+x
    adc a, $0487+x
    jmp vendor_bound_pan

vendor_apply_poly_pan_onset:
    mov a, $5C
    or a, $9E
    mov $5C, a
    mov a, $0483+x
    .byte $9c,$d5,$83,$04
    mov a, $33
    .byte $d5,$07,$27
    call vendor_step_poly_pan
    mov $33, a
    mov a, $42
    cmp a, #$C8
    beq local_publish_poly_pan_onset
    cmp a, #$C9
    bne local_poly_pan_onset_done
local_publish_poly_pan_onset:
    mov a, $9E
    and a, $9F
    bne local_poly_pan_onset_done
    call vendor_publish_volume
    mov x, $9A
local_poly_pan_onset_done:
    ret
