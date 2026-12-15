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
    .byte $80,$B5,$6F,$5A     ; SETC / SBC A,!$5A6F+X
    .byte $2D                 ; PUSH A
    mov a, $44
    .byte $B5,$5F,$5B         ; SBC A,!$5B5F+X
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

; Five 80-entry histories occupy $5A70–$5BFF. The remainder
; use gaps between the mixer and tremolo state.
; X starts at one, just past each indexed operand.
vendor_record_phrase:
    mov a, $3D
    bne vendor_record_phrase_done
    mov x, $45
    mov a, $43
    .byte $D5,$6F,$5A         ; Channel table address low, $5A70–$5ABF.
    mov a, $44
    .byte $D5,$5F,$5B         ; Channel table address high, $5B60–$5BAF.
    mov a, $B4
    .byte $D5,$0F,$5B         ; Countdown, $5B10–$5B5F.
    mov a, $22                ; Address just past the pattern's pointer.
    .byte $80                 ; SETC
    .byte $A8,$02             ; SBC A,#$02
    .byte $D5,$AF,$5B         ; Phrase-list address low, $5BB0–$5BFF.
    mov a, $23
    .byte $A8,$00             ; SBC A,#$00
    .byte $D5,$9F,$5C         ; Phrase-list address high, $5CA0–$5CEF.
    mov a, $72
    .byte $D5,$BF,$5A         ; Solo event cursor, $5AC0–$5B0F.
    mov a, $46
    .byte $D5,$FF,$4E         ; Timed events so far, $4F00–$4F4F.
    mov a, $73
    xcn a
    or a, $71
    .byte $D5,$8F,$4F         ; Both upper counters, $4F90–$4FDF.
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
    mov a, $5D8E
    cmp a, $43
    bne vendor_repeat_not_cyclic
    mov a, $5D8F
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
    call vendor_require_loop_progress
    mov a, $43
    .byte $C5,$8E,$5D
    mov a, $44
    .byte $C5,$8F,$5D
    mov a, $B4
    mov $B2, a
    bra vendor_save_loop_cursor
vendor_repeat_not_cyclic:
    jmp vendor_branch_phrase

vendor_terminal_loop:
    mov a, $B4
    bne vendor_bad
    mov a, $46                ; Each traversal must reach a timed event.
    or a, $71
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
    .byte $C5,$90,$5D         ; Loop cursor high byte.
    bra vendor_save_loop_low
vendor_lookup_loop_target:
    call vendor_find_phrase_state
    bcc vendor_bad
    ; Reject loops where only the introduction contained timed events.
    call vendor_require_loop_progress
    bra vendor_save_loop_cursor
vendor_save_loop_low:
    .byte $C5,$8D,$5D         ; Retained solo loop cursor, after the pending fades.
    ret
vendor_save_loop_cursor:
    jmp vendor_save_wide_loop_cursor

vendor_find_phrase_state:
    mov x, $45
    beq vendor_no_loop_target
vendor_find_loop_target:
    mov a, $5B0F+x
    cmp a, $B4
    bne vendor_previous_loop_entry
    mov a, $5C9F+x
    cmp a, $44
    bne vendor_previous_loop_entry
    mov a, $5BAF+x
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

.org $1460
vendor_require_loop_progress:
    mov a, $4EFF+x
    cmp a, $46
    bne local_loop_progressed
    mov a, $4F8F+x
    and a, #$0F
    cmp a, $71
    beq vendor_bad
local_loop_progressed:
    ret

vendor_save_wide_loop_cursor:
    mov a, $4F8F+x
    xcn a
    and a, #$0F
    .byte $C5,$90,$5D
    mov a, $5ABF+x
    jmp vendor_save_loop_low

.org $14E6
vendor_reset_loop_budget:
    mov a, #$00
    mov $28, a
    mov $45, a
    mov $46, a
    mov $71, a
    mov $29, #$20             ; Same 8 KiB read budget as a fresh score.
    .byte $22,$B3             ; SET1 $B3.1, allowing a leading tie after budget renewal.
    mov a, $5D8D
    mov $72, a                ; Reuse only the loop's solo gate masks.
    mov a, $5D90
    mov $73, a
    ret
