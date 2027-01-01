; SPDX-License-Identifier: GPL-3.0-or-later
; A live F7 commits with the next event. Replay only echo setups with
; the checked lookahead reader. Do not execute other controls a second
; time or alter the active voice parser.
vendor_checkpoint_echo:
    mov x, $9A
    .byte $1a,$20             ; Cursor currently follows the delay operand.
    mov a, $20
    .byte $d5,$17,$4e
    mov a, $21
    .byte $d5,$18,$4e
    .byte $3a,$20
    ; Copy the parser's five-byte EF frame into the free tails of the
    ; voice's echo and tuning records. Ignore its addresses when count is zero.
    mov a, $90
    .byte $d5,$19,$4e
    mov a, $91
    .byte $d5,$1f,$4e
    mov a, $92
    .byte $d5,$9d,$4e
    mov a, $93
    .byte $d5,$9e,$4e
    mov a, $94
    .byte $d5,$9f,$4e
    mov a, $9E
    .byte $0e,$81,$4f         ; TSET1 !$4F81.
    ret

vendor_replay_due_echo:
    mov $78, #$01             ; Echo replay instead of solo gate lookahead.
    mov a, $4E17+x
    mov $74, a
    mov a, $4E18+x
    mov $75, a
    mov a, $4E1F+x
    mov $76, a
    mov a, $4E9D+x
    mov $77, a
    mov a, $4E9E+x
    mov $2E, a
    mov a, $4E9F+x
    mov $2F, a
    mov a, $4E19+x
    mov x, a
    ; The live parser has already admitted this event. A private budget
    ; also bounds replay if the call records or score data are corrupted.
    mov a, #$FF
    .byte $fd,$da,$2c         ; MOV Y,A / MOVW $2C,YA.
vendor_replay_echo_command:
    call vendor_peek_solo_byte
    call vendor_limit_echo_delay
    mov $3A, a
    call vendor_peek_solo_byte
    mov $3B, a
    call vendor_peek_solo_byte
    mov $3C, a
    .byte $4d                 ; PUSH X: active call repeat count.
    call vendor_apply_echo_setup
    .byte $ce                 ; POP X.
    jmp local_solo_tie_next

; The DSP reads this directory independently of the SPC IPL mapping.
; All used entries are below $FFC0 and outside the sample and echo arenas.
; Invalid catalog updates leave untouched entries in this directory.
; $0600 now holds this echo reader without growing the boot upload.
vendor_install_owned_samples:
    .byte $cd,$0f             ; MOV X,#15. Effect waveforms use slots $20–$23.
local_install_effect_directory:
    ; All four resident waves have coincident start and loop pointers.
    ; Each entry has four bytes. Generate their repeating high and low
    ; bytes from the four nine-byte waveforms at $0720–$0743.
    mov a, x
    lsr a
    bcs local_install_sample_high
    lsr a
    .byte $8d,$09,$cf         ; MOV Y,#9 / MUL YA.
    clrc
    adc a, #$20
    bra local_install_sample_byte
local_install_sample_high:
    mov a, #$07
local_install_sample_byte:
    .byte $d5,$80,$ff
    cmp x, #$08
    bcs local_install_sample_next
    .byte $d5,$98,$ff         ; Slots $26/$27 avoid the delay-zero echo sample.
local_install_sample_next:
    .byte $1d
    bpl local_install_effect_directory
    jmp vendor_effect_clear
