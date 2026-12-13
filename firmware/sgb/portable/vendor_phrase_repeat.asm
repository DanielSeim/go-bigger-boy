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
    mov a, $B4
    bne vendor_bad
    ; Only terminal loops to the root have replayable gate-mask indices.
    mov a, $43
    cmp a, $B5
    bne vendor_bad
    mov a, $44
    cmp a, $B6
    bne vendor_bad
    mov a, $46                ; A command-only cycle cannot play forever.
    beq vendor_bad
    mov a, $3d
    beq vendor_song_done
    mov $28, #$00
    mov $29, #$08
    mov $45, #$00
    mov $46, #$00
    mov $AE, #$00             ; Replay the validated solo gate-mask indices.
    bra vendor_branch_phrase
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
    ret
