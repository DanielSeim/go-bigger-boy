; SPDX-License-Identifier: GPL-3.0-or-later

vendor_prime_poly_clock:
    ; Start Timer 0 while parsing the first timed events. Once the
    ; score clock owns the timer, later patterns keep it running.
    ; The silent validation pass must leave the timer alone.
    bbs0 $4F, local_prime_poly_done
    bbc0 $3D, local_prime_poly_done
    mov $F1, #$85
local_prime_poly_done:
    jmp vendor_rewind_voices

vendor_rearm_poly_clock:
    ; Restart Timer 0 without disturbing the independent effects clock.
    mov $F1, #$84
    jmp local_enable_poly_timer
