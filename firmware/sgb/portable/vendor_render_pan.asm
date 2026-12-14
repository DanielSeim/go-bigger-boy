; SPDX-License-Identifier: GPL-3.0-or-later
; The last E2 sampled an explicit E1 if bit 0 is set and the live pan
; otherwise. An assignment on either side keeps the event's final E1.
.org $29A1
vendor_poly_pan_origin:
    and a, #$05
    bne vendor_poly_pan_sample_origin
    mov a, $2707+x
    call vendor_bound_pan
    mov $33, a
    ret
vendor_poly_pan_sample_origin:
    mov a, $BE
    lsr a
    mov a, $2707+x
    bcs local_pan_origin_assigned
    jmp vendor_bound_pan
local_pan_origin_assigned:
    mov a, $0488+x
    ret

; Assigning E1 during E2 can drive the next fractional steps outside
; the pan curves. Preserve the running position and clamp its DSP index.
.org $207D
vendor_render_pan_index:
    mov a, $33
    call vendor_bound_pan
    .byte $5D                 ; MOV X,A
    ret
.org $2132
vendor_bound_pan:
    bmi vendor_render_pan_left
    cmp a, #$15
    bcc local_render_pan_ready
    mov a, #$14
    ret
vendor_render_pan_left:
    mov a, #$00
local_render_pan_ready:
    ret
