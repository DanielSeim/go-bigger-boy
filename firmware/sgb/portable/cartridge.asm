; SPDX-License-Identifier: GPL-3.0-or-later
STARTUP_PROGRESS_MAP = STARTUP_MAP + 15 * 32 + 13
startup_progress = $05D8      ; Number of validated header chunks drawn.
.assert border_pattern < startup_progress, error, "startup progress overlaps border state"
.assert startup_progress < LEGACY_PACKET, error, "startup progress overlaps packet storage"

; Larger optional palette builds need more room before the fixed ROM
; entry points. Keep startup code in the later bank-zero segment there.
.ifdef LOCAL_PALETTE_PASSWORDS
.segment "LATE_CODE"
.else
.segment "CODE"
.endif
prepare_cartridge_startup:
    ldx #STARTUP_MAP
    stx VMADD
    ldx #cartridge_startup_message
    stx A1T
    lda #2
    sta A1B
    ldx #MAP_SIZE
    stx DAS
    jsr copy_vram
    lda #>STARTUP_MAP
    sta BG2SC
    lda #2
    sta TM
    stz startup_progress
    inc startup_visible
    rts

update_cartridge_startup:
    rep #$20
.a16
    lda startup_progress
    and #$00FF
    tax
    sep #$20
.a8
    lda header_offsets+1,x
    cmp header_bytes
    beq draw_startup_progress
    bcs startup_progress_done
draw_startup_progress:
    rep #$20
.a16
    txa
    clc
    adc #STARTUP_PROGRESS_MAP
    sta VMADD
    lda #$3C01                  ; Panel fill for each verified header chunk.
    sta VMDATA
    sep #$20
.a8
    inc startup_progress
startup_progress_done:
    rts

.segment "CODE"
receive_cartridge_header:
    lda cartridge_mode
    bne header_packet_done
    lda packet
    sec
    sbc #$F1
    cmp #11
    bcs header_packet_done
    lsr a
    bcs header_packet_done
    rep #$20
.a16
    and #$00FF
    tax
    sep #$20
.a8
    lda header_offsets,x
    cmp header_bytes
    bne header_invalid
    ldx header_bytes
    ldy #2
    lda #0
sum_header_packet:
    pha
    lda packet,y
    sta CARTRIDGE_HEADER,x
    pla
    clc
    adc packet,y
    inx
    iny
    cpy #16
    bne sum_header_packet
    cmp packet+1
    bne header_invalid
    stx header_bytes
    cpx #6 * 14
    beq validate_cartridge_header
header_packet_done:
    rts

validate_cartridge_header:
    ldx #0
check_cartridge_logo:
    lda CARTRIDGE_HEADER,x
    cmp cartridge_logo,x
    bne header_invalid
    inx
    cpx #$30
    bne check_cartridge_logo
    lda #25                     ; Sum $0134..$014D plus 25 must be zero.
sum_cartridge_header:
    clc
    adc CARTRIDGE_HEADER,x
    inx
    cpx #$14E - $104
    bne sum_cartridge_header
    ora #0
    bne header_invalid
    lda #1
    sta cartridge_mode
    lda CARTRIDGE_HEADER + $146 - $104
    cmp #3
    bne select_monochrome_border
    lda CARTRIDGE_HEADER + $14B - $104
    cmp #$33
    bne select_monochrome_border
    inc cartridge_mode
    rts
header_invalid:
    lda #$80
    sta cartridge_mode
    rts
select_monochrome_border:
    lda #1                     ; Use a built-in frame if the game supplies none.
    sta user_border
    sta user_border_dirty
    ldx #0
find_startup_palette:
    lda f:$028000 + (monochrome_titles - $8000),x
    beq header_packet_done
    phx
    ldy #0
compare_startup_title:
    lda f:$028000 + (monochrome_titles - $8000),x
    cmp CARTRIDGE_HEADER + $134 - $104,y
    bne next_startup_title
    inx
    iny
    cpy #16
    bne compare_startup_title
    lda f:$028000 + (monochrome_titles - $8000),x  ; Required old licensee, or zero.
    beq startup_palette_index
    cmp CARTRIDGE_HEADER + $14B - $104
    bne next_startup_title
startup_palette_index:
    lda f:$028000 + (monochrome_titles + 1 - $8000),x
    plx
    dec a
    .repeat 3
        asl a
    .endrepeat
    ; The preceding 16-bit title offset can leave a nonzero high byte in A.
    rep #$20
    .a16
    and #$00FF
    tax
    sep #$20
    .a8
    jsr copy_automatic_colors
    lda #1
    sta palette_dirty
    rts
next_startup_title:
    plx
    rep #$20
.a16
    txa
    clc
    adc #18
    tax
    sep #$20
.a8
    bra find_startup_palette

copy_automatic_colors:
    ; Store the new standard game palette in every viewport palette.
    rep #$20
.a16
    .repeat 4, shade
        lda user_palettes + shade * 2,x
        .repeat 4, group
            sta palettes + group * 8 + shade * 2
        .endrepeat
    .endrepeat
    sep #$20
.a8
    rts
show_cartridge_error:
    stz ICD_RUN                 ; Stop the Game Boy while still in its bootstrap.
    lda #$80
    sta INIDISP
    ; Retain the red backdrop and draw the error using the settings font.
    stz CGADD
    lda #$1F
    sta CGDATA
    stz CGDATA
    jsr restore_menu_colors
    ldx #MENU_MAP
    stx VMADD
    ldx #cartridge_error_message
    stx A1T
    lda #2
    sta A1B
    ldx #cartridge_error_message_end - cartridge_error_message
    stx DAS
    jsr copy_vram
    lda #>MENU_MAP
    sta BG2SC
    lda #2
    sta TM
    lda #$0F
    sta INIDISP
cartridge_error_idle:
    bra cartridge_error_idle

.segment "RODATA"
header_offsets:
    .byte 0,14,28,42,56,70,84
cartridge_logo:
    .incbin "cartridge-logo.bin"
.segment "CHART_DATA"
.macro monochrome_title title, preset, licensee
    .assert .strlen(title) <= 16, error, "cartridge title exceeds the header field"
    .assert preset >= 1 .and preset <= USER_PALETTE_COUNT, error, "invalid cartridge palette preset"
    .byte title
    .res 16 - .strlen(title), 0
    .byte licensee, preset
.endmacro
monochrome_titles:
    monochrome_title "SUPER MARIOLAND", 6, 0
    monochrome_title "MARIOLAND2", 21, 0
    monochrome_title "ALLEY WAY", 7, 1
    monochrome_title "BASEBALL", 9, 1
    monochrome_title "DR.MARIO", 13, 1
    monochrome_title "F1RACE", 20, 1
    monochrome_title "GBWARS", 28, 1
    monochrome_title "GOLF", 16, 1
    monochrome_title "HOSHINOKA-BI", 10, 1
    monochrome_title "KAERUNOTAMENI", 22, 0
    monochrome_title "KID ICARUS", 24, 1
    monochrome_title "KIRBY DREAM LAND", 10, 1
    monochrome_title "KIRBY'S PINBALL", 10, 0
    monochrome_title "MARIO & YOSHI", 27, 1
    monochrome_title "METROID2", 26, 1
    monochrome_title "QIX", 25, 0
    monochrome_title "SOLARSTRIKER", 31, 1
    monochrome_title "SUPERMARIOLAND3", 19, 1
    monochrome_title "TENNIS", 15, 1
    monochrome_title "TETRIS", 29, 1
    monochrome_title "X", 30, 1
    monochrome_title "YAKUMAN", 23, 1
    monochrome_title "YOSHI'S COOKIE", 5, 1
    monochrome_title "YOSSY NO COOKIE", 5, 1
    monochrome_title "YOSSY NO TAMAGO", 27, 1
    monochrome_title "ZELDA", 12, 0
    .byte 0
cartridge_startup_message:
    .res 11 * 32 * 2, 0
    menu_label_row "GO BIGGER BOY"
    .res 32 * 2, 0
    menu_label_row "READING GAME"
    .res 18 * 32 * 2, 0
.assert * - cartridge_startup_message = MAP_SIZE, error, "startup map has an invalid size"

cartridge_error_message:
    .res 12 * 32 * 2, 0
    menu_label_row "CARTRIDGE ERROR"
    menu_label_row "RELOAD GAME"
    .res 18 * 32 * 2, 0
.assert * - cartridge_error_message = MAP_SIZE, error, "cartridge error map has an invalid size"
cartridge_error_message_end:
