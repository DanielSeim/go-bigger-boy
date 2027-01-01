; SPDX-License-Identifier: GPL-3.0-or-later
; Sample the packet registers from WRAM with the firmware poller paused.
.setcpu "65816"
.smart

SAMPLES = $1840
COMPLETE = SAMPLES + 24
READY_ONLY = SAMPLES + 25
TILEMAP = $3000
VALUE_COLUMN = 18

.segment "CODE"
    sei
    cld
    rep #$10
    sep #$20
    lda #0
    pha
    plb
    stz $4200
    stz COMPLETE

; Sample the flag independently from reads of packet bytes. A second
; pass records how reads of RF1/RF5 affect the same observations.
    jsr start_pass
    ldx #0
    jsr sample_ready
ready_phase:
    jsr next_row_8
    jsr sample_ready
    cpx #6
    bcc ready_phase
    lda $7000
    jsr sample_ready

    jsr start_pass
    ldx #0
    jsr sample
phase:
    jsr next_row_8
    jsr sample
    cpx #18
    bcc phase
    lda $7000
    sta SAMPLES + 21
    jsr sample
    jmp render

; The observer owns the virtual pad after JUMP. A sends the marker at
; the next guest VBlank even if the firmware takes longer to run JUMP.
start_pass:
    jsr next_row_8
    stz $6004
    jsr next_row_8
    lda #$FF
    sta $6004
    rts

sample_ready:
    lda $6002
    and #1
    sta READY_ONLY,x
    inx
    rts

; Row 8 is safely inside the visible field, after the guest's pulses.
next_row_8:
    lda $6000
    and #$F8
    cmp #$40
    beq next_row_8
at_row_8:
    lda $6000
    and #$F8
    cmp #$40
    bne at_row_8
    rts

sample:
    lda $6002
    and #1
    sta SAMPLES,x
    lda $7001
    sta SAMPLES + 1,x
    lda $7005
    sta SAMPLES + 2,x
    inx
    inx
    inx
    rts

render:
    lda #$80
    sta $2100
    stz $2105
    stz $2106
    stz $210B
    stz $210D
    stz $210D
    stz $210E
    stz $210E
    stz $212D
    stz $212E
    stz $212F
    stz $2130
    stz $2131
    stz $2133
    lda #1
    sta $212C
    lda #$30
    sta $2107
    stz $2121
    stz $2122
    stz $2122
    lda #$FF
    sta $2122
    lda #$7F
    sta $2122

    lda #$80
    sta $2115
    stz $2116
    stz $2117
    ldx #0
load_font:
    lda f:$7F0000+font,x
    sta $2118
    stz $2119
    inx
    cpx #font_end - font
    bcc load_font
    ldx #TILEMAP
    stx $2116
    ldx #1024
clear_map:
    stz $2118
    stz $2119
    dex
    bne clear_map

.macro text address, string
    ldy #address
    ldx #string
    jsr print
.endmacro
    text TILEMAP + 4*32 + 3, heading
    text TILEMAP + 6*32 + 3, columns
    text TILEMAP + 8*32 + 3, before
    text TILEMAP + 10*32 + 3, reset
    text TILEMAP + 12*32 + 3, partial
    text TILEMAP + 14*32 + 3, second
    text TILEMAP + 16*32 + 3, no_stop
    text TILEMAP + 18*32 + 3, stopped
    text TILEMAP + 20*32 + 3, read_zero
    text TILEMAP + 22*32 + 3, zero_value
    text TILEMAP + 24*32 + 3, done

    ldx #0
    ldy #TILEMAP + 8*32 + VALUE_COLUMN
row:
    sty $2116
    lda READY_ONLY,x
    jsr bit_digit
    lda #' '
    jsr character
    phx
    lda f:$7F0000+sample_offsets,x
    rep #$20
    and #$00FF
    tax
    sep #$20
    lda SAMPLES,x
    jsr bit_digit
    lda #' '
    jsr character
    lda SAMPLES + 1,x
    jsr hex_byte
    lda #' '
    jsr character
    lda SAMPLES + 2,x
    jsr hex_byte
    plx
    inx
    rep #$20
    tya
    clc
    adc #64
    tay
    sep #$20
    cpx #7
    bcc row
    sty $2116
    lda SAMPLES + 21
    jsr hex_byte
wait_visible:
    bit $4212
    bmi wait_visible
wait_vblank:
    bit $4212
    bpl wait_vblank
    lda #$0F
    sta $2100
    lda #$A7
    sta COMPLETE
hold:
    bra hold

print:
    sty $2116
print_next:
    lda f:$7F0000,x
    beq printed
    jsr character
    inx
    bra print_next
printed:
    rts

hex_byte:
    pha
    lsr a
    lsr a
    lsr a
    lsr a
    jsr hex_digit
    pla
    and #$0F
hex_digit:
    cmp #10
    bcc decimal
    adc #'A' - '0' - 11
decimal:
    clc
    adc #'0'
character:
    sec
    sbc #' '
    sta $2118
    stz $2119
    rts

bit_digit:
    clc
    adc #'0'
    bra character

heading:    .asciiz "ICD2 PACKET READY"
columns:    .asciiz "STAGE          R M RF1 RF5"
before:     .asciiz "BEFORE"
reset:      .asciiz "RESET PULSE"
partial:    .asciiz "RF1 BIT 7"
second:     .asciiz "RF1 BIT 8"
no_stop:    .asciiz "NO STOP"
stopped:    .asciiz "AFTER STOP"
read_zero:  .asciiz "AFTER RF0 READ"
zero_value: .asciiz "RF0 VALUE"
done:       .asciiz "MEASUREMENT DONE"

sample_offsets: .byte 0, 3, 6, 9, 12, 15, 18

font:
    .incbin "icd_stages_font.bin"
font_end:
