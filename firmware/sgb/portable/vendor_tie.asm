; SPDX-License-Identifier: GPL-3.0-or-later
; Silent validation builds a gate mask by timed event index. This handles
; ties reached through the same bounded call/return paths as ordinary notes.
; The concurrent renderer has separate cursors and does not use this table.
; The 512-byte mask covers the first 4096 solo events. Its eight spans
; avoid live voice state and the sample region. The $0100-$019F range
; leaves 80 bytes below the initial stack pointer of $EF. Score calls
; use bounded data records rather than recursing on the SPC stack.
; $72:$73 is the next solo event, $AE its current high byte.
; $46/$71 counts timed events across all tracks. The 8192-byte read
; budget bounds that count independently of the solo gate mask.
.org $0DF8
vendor_write_tie_flag:
    .byte $4D,$6D,$2D         ; PUSH X / PUSH Y / PUSH A
    mov a, $AE
    cmp a, #$10
    bcc local_write_tie_bit
    jmp vendor_write_beyond_tie_map
local_write_tie_bit:
    call vendor_tie_address
    .byte $F7,$2C             ; MOV A,[$2C]+Y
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
    .byte $D7,$2C             ; MOV [$2C]+Y,A
    .byte $EE,$CE             ; POP Y / POP X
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
vendor_count_timed_event:
    inc $46
    bne local_count_accepted
    inc $71
local_count_accepted:
    jmp vendor_mark_phrase_progress
vendor_write_beyond_tie_map:
    .byte $AE,$EE,$CE         ; POP A / POP Y / POP X
    or a, #$00
    beq local_skip_gate_store ; An ordinary event needs no gate entry.
    jmp vendor_bad            ; A held gate beyond the map must reject before playback.
local_skip_gate_store:
    ret
vendor_read_tie_flag:
    mov a, $AE
    cmp a, #$10
    bcc vendor_read_mapped_tie_flag
    mov a, #$00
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
    xcn a                     ; The high cursor nibble is in bits 7-4.
    asl a                     ; Drops bit 7 and multiplies the rest by 32.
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
vendor_read_mapped_tie_flag:
    .byte $4D,$6D             ; PUSH X / PUSH Y
    call vendor_tie_address
    .byte $F7,$2C             ; MOV A,[$2C]+Y
    and a, $4a
    .byte $EE,$CE             ; POP Y / POP X
    ret

.org $052A
; Base plus Y, in cursor order. Y runs over two 256-byte halves.
; $4F10-$4F7F, $4F90-$4FDF, $5D90-$5DAF, $0100-$011F,
; $0120-$019F, $4DB0-$4DFF, $4B80-$4B8F, $4C10-$4C2F.
; $4F00-$4F09 is the last indexed voice-gain record ($4E90+$70).
; In the portable driver, documented sample data at $4DB0 is remapped
; to $5DB0 and higher. Non-vendor uploads invalidate the driver.
vendor_tie_bases_low:
    .byte $10,$20,$D0,$20,$20,$30,$B0,$30
vendor_tie_bases_high:
    .byte $4F,$4F,$5C,$00,$01,$4D,$4A,$4B

.org $05C0
vendor_tie_address:
    call vendor_tie_index     ; Supplies the bit in $4A and byte in X.
    .byte $7D,$FD             ; MOV A,X / MOV Y,A
    mov a, $AE
    and a, #$08
    bne local_upper_tie_spans
    mov a, #$00
    cmp x, #$70
    bcc local_tie_pointer
    .byte $BC                 ; INC A
    cmp x, #$C0
    bcc local_tie_pointer
    .byte $BC                 ; INC A
    cmp x, #$E0
    bcc local_tie_pointer
    .byte $BC                 ; INC A
    bra local_tie_pointer
local_upper_tie_spans:
    mov a, #$04
    cmp x, #$80
    bcc local_tie_pointer
    .byte $BC                 ; INC A
    cmp x, #$D0
    bcc local_tie_pointer
    .byte $BC                 ; INC A
    cmp x, #$E0
    bcc local_tie_pointer
    .byte $BC                 ; INC A
local_tie_pointer:
    jmp vendor_load_tie_base
.org $05F8
