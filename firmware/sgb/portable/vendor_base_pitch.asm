; SPDX-License-Identifier: GPL-3.0-or-later
; Shared by note onsets, slide targets and pitch envelopes. Interpolate
; an octave of pitch anchors using an 8.8 semitone position. Quantize
; the resulting octave before scaling by an instrument's tuning word.
; X is the integer note and A holds its unsigned fractional tuning.
; Leave the octave selection and pitch projection to the caller.
vendor_offset_pitch_index:
    mov $4C, a
    mov a, x
    ; Signed phase adjustment in 1/256 semitone units. The lower
    ; register moves two units per note and the upper one moves one.
    cmp a, #$13
    bcc local_base_low
    cmp a, #$34
    bcc local_base_middle
    .byte $80,$A8,$34         ; SETC / SBC A,#52
    clrc
    adc a, $4C
    bcc local_base_offset_done
    .byte $3D                 ; INC X
    ret
local_base_middle:
    mov a, $4C
    ret
local_base_low:
    asl a
    .byte $80,$A8,$26         ; SETC / SBC A,#38
    clrc
    adc a, $4C
    bcs local_base_offset_done
    .byte $1D                 ; DEC X
local_base_offset_done:
    ret

vendor_pitch_at_fraction:
    mov $4C, a
    call vendor_wrap_pitch_index
    bcs local_base_silent     ; Octave 7 and above have no pitch.
    .byte $8D,$00,$CD,$0C,$9E ; MOV Y,#0 / MOV X,#12 / DIV YA,X
    mov $6B, a               ; Octave
    .byte $DD                 ; MOV A,Y
    asl a
    mov x, a
    mov a, vendor_pitch_octave+x
    mov $60, a
    .byte $3D                 ; INC X
    mov a, vendor_pitch_octave+x
    mov $61, a
    .byte $3D                 ; INC X
    .byte $3D                 ; INC X
    mov a, vendor_pitch_octave+x
    .byte $FD,$1D             ; MOV Y,A / DEC X
    mov a, vendor_pitch_octave+x
    .byte $9A,$60             ; SUBW YA,$60 (adjacent anchor minus base)
    mov $6C, a
    mov a, $4C
    mov x, a
    .byte $CF                 ; MUL YA (high byte of interval)
    mov $4C, a
    mov a, x
    ; floor((hi * 256 + lo) * fraction / 256)
    .byte $EB,$6C,$CF,$DD     ; MOV Y,$6C / MUL YA / MOV A,Y
    clrc
    adc a, $4C
    .byte $8D,$00             ; MOV Y,#0
    bcc local_base_add
    .byte $FC                 ; INC Y
local_base_add:
    .byte $7A,$60             ; ADDW YA,$60
    .byte $DA,$60             ; MOVW $60,YA
    mov a, #$06
    .byte $80,$A4,$6B         ; SETC / SBC A,$6B
    mov x, a
    bne local_base_shift
    ; Above octave 5, discard the same fractional bit before doubling.
    .byte $4B,$61,$6B,$60     ; LSR $61 / ROR $60
    .byte $0B,$60,$2B,$61     ; ASL $60 / ROL $61
    bra local_base_scale
local_base_shift:
    .byte $4B,$61,$6B,$60     ; LSR $61 / ROR $60
    .byte $1D                 ; DEC X
    bne local_base_shift
local_base_scale:
    .byte $0B,$60,$2B,$61     ; ASL $60 / ROL $61
    .byte $0B,$60,$2B,$61     ; ASL $60 / ROL $61
    ret
local_base_silent:
    mov $60, #$00
    mov $61, #$00
    ret

; Interpolation anchors inferred from the breakpoints of authored notes.
vendor_pitch_octave:
    .byte $BE,$10,$BC,$11,$CA,$12,$E8,$13,$18,$15,$58,$16
    .byte $AC,$17,$16,$19,$94,$1A,$28,$1C,$D4,$1D,$9A,$1F,$7C,$21
