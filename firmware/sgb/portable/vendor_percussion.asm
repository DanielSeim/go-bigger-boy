; SPDX-License-Identifier: GPL-3.0-or-later
; CA..DF note events select base + (opcode - CA) in the instrument
; catalog, and sound at note A4. The selected patch remains active for
; later pitched notes on that track until another instrument is set.
.org $0440
vendor_percussion_base:
    jmp vendor_queue_percussion_base

vendor_percussion_note:
    mov $42, a
    mov a, $96
    bne local_drum_ready
    call vendor_resolve_percussion
local_drum_ready:
    jmp vendor_count_event

vendor_queue_percussion_base:
    mov a, $49
    cmp a, #$40
    bcs local_bad_percussion
    mov a, $96
    bne local_drum_base_pending
    mov a, $49
    mov $1F, a
    jmp vendor_track
local_drum_base_pending:
    mov x, $9A
    mov a, $49
    .byte $d5,$1a,$4e         ; Unscaled shared base for the due event.
    mov a, $9E
    .byte $0E,$83,$4F         ; TSET1 !$4F83: voices with a pending FA.
    mov a, $A5
    and a, $9E
    bne local_drum_command_read
    mov a, $49
    mov $1F, a
local_drum_command_read:
    jmp vendor_track

vendor_prepare_due_percussion:
    mov a, $4F83
    and a, $9E
    beq local_drum_event_ready
    mov a, $9E
    .byte $4E,$83,$4F         ; TCLR1 !$4F83.
    mov a, $4E1A+x
    mov $1F, a
local_drum_event_ready:
    mov a, $42
    cmp a, #$CA
    bcc local_drum_already_pitched
    call vendor_resolve_percussion
    mov x, $9A
    mov a, $36
    .byte $d5,$86,$26         ; Prefetch of the successor inherits this patch.
local_drum_already_pitched:
    ret

vendor_resolve_percussion:
    mov a, $42
    .byte $80,$a8,$CA          ; SETC / SBC A,#$CA
    clrc
    adc a, $1F
    cmp a, #$40
    bcs local_bad_percussion
    mov $36, a
    cmp a, #$02
    beq local_drum_selected
    cmp a, #$0A
    beq local_drum_selected
    call vendor_instrument_available
    bcc local_bad_percussion
local_drum_selected:
    mov $42, #$A4
    ret
local_bad_percussion:
    jmp vendor_bad

vendor_reset_percussion_pending:
    mov a, #$00
    .byte $c5,$83,$4f
    ret
