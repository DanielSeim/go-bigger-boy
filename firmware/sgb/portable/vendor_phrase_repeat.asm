; SPDX-License-Identifier: GPL-3.0-or-later
; A counted branch has one countdown. A terminal unconditional
; branch is validated over one complete traversal, then the live player
; replenishes traversal budgets after every timed loop.
.org $1500
vendor_phrase_dispatch:
    mov a, $44
    bne vendor_play_phrase
    mov a, $43
    beq vendor_song_done
    mov $B0, a                ; Phrase command
    call vendor_word           ; Reads and bounds-checks the target word
    mov a, $B0
    cmp a, #$80
    bcc vendor_counted_phrase
    cmp a, #$82
    bcc vendor_bad
    jmp vendor_terminal_loop
vendor_counted_phrase:
    mov a, $B4
    beq vendor_begin_repeat
    mov a, $B2
    cmp a, $20
    bne vendor_bad
    mov a, $B3
    cmp a, $21
    bne vendor_bad
    bra vendor_repeat_known
vendor_begin_repeat:
    ; Validate the entire taken path, including every pattern pointer.
    call vendor_check_counted_target
    mov a, $B0
    mov $B4, a
    mov a, $20
    mov $B2, a
    mov a, $21
    mov $B3, a
    bra vendor_branch_phrase
vendor_repeat_known:
    dec $B4
    bne vendor_branch_phrase
    jmp vendor_phrase
vendor_branch_phrase:
    mov a, $43
    mov $20, a
    mov a, $44
    mov $21, a
    jmp vendor_phrase

vendor_check_counted_target:
    mov a, $43
    .byte $44,$B5             ; EOR A, original phrase-list start.
    and a, #$01
    bne vendor_bad
    mov a, $3D
    bne vendor_record_phrase_done
    mov x, $45
    beq vendor_record_phrase_done
vendor_check_channel_overlap:
    ; A previously visited channel table contains eight two-byte pointers.
    ; Its null channels cannot also serve as phrase-list terminators.
    mov a, $43
    .byte $80,$B5,$00,$5A     ; SETC / SBC A,!$5A00+X
    .byte $2D                 ; PUSH A
    mov a, $44
    .byte $B5,$80,$5A         ; SBC A,!$5A80+X
    bne vendor_check_previous_channel
    .byte $AE                 ; POP A
    cmp a, #$10
    bcc vendor_bad
    bra vendor_next_channel_check
vendor_check_previous_channel:
    .byte $AE                 ; POP A
vendor_next_channel_check:
    .byte $1D                 ; DEC X
    bne vendor_check_channel_overlap
    ret

; Remember the phrase-list address and event cursors during validation.
; An entry with a live repeat counter cannot describe a fresh loop.
vendor_record_phrase:
    mov a, $3D
    bne vendor_record_phrase_done
    mov x, $45
    mov a, $43
    .byte $D5,$00,$5A         ; MOV !$5A00+X,A
    mov a, $44
    .byte $D5,$80,$5A         ; MOV !$5A80+X,A
    mov a, $B4
    bne vendor_record_phrase_skip
    mov a, $22                ; Address just past the pattern's pointer.
    .byte $80                 ; SETC
    .byte $A8,$02             ; SBC A,#$02
    .byte $D5,$00,$58         ; MOV !$5800+X,A
    mov a, $23
    .byte $A8,$00             ; SBC A,#$00
    bra vendor_record_phrase_high
vendor_record_phrase_skip:
    mov a, #$00               ; Outside the score bank, cannot match.
vendor_record_phrase_high:
    .byte $D5,$80,$58         ; MOV !$5880+X,A
    mov a, $AE
    .byte $D5,$00,$59         ; MOV !$5900+X,A
    mov a, $46
    .byte $D5,$80,$59         ; MOV !$5980+X,A
vendor_record_phrase_done:
    ret

vendor_terminal_loop:
    mov a, $B4
    bne vendor_bad
    mov a, $46                ; Each traversal must reach a timed event.
    beq vendor_bad
    mov a, $3D
    bne vendor_replay_terminal_loop
    mov a, $43
    cmp a, $B5
    bne vendor_lookup_loop_target
    mov a, $44
    cmp a, $B6
    bne vendor_lookup_loop_target
    mov a, #$00               ; The root can begin with a branch command.
    bra vendor_save_loop_cursor
vendor_lookup_loop_target:
    mov x, $45
vendor_find_loop_target:
    mov a, $5880+x
    cmp a, $44
    bne vendor_previous_loop_entry
    mov a, $5800+x
    cmp a, $43
    bne vendor_previous_loop_entry
    ; Reject loops where only the introduction contained timed events.
    mov a, $5980+x
    cmp a, $46
    beq vendor_bad
    mov a, $5900+x
vendor_save_loop_cursor:
    .byte $C5,$FF,$59         ; MOV !$59FF,A
    ret
vendor_previous_loop_entry:
    .byte $1D                 ; DEC X
    bne vendor_find_loop_target
    jmp vendor_bad
vendor_replay_terminal_loop:
    mov $28, #$00
    mov $29, #$08
    mov $45, #$00
    mov $46, #$00
    mov a, $59FF
    mov $AE, a                ; Reuse only the loop's solo gate masks.
    jmp vendor_branch_phrase
