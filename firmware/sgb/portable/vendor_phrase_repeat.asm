; SPDX-License-Identifier: GPL-3.0-or-later
; Counted branches share one countdown. The silent pass recognizes
; a repeating phrase address and countdown, then the live pass renews
; traversal budgets only at that proven timed loop boundary.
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
    dec $B4
    beq vendor_repeat_done
    bra vendor_take_repeat
vendor_begin_repeat:
    mov a, $B0
    mov $B4, a
vendor_take_repeat:
    jmp vendor_counted_loop
vendor_repeat_done:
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

; Remember the phrase-list address, countdown and event cursors at
; the start of each validated pattern.
vendor_record_phrase:
    mov a, $3D
    bne vendor_record_phrase_done
    mov x, $45
    mov a, $43
    .byte $D5,$00,$5A         ; MOV !$5A00+X,A
    mov a, $44
    .byte $D5,$80,$5A         ; MOV !$5A80+X,A
    mov a, $B4
    .byte $D5,$00,$5B         ; MOV !$5B00+X,A
    mov a, $22                ; Address just past the pattern's pointer.
    .byte $80                 ; SETC
    .byte $A8,$02             ; SBC A,#$02
    .byte $D5,$80,$5B         ; MOV !$5B80+X,A
    mov a, $23
    .byte $A8,$00             ; SBC A,#$00
    .byte $D5,$40,$5B         ; MOV !$5B40+X,A
    mov a, $AE
    .byte $D5,$00,$59         ; MOV !$5900+X,A
    mov a, $46
    .byte $D5,$80,$59         ; MOV !$5980+X,A
vendor_record_phrase_done:
    ret

vendor_counted_loop:
    call vendor_check_counted_target
    mov a, $3D
    beq vendor_validate_counted_loop
    mov a, $B2
    beq vendor_repeat_not_cyclic
    cmp a, $B4
    bne vendor_repeat_not_cyclic
    mov a, $5BFE
    cmp a, $43
    bne vendor_repeat_not_cyclic
    mov a, $5BFF
    cmp a, $44
    bne vendor_repeat_not_cyclic
    ; Only the second and later arrivals renew the loop budget.
    mov a, $B3
    bne vendor_replay_terminal_loop
    inc $B3
    jmp vendor_branch_phrase
vendor_validate_counted_loop:
    call vendor_find_phrase_state
    bcc vendor_repeat_not_cyclic
    mov a, $5980+x
    cmp a, $46
    beq vendor_bad
    mov a, $43
    .byte $C5,$FE,$5B         ; MOV !$5BFE,A
    mov a, $44
    .byte $C5,$FF,$5B         ; MOV !$5BFF,A
    mov a, $B4
    mov $B2, a
    mov a, $5900+x
    jmp vendor_save_loop_cursor
vendor_repeat_not_cyclic:
    jmp vendor_branch_phrase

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
    call vendor_find_phrase_state
    bcc vendor_bad
    ; Reject loops where only the introduction contained timed events.
    mov a, $5980+x
    cmp a, $46
    beq vendor_bad
    mov a, $5900+x
vendor_save_loop_cursor:
    .byte $C5,$FF,$59         ; MOV !$59FF,A
    ret

vendor_find_phrase_state:
    mov x, $45
    beq vendor_no_loop_target
vendor_find_loop_target:
    mov a, $5B00+x
    cmp a, $B4
    bne vendor_previous_loop_entry
    mov a, $5B40+x
    cmp a, $44
    bne vendor_previous_loop_entry
    mov a, $5B80+x
    cmp a, $43
    bne vendor_previous_loop_entry
    .byte $80                 ; SETC
    ret
vendor_previous_loop_entry:
    .byte $1D                 ; DEC X
    bne vendor_find_loop_target
vendor_no_loop_target:
    clrc
    ret
vendor_replay_terminal_loop:
    call vendor_reset_loop_budget
    jmp vendor_branch_phrase
vendor_reset_loop_budget:
    mov $28, #$00
    mov $29, #$08
    mov $45, #$00
    mov $46, #$00
    .byte $22,$B3             ; SET1 $B3.1, allowing a leading tie after budget renewal.
    mov a, $59FF
    mov $AE, a                ; Reuse only the loop's solo gate masks.
    ret
