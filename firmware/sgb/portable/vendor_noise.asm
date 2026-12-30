; SPDX-License-Identifier: GPL-3.0-or-later
; $DA mirrors NON. $DB holds an unlatched noise descriptor, with bit 7
; distinguishing rate zero from no pending update. $DC is the live rate.
.org $221C
vendor_select_uploaded_wave:
    mov a, $59
    bmi local_noise_instrument
    jmp vendor_select_sample_wave
local_noise_instrument:
    mov $DB, a
    jmp vendor_set_noise_voice

.org $1230
vendor_select_sample_wave:
    mov a, $9E
vendor_clear_noise_voices:
    and a, $DA
    beq local_noise_unchanged
    .byte $44,$DA             ; EOR A,$DA. Remove only the overlapping bits.
vendor_write_non:
    mov $DA, a
    mov $f2, #$3D
    mov $f3, a
local_noise_unchanged:
    ret

.org $16DE
; A chord publishes the last prepared noise rate after its shared KON.
vendor_commit_noise_rate:
    mov a, $DB
    bpl local_noise_rate_done
    and a, #$1F
    mov $DC, a
    .byte $F2,$DB             ; CLR1 $DB.7: no pending update.
    jmp vendor_refresh_flg
local_noise_rate_done:
    ret

.org $267A
vendor_finish_solo_note:
    call vendor_publish_solo_onset
    jmp vendor_wait_after_boundary_echo

.org $1A80
vendor_set_noise_voice:
    mov a, $9E
    or a, $DA
    jmp vendor_write_non

.org $0331
vendor_reset_dsp:
    mov $DB, #$00
    mov $DC, #$00
    mov a, #$00
    call vendor_write_non
    mov $f2, #$6C
    mov a, #$A0
    jmp vendor_write_flg
