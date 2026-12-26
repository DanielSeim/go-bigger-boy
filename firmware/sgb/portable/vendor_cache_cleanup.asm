; SPDX-License-Identifier: GPL-3.0-or-later
; The incremental installer supplies the occupied sample end and the
; end of the retired program in $0526-$0529. Echo writes are inhibited
; throughout this handoff. Preserve every byte of the packed samples.
    mov a, $0526
    mov $04, a
    mov a, $0527
    mov $05, a
    mov a, $0528
    mov $06, a
    mov a, $0529
    mov $07, a
    .byte $ba,$04,$5a,$06     ; MOVW YA,$04 / CMPW YA,$06
    bcs retired_cache_done
    .byte $fd                 ; MOV Y,A: offset within the first page.
    mov a, #$00
    mov $04, a
clear_cache_page:
    mov a, $05
    cmp a, $07
    beq clear_cache_tail
    .byte $ad,$00             ; CMP Y,#0
    beq clear_aligned_cache_page
    mov a, #$00
clear_partial_page:
    .byte $d7,$04,$fc         ; MOV [$04]+Y,A / INC Y
    bne clear_partial_page
    bra next_cache_page
clear_aligned_cache_page:
    mov a, #$00
clear_cache_octet:
    .byte $d7,$04,$fc,$d7,$04,$fc,$d7,$04,$fc,$d7,$04,$fc
    .byte $d7,$04,$fc,$d7,$04,$fc,$d7,$04,$fc,$d7,$04,$fc
    bne clear_cache_octet
next_cache_page:
    inc $05
    bra clear_cache_page
clear_cache_tail:
    .byte $5e,$28,$05         ; CMP Y,!$0528 (exclusive final offset).
    beq retired_cache_done
    mov a, #$00
    .byte $d7,$04,$fc         ; MOV [$04]+Y,A / INC Y
    bra clear_cache_tail
retired_cache_done:
    jmp $0400
