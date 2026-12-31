; SPDX-License-Identifier: GPL-3.0-or-later
; The two installed players use the same persistent gain slots through
; the IPL. The descriptor supplies a fresh driver's gain where needed.
vendor_save_gain:
    mov a, $8B
    .byte $C5,$7F,$4F         ; MOV !$4F7F,A: save the fade target.
    ret

vendor_set_default_gain:
    mov $8B, a
    mov $DF, a
    ret

vendor_install_master_gain:
    .byte $EC,$7F,$4F         ; MOV Y,!$4F7F.
    mov a, $4F7E
    .byte $DA,$8A             ; MOVW $8A,YA: write target and scratch.
    mov $DF, a
    ret
