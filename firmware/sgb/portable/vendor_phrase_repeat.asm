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
    cmp a, #$80
    bcc local_counted_phrase
    cmp a, #$82
    bcc vendor_bad
    jmp vendor_terminal_loop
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
    bne vendor_bad
    mov a, $3D
    bne local_record_phrase_done
    mov x, $45
    beq local_record_phrase_done
local_check_channel_overlap:
    ; A previously visited channel table contains eight two-byte pointers.
    ; Its null channels cannot also serve as phrase-list terminators.
    ; Read its pointer from the already validated phrase word.
    mov a, $5B1F+x
    mov $2C, a
    mov a, $5C1E+x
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
    .byte $D5,$1F,$5B         ; Phrase-list address low, $5B20–$5C1E.
    mov a, $E9
    .byte $D5,$1E,$5C         ; Phrase-list address high, $5C1F–$5D1D.
local_record_phrase_done:
    ret

vendor_counted_loop:
    mov a, $AE
    bne vendor_check_wide_repeat_active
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
    .byte $02,$B3             ; SET1 $B3.0: the validation path branched.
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
    bne vendor_bad
    mov a, $46                ; Each traversal must reach a timed event.
    or a, $71
    beq vendor_bad
    mov a, $3D
    bne local_replay_terminal_loop
    .byte $BA,$43,$5A,$B5      ; MOVW YA,$43 / CMPW YA,$B5 (root).
    bne local_lookup_loop_target
    ret                       ; The root can begin with a branch command.
local_lookup_loop_target:
    jmp vendor_check_terminal_target

vendor_find_phrase_state:
    mov x, $45
    beq local_no_loop_target
local_find_loop_target:
    call vendor_phrase_countdown_address
    .byte $F7,$2C             ; MOV A,[$2C]+Y.
    cmp a, $B4
    bne local_previous_loop_entry
    mov a, $5C1E+x
    cmp a, $44
    bne local_previous_loop_entry
    mov a, $5B1F+x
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
    jmp vendor_check_repeat_predecessor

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
    mov a, $3D
    bne local_replay_wide_counted
    call vendor_check_linear_target
local_replay_wide_counted:
    jmp vendor_store_wide_repeat

vendor_validate_wide_segment:
    ; A branch can re-enter the current repeat or an earlier disjoint
    ; interval in the bounded history. Budget renewal preserves it.
    mov a, $B3
    and a, #$05
    beq local_wide_segment_ready
    cmp a, #$04
    bne local_wide_segment_bad
    jmp vendor_check_wide_segment
local_wide_segment_ready:
    ret
local_wide_segment_bad:
    jmp vendor_bad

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
    mov $28, a
    mov $45, a
    mov $46, a
    mov $71, a
    mov $29, #$41             ; Same 16,640-read budget as a fresh score.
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
    jmp vendor_counted_loop

.org $0533
vendor_check_wide_repeat_active:
    mov a, $B3
    and a, #$04
    beq local_unadmitted_wide_repeat
    jmp vendor_check_wide_repeat_cursor
local_unadmitted_wide_repeat:
    jmp vendor_bad

.org $037F
vendor_replay_wide_counted:
    ; Keep the wide traversal phase and match this command each pass.
    call vendor_reset_loop_budget
    jmp vendor_branch_phrase

.org $1A89
vendor_store_wide_repeat_target:
    .byte $BA,$43,$DA,$06     ; MOVW YA,$43 / MOVW $06,YA (branch target).
    jmp vendor_save_repeat_start


; REPEAT_EXTENSION
vendor_save_repeat_start:
    .byte $BA,$E8,$DA,$E4     ; MOVW YA,$E8 / MOVW $E4,YA (command start).
    jmp vendor_branch_phrase

vendor_continue_crossed_repeat:
    ; A taken branch through an admitted predecessor can spend a second
    ; traversal before the outer command's countdown returns to zero.
    ; Replenish the read budget once per pass so malformed cycles still
    ; hit a finite bound. Leave all cursor and timed-event state intact.
    .byte $73,$B3,$03          ; BBC $B3.3, +3: no additional traversal yet.
    jmp vendor_branch_phrase
    .byte $62,$B3              ; SET1 $B3.3: additional traversal consumed.
    call vendor_add_repeat_reads
    jmp vendor_branch_phrase

; REPEAT_HISTORY_CODE
vendor_handle_repeat_admission:
    ; Only the first admitted wide repeat earns reads for a finite pass.
    ; Later commands retain their predecessor and the remaining budget.
    .byte $53,$B3,$03          ; BBC $B3.2, +3: no earlier repeat admitted.
    jmp vendor_shift_repeat_history
vendor_add_repeat_reads:
    ; Add one base allowance without discarding the reads already left.
    clrc
    mov a, #$41
    .byte $84,$29              ; ADC A,$29.
    mov $29, a
    ret

; After 255 patterns, the silent validator no longer needs its narrow
; phrase address planes. The live pass never consults those planes.
; Reuse $5B20–$5C1B for 63 four-byte records, newest first. Each record
; holds the command end and target. The command starts four bytes
; before its end. $EE is the valid byte count in the current pass.
vendor_shift_repeat_history:
    mov x, $EE
    cmp x, #$FC              ; 63 records × 4 bytes.
    beq local_repeat_history_full
    mov a, x
    adc a, #$04               ; The preceding CMP left carry clear.
    mov $EE, a
    bra local_begin_repeat_shift
local_repeat_history_full:
    .byte $CD,$F8             ; MOV X,#248 (62 records to retain).
local_begin_repeat_shift:
    bra local_next_shift_word
local_shift_repeat_word:
    mov a, $5B20+x
    .byte $D5,$24,$5B         ; MOV !$5B24+X,A.
local_next_shift_word:
    .byte $1D                 ; DEC X.
    cmp x, #$FF
    bne local_shift_repeat_word
local_store_repeat_history:
    .byte $BA,$04,$C5,$20,$5B,$DD,$C5,$21,$5B ; Store command end.
    .byte $BA,$06,$C5,$22,$5B,$DD,$C5,$23,$5B ; Store branch target.
    ret

vendor_compare_prior_repeat_target:
    .byte $5A,$06             ; CMPW YA,$06 (repeat entry).
    bcc local_find_repeat_interval
    .byte $5A,$E4,$ED         ; CMPW YA,$E4 / NOTC.
    ret

local_find_repeat_interval:
    .byte $CD,$00             ; MOV X,#0.
    .byte $BA,$06,$DA,$2E     ; Entry of the following interval.
local_check_repeat_interval:
    .byte $3E,$EE             ; CMP X,$EE.
    beq local_unknown_repeat_target
    ; A predecessor must be disjoint from all later intervals.
    call vendor_load_predecessor_word
    .byte $BA,$2E,$5A,$2C
    bcc local_unknown_repeat_target
    .byte $BA,$2C,$DA,$2E     ; Keep the command end while loading its target.
    call vendor_load_predecessor_word
    .byte $BA,$43,$5A,$2C
    bcc local_advance_repeat_interval
    .byte $1A,$2E,$1A,$2E,$1A,$2E,$1A,$2E ; DECW $2E four times.
    .byte $BA,$43,$5A,$2E,$ED ; Target must precede the command.
    ret
local_advance_repeat_interval:
    .byte $BA,$2C,$DA,$2E
    bra local_check_repeat_interval
local_unknown_repeat_target:
    clrc
    ret

vendor_check_repeat_predecessor:
    .byte $CD,$00             ; MOV X,#0.
local_find_repeat_cursor:
    .byte $3E,$EE             ; CMP X,$EE.
    beq local_unknown_repeat_cursor
    call vendor_load_predecessor_word
    .byte $BA,$20,$5A,$2C
    beq local_known_repeat_cursor
    .byte $3D,$3D             ; Skip the branch target.
    bra local_find_repeat_cursor
local_unknown_repeat_cursor:
    jmp vendor_bad
local_known_repeat_cursor:
    jmp vendor_continue_crossed_repeat

vendor_load_predecessor_word:
    mov a, $5B20+x
    mov $2C, a
    .byte $3D                 ; INC X.
    mov a, $5B20+x
    mov $2D, a
    .byte $3D                 ; INC X.
    ret

; REPEAT_GAPS
.org $2475
vendor_finish_wide_counted_cycle:
    .byte $13,$3D,$03          ; BBC $3D.0, +3: silent validation pass.
    jmp vendor_replay_wide_counted
    ret

.org $1239
vendor_update_repeat_history:
    jmp vendor_handle_repeat_admission

.org $147F
vendor_check_wide_segment:
    call vendor_compare_wide_segment
    jmp vendor_finish_wide_segment

.org $1490
vendor_finish_wide_segment:
    bcc local_terminal_bad
    ret
