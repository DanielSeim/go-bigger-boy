; SPDX-License-Identifier: GPL-3.0-or-later
; Store the new event beside the running per-voice pan record.
.org $158E
vendor_save_pending_pan:
    mov a, $5D
    .byte $d5,$80,$04
    mov a, $B8
    .byte $d5,$81,$04
    mov a, $B9
    .byte $d5,$82,$04
    jmp vendor_store_pending_vibrato
