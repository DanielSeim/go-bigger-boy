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
    bne local_record_phrase_done
    mov x, $45
    beq local_record_phrase_done
local_check_channel_overlap:
    ; A previously visited channel table contains eight two-byte pointers.
    ; Its null channels cannot also serve as phrase-list terminators.
    ; Read its pointer from the already validated phrase word.
    mov a, $5A8F+x
    mov $2C, a
    mov a, $5B0F+x
    mov $2D, a
    .byte $8D,$00             ; MOV Y,#0
    mov a, $43
    .byte $80,$B7,$2C         ; SETC / SBC A,[$2C]+Y
    .byte $2D                 ; PUSH A
    .byte $FC                 ; INC Y
    mov a, $44
    .byte $B7,$2C             ; SBC A,[$2C]+Y
    bne local_check_previous_channel
    .byte $AE                 ; POP A
    cmp a, #$10
    bcc vendor_bad
    bra vendor_next_channel_check
local_check_previous_channel:
    .byte $AE                 ; POP A
vendor_next_channel_check:
    .byte $1D                 ; DEC X
    bne local_check_channel_overlap
    ret

; Three 128-entry histories fill $5A90–$5C0F. Both solo cursor bytes
; occupy $5C90–$5D8F.
; The last timed phrase index is enough to detect loop progress.
; X starts at one, just past each indexed operand.
vendor_record_phrase:
    mov a, $3D
    bne local_record_phrase_done
    mov x, $45
    mov a, $B4
    .byte $D5,$8F,$5B         ; Countdown, $5B90–$5C0F.
    mov a, $22                ; Address just past the pattern's pointer.
    .byte $80                 ; SETC
    .byte $A8,$02             ; SBC A,#$02
    .byte $D5,$8F,$5A         ; Phrase-list address low, $5A90–$5B0F.
    mov a, $23
    .byte $A8,$00             ; SBC A,#$00
    .byte $D5,$0F,$5B         ; Phrase-list address high, $5B10–$5B8F.
    mov a, $72
    .byte $D5,$8F,$5C         ; Solo event cursor low, $5C90–$5D0F.
    mov a, $73
    .byte $D5,$0F,$5D         ; Solo event cursor high, $5D10–$5D8F.
local_record_phrase_done:
    ret

vendor_counted_loop:
    call vendor_check_counted_target
    mov a, $3D
    beq local_validate_counted_loop
    mov a, $B2
    beq local_repeat_not_cyclic
    cmp a, $B4
    bne local_repeat_not_cyclic
    mov a, $4FEE
    cmp a, $43
    bne local_repeat_not_cyclic
    mov a, $4FEF
    cmp a, $44
    bne local_repeat_not_cyclic
    ; Only the second and later arrivals renew the loop budget.
    mov a, $B3
    bne local_replay_terminal_loop
    inc $B3
    jmp vendor_branch_phrase
local_validate_counted_loop:
    call vendor_find_phrase_state
    bcc local_repeat_not_cyclic
    call vendor_require_loop_progress
    mov a, $43
    .byte $C5,$ee,$4f
    mov a, $44
    .byte $C5,$ef,$4f
    mov a, $B4
    mov $B2, a
    bra vendor_save_loop_cursor
local_repeat_not_cyclic:
    jmp vendor_branch_phrase

vendor_terminal_loop:
    mov a, $B4
    bne vendor_bad
    mov a, $46                ; Each traversal must reach a timed event.
    or a, $71
    beq vendor_bad
    mov a, $3D
    bne local_replay_terminal_loop
    mov a, $43
    cmp a, $B5
    bne local_lookup_loop_target
    mov a, $44
    cmp a, $B6
    bne local_lookup_loop_target
    mov a, #$00               ; The root can begin with a branch command.
    .byte $C5,$f0,$4f         ; Loop cursor high byte.
    bra vendor_save_loop_low
local_lookup_loop_target:
    call vendor_find_phrase_state
    bcc vendor_bad
    ; Reject loops where only the introduction contained timed events.
    call vendor_require_loop_progress
    bra vendor_save_loop_cursor
vendor_save_loop_low:
    .byte $C5,$ed,$4f         ; Retained solo loop cursor, after the pending fades.
    ret
vendor_save_loop_cursor:
    jmp vendor_save_wide_loop_cursor

vendor_find_phrase_state:
    mov x, $45
    beq local_no_loop_target
local_find_loop_target:
    mov a, $5B8F+x
    cmp a, $B4
    bne local_previous_loop_entry
    mov a, $5B0F+x
    cmp a, $44
    bne local_previous_loop_entry
    mov a, $5A8F+x
    cmp a, $43
    bne local_previous_loop_entry
    .byte $80                 ; SETC
    ret
local_previous_loop_entry:
    .byte $1D                 ; DEC X
    bne local_find_loop_target
local_no_loop_target:
    clrc
    ret
local_replay_terminal_loop:
    call vendor_reset_loop_budget
    jmp vendor_branch_phrase

.org $1460
vendor_require_loop_progress:
    .byte $7D,$65,$f5,$4f     ; MOV A,X / CMP A,!$4FF5
    bcc local_loop_progressed
    bne vendor_bad
local_loop_progressed:
    ret

vendor_save_wide_loop_cursor:
    mov a, $5D0F+x
    .byte $C5,$f0,$4f
    mov a, $5C8F+x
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
    mov a, $4FED
    mov $72, a                ; Reuse only the loop's solo gate masks.
    mov a, $4FF0
    mov $73, a
    ret
