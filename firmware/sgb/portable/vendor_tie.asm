; SPDX-License-Identifier: GPL-3.0-or-later
; Silent validation builds a gate mask by timed event index. This handles
; ties reached through the same bounded call/return paths as ordinary notes.
; The concurrent renderer has separate cursors and does not use this table.
; Packed masks at $5CF0–$5DAF and $4F50–$4F7F cover 1920 solo events.
; The second span reuses IPL promotion and cleanup space after launch.
; $72:$73 is the next solo event, $AE its current high byte.
; $46/$71 counts up to 4095 events, including concurrent tracks.
; A solo tie still requires a mask bit for its preceding event.
.org $0DF8
vendor_write_tie_flag:
    .byte $4D,$2D             ; PUSH X / PUSH A
    call vendor_try_tie_index
    bcc local_tie_write_present
    jmp local_tie_write_missing
local_tie_write_present:
    call vendor_tie_load
    mov $2B, a
    .byte $AE                 ; POP A
    or a, #$00                ; POP leaves flags unchanged.
    beq local_clear_tie
    mov a, $2B
    or a, $4a
    bra local_store_tie
local_clear_tie:
    mov a, $4a
    .byte $48,$FF             ; EOR A,#$FF
    and a, $2B
local_store_tie:
    call vendor_tie_store
    .byte $CE                 ; POP X
    ret
.org $2230
vendor_single_index_event:
    mov x, $72
    mov a, $73
    mov $AE, a
    .byte $3A,$72             ; INCW $72
    mov a, $3d
    bne vendor_single_play_event
    mov a, #$00
    call vendor_write_tie_flag
    mov a, $42
    cmp a, #$C9
    beq vendor_single_rest
    cmp a, #$C8
    beq vendor_single_tie
    mov $AF, #$01
    call vendor_prepare_pitch_slide
    jmp vendor_track
vendor_single_rest:
    mov $AF, #$00
    jmp vendor_track
vendor_single_tie:
    mov a, $AF
    beq vendor_bad
    call vendor_previous_solo_event
    mov a, #$01
    call vendor_write_tie_flag
    jmp vendor_track
vendor_single_play_event:
    call vendor_read_tie_flag
    mov $AD, a
    call vendor_play
    jmp vendor_track

vendor_play_tie:
    ; A tie updates duration and release timing without touching KON,
    ; the decoder, pitch, instrument, or voice envelope registers.
    call vendor_gate_length
    jmp vendor_wait

.org $1400
vendor_reset_event_cursors:
    mov $71, #$00
    mov $72, #$00
    mov $73, #$00
    ret
vendor_count_timed_event:
    mov a, $71
    cmp a, #$0F               ; Phrase history stores each upper count in a nibble.
    bcc local_count_event
    mov a, $46
    cmp a, #$FF
    bcc local_count_event
    jmp vendor_bad
local_count_event:
    inc $46
    bne local_count_accepted
    inc $71
local_count_accepted:
    ret
vendor_previous_solo_event:
    mov a, x
    bne local_previous_index
    dec $AE
local_previous_index:
    .byte $1D                 ; DEC X
    ret
vendor_tie_index:
    mov a, x
    .byte $2D                 ; PUSH A
    and a, #$07
    mov x, a
    mov a, vendor_voice_bits+x
    mov $4a, a
    .byte $AE                 ; POP A
    lsr a
    lsr a
    lsr a
    mov $2B, a
    mov a, $AE
    xcn a
    asl a
    or a, $2B
    mov x, a
    ret

.org $0E3A
vendor_single_event:
    mov a, $5F
    bne local_single_leading_done
    inc $5F
    mov a, $42
    cmp a, #$C8
    bne local_single_leading_done
    call vendor_convert_leading_tie
local_single_leading_done:
    jmp vendor_single_index_event

.org $0712
vendor_convert_leading_tie:
    ; A tie at the opening of a later pattern consumes a silent slot.
    mov a, $45
    or a, $B3                 ; Bit 1 is set after the loop budget renews.
    lsr a                     ; The first pattern has only bit 0 set.
    beq vendor_bad
    mov $42, #$C9
    ret

.org $0690
vendor_poly_leading_tie:
    ; A tie after a rest inside the pattern still fails validation.
    mov a, $A5
    and a, $9E
    bne vendor_bad
    call vendor_convert_leading_tie
    jmp poly_note_non_tie

.org $11EE
vendor_tie_load:
    cmp x, #$C0
    bcc local_primary_load
    mov a, $4E90+x            ; X=$C0–EF selects $4F50–$4F7F.
    ret
local_primary_load:
    mov a, $5CF0+x
    ret

; The descriptor and cache-cleanup bounds end at $0529. The pan
; records at $0480-$04FF and vibrato records from $0540 stay writable.
.org $052A
vendor_tie_store:
    cmp x, #$C0
    bcc local_primary_store
    .byte $D5,$90,$4E         ; MOV !$4E90+X,A
    ret
local_primary_store:
    .byte $D5,$F0,$5C         ; MOV !$5CF0+X,A
    ret

; Above the live per-voice modulation records and below the solo
; modulation variables at $05F8-$05FE.
.org $05C0
vendor_try_tie_index:
    mov a, $AE
    cmp a, #$07               ; Mask covers indices $0000–$077F.
    bcc local_tie_has_index
    bne local_tie_no_index
    mov a, x
    bmi local_tie_no_index
local_tie_has_index:
    call vendor_tie_index
    clrc
    ret
local_tie_no_index:
    .byte $80                 ; SETC
    ret
local_tie_write_missing:
    ; A late ordinary note needs no marker. A tie beyond the represented
    ; range fails during the silent pass, before any partial playback.
    .byte $AE,$CE             ; POP A / POP X
    or a, #$00
    bne local_late_tie
    ret
local_late_tie:
    jmp vendor_bad
vendor_read_tie_flag:
    .byte $4D                 ; PUSH X
    call vendor_try_tie_index
    bcs local_read_no_tie
    call vendor_tie_load
    and a, $4a
    .byte $CE                 ; POP X
    ret
local_read_no_tie:
    mov a, #$00
    .byte $CE                 ; POP X
    ret
.org $05F8
