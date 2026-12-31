; SPDX-License-Identifier: GPL-3.0-or-later
; Temporarily use the space immediately above the final sample band.
; The host qualifies both the occupied end and all interval lengths.
    mov a, $5C20
    mov $06, a
    mov a, $5C22
    mov $08, a
    mov a, $5C23
    mov $09, a
    mov a, $5C24
    mov $00, a
    mov a, $5C25
    mov $01, a
    mov a, $5C26
    mov $02, a
    mov a, $5C27
    mov $03, a
    mov $04, #$B0
    mov $05, #$5D
    call copy_down
    .byte $BA,$02,$DA,$10      ; Save the start of the temporary copy.
next_scatter:
    mov a, $08
    .byte $80,$A8,$06
    mov $08, a
    bcs scatter_record_page
    dec $09
scatter_record_page:
    .byte $8D,$00              ; MOV Y,#0.
read_scatter:
    .byte $F7,$08,$D6,$00,$00,$FC,$AD,$06
    bne read_scatter
    call copy_down
    dec $06
    .byte $FA,$06,$F6          ; Report the number of copies remaining.
    mov a, $06
    bne next_scatter
    ; A later echo resize can reuse this area. Clear the snapshot once
    ; every direct copy has finished and before returning to IPL.
    .byte $BA,$10,$DA,$02      ; MOVW YA,$10 / MOVW $02,YA.
    mov a, $5C26
    mov $04, a
    mov a, $5C27
    mov $05, a
clear_scatter_snapshot:
    .byte $BA,$02,$5A,$04      ; MOVW YA,$02 / CMPW YA,$04.
    beq scatter_snapshot_done
    .byte $8D,$00              ; Use a zero offset and explicit word cursor.
    mov a, #$00
    .byte $D7,$02,$3A,$02     ; MOV [$02]+Y,A / INCW $02.
    bra clear_scatter_snapshot
scatter_snapshot_done:
    jmp $FFC0
copy_down:
    .byte $BA,$00,$5A,$04      ; MOVW YA,$00 / CMPW YA,$04.
    beq scatter_interval_done
    .byte $1A,$00,$1A,$02,$8D,$00,$F7,$00,$D7,$02
    bra copy_down
scatter_interval_done:
    ret
