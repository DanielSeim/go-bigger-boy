; SPDX-License-Identifier: GPL-3.0-or-later
; Counted branches share one countdown. The silent pass recognizes
; a repeating phrase address and countdown, then the live pass renews
; traversal budgets only at that proven timed loop boundary.
.org $14FF                    ; Ends at the pattern-boundary entry at $1550.
vendor_phrase_dispatch:
    mov a, $44
    bne vendor_play_phrase
    mov a, $43
    beq vendor_song_done
    mov $B0, a                ; Phrase command
    call vendor_word           ; Reads and bounds-checks the target word
    mov a, $B0
    cmp a, #$81               ; $80 is the last finite repeat count.
    bcc local_counted_phrase
    jmp vendor_terminal_loop

vendor_narrow_save_cursor:
    ; A finite repeat begun with narrow history can cross pattern 255.
    .byte $BA,$20,$DA,$04     ; Record the checked command's end.
    jmp vendor_counted_loop
local_counted_phrase:
    mov a, $B4
    beq local_begin_repeat
    dec $B4
    bne local_take_repeat
    jmp vendor_phrase
local_take_repeat:
    jmp vendor_counted_loop
local_begin_repeat:
    .byte $FA,$B0,$B4         ; MOV $B4,$B0
    jmp vendor_first_counted_loop
vendor_branch_phrase:
    .byte $BA,$43,$DA,$20     ; MOVW YA,$43 / MOVW $20,YA
    jmp vendor_phrase

local_check_wide_counted_cycle:
    beq local_wide_counted_linear
    ; A second visit with an inactive countdown on entry repeats the
    ; same immutable command, reloaded count and target.
    .byte $BA,$20,$5A,$04     ; MOVW YA,$20 / CMPW YA,$04
    bne local_wide_counted_branch
    jmp vendor_finish_wide_counted_cycle
local_wide_counted_linear:
    jmp vendor_check_wide_counted
local_wide_counted_branch:
    bcs local_wide_counted_linear
    jmp vendor_check_repeat_predecessor

vendor_check_counted_target:
    mov a, $43
    .byte $44,$B5             ; EOR A, original phrase-list start.
    and a, #$01
    bne local_bad_counted_target
    mov a, $3D
    bne local_record_phrase_done
    mov x, $45
    beq local_record_phrase_done
local_check_channel_overlap:
    ; A previously visited channel table contains eight two-byte pointers.
    ; Its null channels cannot also serve as phrase-list terminators.
    ; Read its pointer from the already validated phrase word.
    mov a, $5B7F+x
    mov $2C, a
    mov a, $5C7E+x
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
    bcc local_bad_counted_target
    bra vendor_next_channel_check
local_check_previous_channel:
    .byte $AE                 ; POP A
vendor_next_channel_check:
    .byte $1D                 ; DEC X
    bne local_check_channel_overlap
    ret
local_bad_counted_target:
    jmp vendor_bad

; There are 255 entries in each address plane. X is the one-based index.
; The countdown plane reuses the finished IPL copier and unused RAM below
; the installed sample area. See vendor_phrase_countdown_address.
vendor_record_phrase:
    mov a, $AE
    bne local_record_phrase_done
    mov a, $3D
    bne local_record_phrase_done
    mov x, $45
    call vendor_phrase_countdown_address
    mov a, $B4
    .byte $D7,$2C             ; MOV [$2C]+Y,A.
    mov a, $E8                ; Address of the current phrase word.
    .byte $D5,$7F,$5B         ; Phrase-list address low, $5B80–$5C7E.
    mov a, $E9
    .byte $D5,$7E,$5C         ; Phrase-list address high, $5C7F–$5D7D.
local_record_phrase_done:
    ret

vendor_counted_loop:
    mov a, $AE
    bne vendor_check_wide_repeat_cursor
    call vendor_check_counted_target
    mov a, $3D
    beq local_validate_counted_loop
    mov a, $B2
    beq local_repeat_not_cyclic
    cmp a, $B4
    bne local_repeat_not_cyclic
    .byte $BA,$43,$5A,$E2      ; MOVW YA,$43 / CMPW YA,$E2 (narrow loop entry).
    bne local_repeat_not_cyclic
    ; Only the second and later arrivals renew the loop budget.
    mov a, $B3
    bne local_replay_terminal_loop
    inc $B3
    jmp vendor_branch_phrase
local_validate_counted_loop:
    .byte $82,$B3             ; SET1 $B3.4: narrow validation took a branch.
    call vendor_find_phrase_state
    bcc local_repeat_not_cyclic
    call vendor_require_loop_progress
    .byte $BA,$43,$DA,$E2      ; MOVW YA,$43 / MOVW $E2,YA.
    .byte $FA,$B4,$B2          ; MOV $B2,$B4.
    ret
local_repeat_not_cyclic:
    jmp vendor_branch_phrase

vendor_terminal_loop:
    mov a, $B4
    bne local_bad_terminal_loop
    mov a, $46                ; Each traversal must reach a timed event.
    or a, $71
    beq local_bad_terminal_loop
    mov a, $3D
    bne local_replay_terminal_loop
    .byte $BA,$43,$5A,$B5      ; MOVW YA,$43 / CMPW YA,$B5 (root).
    bne local_lookup_loop_target
    ret                       ; The root can begin with a branch command.
local_lookup_loop_target:
    jmp vendor_check_terminal_target
local_bad_terminal_loop:
    jmp vendor_bad

vendor_find_phrase_state:
    mov x, $45
    beq local_no_loop_target
local_find_loop_target:
    call vendor_phrase_countdown_address
    .byte $F7,$2C             ; MOV A,[$2C]+Y.
    cmp a, $B4
    bne local_previous_loop_entry
    mov a, $5C7E+x
    cmp a, $44
    bne local_previous_loop_entry
    mov a, $5B7F+x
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
    mov $AE, #$00
    jmp vendor_branch_phrase

; Map the countdown index to one of three RAM spans. The two bytes at
; $2C are scratch during validation. Y gets the unchanged one-based X.
vendor_phrase_countdown_address:
    .byte $7D,$FD             ; MOV A,X / MOV Y,A.
    cmp x, #$71
    bcc local_countdown_first
    cmp x, #$C1
    bcc local_countdown_second
    mov $2C, #$EF             ; $4DB0–$4DEE.
    mov $2D, #$4C
    ret
local_countdown_first:
    mov $2C, #$0F             ; $4F10–$4F7F, retired IPL copier.
    bra local_countdown_page
local_countdown_second:
    mov $2C, #$1F             ; $4F90–$4FDF.
local_countdown_page:
    mov $2D, #$4F
    ret

.org $052A
vendor_count_phrase:
    mov a, $45
    bne local_phrase_low_ready
    inc $AE                   ; Add the high byte on low-byte wrap.
local_phrase_low_ready:
    jmp vendor_record_phrase

.org $1409
vendor_check_terminal_target:
    mov a, $AE
    bne local_terminal_linear_history
    call vendor_find_phrase_state
    bcc local_terminal_bad
    jmp vendor_require_loop_progress
local_terminal_linear_history:
    ; A terminal branch may replay the preceding finite repeat from a
    ; known phrase in its interval, or repeat the following linear suffix.
    call vendor_validate_wide_segment
vendor_check_linear_target:
    .byte $BA,$43,$5A,$B5      ; MOVW YA,$43 / CMPW YA,$B5 (root).
    bcc local_terminal_bad
    .byte $5A,$2A             ; CMPW YA,$2A (exclusive timed end).
    bcs local_terminal_bad
    .byte $44,$B5             ; EOR A,$B5 (root alignment).
    and a, #$01
    bne local_terminal_bad
    ret
local_terminal_bad:
    jmp vendor_bad

.org $142D
vendor_check_wide_repeat_cursor:
    .byte $BA,$20,$5A,$04      ; MOVW YA,$20 / CMPW YA,$04 (repeat cursor).
    bne local_check_crossed_repeat
    jmp vendor_branch_phrase

local_check_crossed_repeat:
    bcs local_terminal_bad
    jmp vendor_check_repeat_mode

.org $1460
vendor_require_loop_progress:
    .byte $7D,$65,$f5,$4f     ; MOV A,X / CMP A,!$4FF5
    bcc local_loop_progressed
    bne vendor_bad
local_loop_progressed:
    ret

.org $226B
vendor_check_wide_counted:
    call vendor_validate_wide_segment
    bbs0 $3D, local_replay_wide_counted
    call vendor_check_linear_target
local_replay_wide_counted:
    jmp vendor_store_wide_repeat

vendor_validate_wide_segment:
    ; A branch can re-enter the current repeat or an earlier disjoint
    ; interval in the bounded history. Budget renewal preserves it.
    bbc4 $B3, local_wide_unbranched
    jmp vendor_retry_wide_history
local_wide_unbranched:
    bbc2 $B3, local_wide_segment_ready
    jmp vendor_check_wide_segment
local_wide_segment_ready:
    ret

.org $1473
vendor_store_wide_repeat:
    call vendor_update_repeat_history
    .byte $42,$B3             ; SET1 $B3.2: a wide counted command was admitted.
    ; The retired cache cleanup uses $04–$07 before the score driver runs.
    .byte $BA,$20,$DA,$04     ; MOVW YA,$20 / MOVW $04,YA (command end).
    jmp vendor_store_wide_repeat_target

.org $14E6
vendor_reset_loop_budget:
    mov a, #$00
    .byte $FD,$DA,$45         ; MOV Y,A / MOVW $45,YA: reset phrase and event counts.
    mov $71, a
    .byte $8D,$41,$DA,$28     ; MOV Y,#$41 / MOVW $28,YA: restore the 16,640-read budget.
    .byte $12,$EE             ; CLR1 $EE.0: the next traversal can admit a finite call.
    .byte $22,$B3             ; SET1 $B3.1, allowing a leading tie after budget renewal.
    ret

.org $14F6
vendor_finish_empty_table:
    ; End both passes here. Later words are outside the effective song.
    ret

vendor_check_wide_counted_cycle:
    mov a, $B3
    and a, #$04               ; The cursor must belong to this traversal.
    jmp local_check_wide_counted_cycle

.org $05DB
vendor_load_solo_track:
    mov x, $9A
    mov a, $2680+x
    mov $24, a
    mov a, $2681+x
    mov $25, a
    jmp vendor_select_solo_renderer

vendor_compare_wide_segment:
    .byte $BA,$43,$5A,$04     ; MOVW YA,$43 / CMPW YA,$04 (next segment).
    bcs local_wide_segment_compared
    jmp vendor_compare_prior_repeat_target
local_wide_segment_compared:
    ret

.org $0715
vendor_first_counted_loop:
    mov a, $AE
    beq local_first_counted_narrow
    jmp vendor_check_wide_counted_cycle
local_first_counted_narrow:
    jmp vendor_narrow_save_cursor

.org $0533
vendor_check_repeat_mode:
    ; Only wide validation records the addresses of crossed predecessors.
    bbc2 $B3, local_unadmitted_wide_repeat
    jmp vendor_check_repeat_predecessor
local_unadmitted_wide_repeat:
    jmp vendor_bad

.org $037F
vendor_replay_wide_counted:
    ; Keep the wide traversal phase and match this command each pass.
    call vendor_reset_loop_budget
    jmp vendor_renew_wide_reads

.org $1A89
vendor_store_wide_repeat_target:
    .byte $BA,$43,$DA,$06     ; MOVW YA,$43 / MOVW $06,YA (branch target).
    jmp vendor_save_repeat_start


; REPEAT_EXTENSION
vendor_save_repeat_start:
    .byte $BA,$E8,$DA,$E4     ; MOVW YA,$E8 / MOVW $E4,YA (command start).
    jmp vendor_branch_phrase

vendor_refill_repeat_reads:
    ; A crossed predecessor can bring the traversal beyond the linear
    ; budget. Allow one refill before the closing repeat is proven.
    .byte $73,$B3,$03          ; BBC $B3.3, +3: no crossing allowance yet.
    jmp vendor_branch_phrase
    .byte $62,$B3              ; SET1 $B3.3.
vendor_renew_wide_reads:
    ; Renew on the already proven command/cursor cycle as well. A
    ; finite command does not replenish the budget when revisited.
    mov $29, #$FF             ; Renew the bounded wide traversal allowance.
    jmp vendor_branch_phrase

; REPEAT_HISTORY_CODE
vendor_update_repeat_history:
    .byte $53,$B3,$02          ; BBC $B3.2, +2: no earlier repeat admitted.
    bra vendor_record_repeat_predecessor
    .byte $CD,$00             ; MOV X,#0.
    mov a, #$00
local_clear_repeat_history:
    .byte $D5,$80,$5B,$D5,$80,$5C,$3D ; MOV !bitmap+X,A on each plane / INC X.
    bne local_clear_repeat_history
    ; The first wide command gets a bounded allowance for a finite
    ; traversal before a crossing can be reached or a cycle proven.
    mov $29, #$FF
    ret

; One bit per aligned command start in the 8 KiB score window. Only
; commands admitted on this pass may be used as predecessor boundaries.
vendor_record_repeat_predecessor:
    .byte $BA,$E4,$DA,$2C     ; Previous command start.
    call vendor_get_repeat_bit
    or a, $4A
    bcs local_store_high_bitmap
    .byte $D5,$80,$5B         ; MOV !$5B80+X,A.
    ret
local_store_high_bitmap:
    .byte $D5,$80,$5C         ; MOV !$5C80+X,A.
    ret

; A is the byte, X is its index and C selects the upper plane. $4A
; holds the mask. Only callers pass checked, aligned score addresses.
vendor_get_repeat_bit:
    mov a, $2C
    lsr a
    and a, #$07
    mov x, a
    mov a, vendor_repeat_masks+x
    mov $4A, a
    mov a, $2C
    xcn a
    and a, #$0F
    mov $4B, a
    mov a, $2D
    cmp a, #$3B               ; One plane per sixteen score pages.
    xcn a
    and a, #$F0
    or a, $4B
    mov x, a
    bcs local_read_high_bitmap
    mov a, $5B80+x
    ret
local_read_high_bitmap:
    mov a, $5C80+x
    ret

vendor_compare_prior_repeat_target:
    .byte $5A,$06             ; CMPW YA,$06 (repeat entry).
    bcc local_find_repeat_interval
    .byte $5A,$E4,$ED         ; CMPW YA,$E4 / NOTC.
    ret

local_find_repeat_interval:
    .byte $BA,$06,$DA,$2E     ; Entry of the following interval.
    .byte $BA,$E4,$DA,$2C     ; Scan down from the current repeat command.
local_check_repeat_interval:
    .byte $1A,$2C,$1A,$2C     ; Previous aligned word.
    .byte $BA,$2C,$5A,$B5     ; Stop before the phrase-list root.
    bcc local_unknown_repeat_target
    call vendor_get_repeat_bit
    and a, $4A
    beq local_check_repeat_interval
    mov a, #$FC
    .byte $8D,$FF,$7A,$2E     ; MOV Y,#$FF / ADDW YA,$2E.
    .byte $5A,$2C             ; Following entry minus four must cover the command start.
    bcc local_unknown_repeat_target
    .byte $8D,$02,$F7,$2C     ; Read the immutable checked operand.
    mov $2E, a
    .byte $FC,$F7,$2C
    mov $2F, a
    .byte $BA,$43,$5A,$2E     ; Target inside this repeat or an earlier one?
    bcc local_check_repeat_interval
    .byte $5A,$2C,$ED         ; Target must precede the command.
    ret
local_unknown_repeat_target:
    clrc
    ret

vendor_check_repeat_end:
    call vendor_get_repeat_bit
    jmp vendor_finish_repeat_history_check

; REPEAT_GAPS
.org $15ED
vendor_repeat_masks:
    .byte $01,$02,$04,$08,$10,$20,$40,$80

.org $2475
vendor_finish_wide_counted_cycle:
    .byte $13,$3D,$03          ; BBC $3D.0, +3: silent validation pass.
    jmp vendor_replay_wide_counted
    ret

.org $236D
vendor_finish_repeat_history_check:
    and a, $4A
    beq local_bad_repeat_cursor
    jmp vendor_refill_repeat_reads

.org $2357
local_bad_repeat_cursor:
    jmp vendor_bad

.org $28F8
vendor_check_repeat_predecessor:
    .byte $BA,$E8,$DA,$2C     ; Checked start of the command just read.
    jmp vendor_check_repeat_end

.org $147F
vendor_check_wide_segment:
    call vendor_compare_wide_segment
    jmp vendor_finish_wide_segment

.org $1490
vendor_finish_wide_segment:
    bcc local_terminal_bad
    ret

; WIDE_RETRY
.org $5B56
vendor_retry_wide_history:
    ; A late command reached after narrow branches needs the interval map
    ; from the start. Restart the silent pass once, with wide checks active
    ; on the earliest command. The live pass then follows that same path.
    .byte $02,$B3             ; SET1 $B3.0: retain wide mode through both passes.
    .byte $CD,$EF,$BD         ; MOV X,#$EF / MOV SP,X. Discard the silent pass.
    jmp vendor_validate_score
