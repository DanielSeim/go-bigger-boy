; SPDX-License-Identifier: GPL-3.0-or-later
; Silent validation builds a gate mask by timed event index. This handles
; ties reached through the same bounded call/return paths as ordinary notes.
; The concurrent renderer has separate cursors and does not use this table.
; The low 128 indices each retain a flag byte in $5D00–$5D7F.
; Pack the high indices into 16 bytes at $5D90–$5D9F. X is
; preserved, and all eight flags in the byte can be edited independently.
.org $0DF8
vendor_write_upper_tie:
    .byte $4D                 ; PUSH X
    .byte $2D                 ; PUSH A
    call vendor_upper_tie_index
    .byte $AE                 ; POP A
    or a, #$00                ; POP leaves flags unchanged.
    beq local_clear_upper_tie
    mov a, $5D90+x
    or a, $4a
    bra local_store_upper_tie
local_clear_upper_tie:
    mov a, $4a
    .byte $48,$FF             ; EOR A,#$FF
    mov $4a, a
    mov a, $5D90+x
    and a, $4a
local_store_upper_tie:
    .byte $D5,$90,$5D         ; MOV !$5D90+X,A
    .byte $CE                 ; POP X
    ret
vendor_read_upper_tie:
    .byte $4D                 ; PUSH X
    call vendor_upper_tie_index
    mov a, $5D90+x
    and a, $4a
    .byte $CE
    ret
vendor_upper_tie_index:
    ; Bits 6–3 select one of the 16 upper-history bytes.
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
    and a, #$0F
    mov x, a
    ret

.org $2230
vendor_single_index_event:
    mov x, $AE
    inc $AE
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
    .byte $1d                 ; DEC X
    mov a, #$01
    call vendor_write_tie_flag
    jmp vendor_track
vendor_single_play_event:
    cmp x, #$80
    bcs local_read_upper_flag
    mov a, $5D00+x
    bra local_tie_flag_ready
local_read_upper_flag:
    call vendor_read_upper_tie
local_tie_flag_ready:
    mov $AD, a
    call vendor_play
    jmp vendor_track

vendor_play_tie:
    ; A tie updates duration and release timing without touching KON,
    ; the decoder, pitch, instrument, or voice envelope registers.
    call vendor_gate_length
    jmp vendor_wait

vendor_write_tie_flag:
    cmp x, #$80
    bcs local_write_upper_tie
    .byte $D5,$00,$5D         ; MOV !$5D00+X,A
    ret
local_write_upper_tie:
    jmp vendor_write_upper_tie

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
