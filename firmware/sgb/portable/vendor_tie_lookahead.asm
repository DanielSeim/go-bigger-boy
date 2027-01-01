; SPDX-License-Identifier: GPL-3.0-or-later
; Resolve the solo gate from the next validated timed event. Use private
; direct-page copies of the parser cursor, read budget and call record.
; Skip controls in the solo gate scan. Echo replay shares the same cursor
; and call traversal but applies only F7.
vendor_peek_solo_tie:
    mov $78, #$00
    .byte $ba,$20,$da,$74     ; Next score pointer after the current event.
    mov x, $90                ; Remaining passes through the active call.
    .byte $ba,$91,$da,$76     ; Call target.
    .byte $ba,$93,$da,$2e     ; Return address.
    .byte $ba,$28,$da,$2c     ; Local copy of the remaining checked reads.
local_solo_tie_next:
    call vendor_peek_solo_byte
    beq local_solo_tie_end
    cmp a, #$80
    bcs local_solo_tie_event
    call vendor_peek_solo_byte ; Duration, optionally followed by articulation.
    cmp a, #$80
    bcs local_solo_tie_event
    call vendor_peek_solo_byte
local_solo_tie_event:
    cmp a, #$E0
    bcs local_solo_tie_control
    cmp a, #$C8
    beq local_solo_tie_hold
local_solo_tie_no:
    mov a, #$00
    ret
local_solo_tie_hold:
    mov a, #$01
    ret
local_solo_tie_end:
    cmp x, #$00
    beq local_solo_tie_track_end
    .byte $1D                 ; Zero ends a call iteration before track end.
    beq local_solo_tie_return
    .byte $ba,$76,$da,$74
    bra local_solo_tie_next
local_solo_tie_return:
    .byte $ba,$2e,$da,$74
    bra local_solo_tie_next
local_solo_tie_control:
    cmp a, #$F7
    bne local_skip_tie_control
    bbc0 $78, local_skip_tie_control
    jmp vendor_replay_echo_command
local_skip_tie_control:
    jmp vendor_peek_solo_control

local_solo_tie_track_end:
    bbs0 $78, local_solo_tie_no
    ; A one-tick final event holds until the score terminator releases
    ; it. Keep the articulated gate for longer events and later phrases.
    mov a, $30
    cmp a, #$01
    bne local_solo_tie_no
    .byte $ba,$22,$da,$74     ; Next phrase-list word, not the live cursor.
    call vendor_peek_solo_byte
    bne local_solo_tie_no
    call vendor_peek_solo_byte
    beq local_solo_tie_hold
    bra local_solo_tie_no

vendor_peek_solo_byte:
    .byte $ba,$2c             ; MOVW YA,$2C
    beq local_solo_tie_reject
    .byte $1a,$2c             ; DECW $2C
    mov a, $75
    cmp a, #$2B
    bcc local_solo_tie_reject
    .byte $ba,$74,$5a,$26     ; MOVW YA,$74 / CMPW YA,$26
    bcs local_solo_tie_reject
    .byte $8d,$00,$f7,$74,$3a,$74 ; MOV Y,#0 / MOV A,[$74]+Y / INCW $74
    or a, #$00
    ret
local_solo_tie_reject:
    jmp vendor_bad

; SOLO_LOOKAHEAD_CONTROLS
; Skip the operands of validated E0–FA commands. EF replaces the
; current call frame, just as it does in the live parser.
vendor_peek_solo_control:
    cmp a, #$EF
    beq vendor_peek_solo_call
    cmp a, #$FB
    bcs vendor_bad
    ; This includes F9. Its operands have the same size whether it
    ; attaches to the sounding event or follows another control.
    .byte $4D,$80,$A8,$E0,$5D ; Save the active call count and index the operand table.
    mov a, vendor_solo_control_lengths+x
    mov x, a
    beq local_solo_control_done
local_solo_control_skip:
    call vendor_peek_solo_byte
    .byte $1D                 ; DEC X
    bne local_solo_control_skip
local_solo_control_done:
    .byte $CE                 ; Restore the active call count.
    jmp local_solo_tie_next
; SOLO_LOOKAHEAD_LENGTHS
vendor_solo_control_lengths:
    .byte $01,$01,$02,$03,$00,$01,$02,$01 ; E0–E7
    .byte $02,$01,$01,$03,$00,$01,$02,$03 ; E8–EF
    .byte $01,$03,$03,$00,$01,$03,$00,$03 ; F0–F7
    .byte $03,$03,$01                     ; F8–FA

; SOLO_LOOKAHEAD_CALL
vendor_peek_solo_call:
    call vendor_peek_solo_byte
    mov $76, a
    call vendor_peek_solo_byte
    mov $77, a
    call vendor_peek_solo_byte
    mov x, a
    .byte $ba,$74,$da,$2e,$ba,$76,$da,$74
    jmp local_solo_tie_next
