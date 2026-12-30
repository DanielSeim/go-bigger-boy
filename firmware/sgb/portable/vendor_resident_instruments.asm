; SPDX-License-Identifier: GPL-3.0-or-later
; Authored substitutes for the eight groups of resident instrument IDs.
; Sources 0 and 1 are the score's square and triangle. Sources $22 and
; $23 reuse our short pulse and saw from the effects directory.
vendor_resident_waves:
    .byte $00,$01,$22,$01,$00,$23,$22,$23

; RESIDENT_INSTRUMENT_RENDER
; Enter with DSPADDR at the voice's source register. The pitched and
; percussion paths both use this fallback when there is no uploaded
; instrument at the selected ID.
vendor_resident_instrument:
    mov a, $36
    cmp a, #$3F
    bne local_sounding_resident
    dec $f2                   ; Silent selection clears pitch before KON.
    dec $f2
    jmp vendor_silent_resident
local_sounding_resident:
    asl a
    xcn a
    and a, #$07
    mov x, a
    mov a, vendor_resident_waves+x
    mov $f3, a
    inc $f2
    lsr a
    bcs local_soft_resident
    mov $f3, #$8F
    inc $f2
    mov $f3, #$6F
    ret
local_soft_resident:
    mov $f3, #$8E
    inc $f2
    mov $f3, #$AF
    ret

; SILENT_RESIDENT_INSTRUMENT
vendor_silent_resident:
    mov a, #$00
    .byte $CD,$06             ; MOV X,#6. Pitch, source, ADSR and GAIN.
local_clear_instrument:
    mov $f3, a
    inc $f2
    .byte $1D                 ; DEC X.
    bne local_clear_instrument
    ret
