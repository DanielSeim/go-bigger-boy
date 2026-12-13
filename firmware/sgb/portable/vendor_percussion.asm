; SPDX-License-Identifier: GPL-3.0-or-later
; CA..DF note events select base + (opcode - CA) in the instrument
; catalog, and sound at note A4. The selected patch remains active for
; later pitched notes on that track until another instrument is set.
.org $0440
vendor_percussion_base:
    call vendor_duet_shared_control
    mov a, $49
    cmp a, #$40
    bcs vendor_bad
    mov $1F, a
    jmp vendor_track

vendor_percussion_note:
    .byte $80,$a8,$CA          ; SETC / SBC A,#$CA
    clrc
    adc a, $1F
    cmp a, #$40
    bcs vendor_bad
    mov $36, a
    cmp a, #$02
    beq local_drum_ready
    cmp a, #$0A
    beq local_drum_ready
    call vendor_instrument_available
    bcc vendor_bad
local_drum_ready:
    mov $42, #$A4
    jmp vendor_count_event
