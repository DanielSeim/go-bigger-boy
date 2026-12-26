; SPDX-License-Identifier: GPL-3.0-or-later
; MBC3 timer-only cartridge. The corner tile describes the latched clock.
; Start installs a frozen timestamp, A resumes it, and Select clears it.
DEF rtc_last_a EQU $C080

rtc_marker:
    ld a, $0A
    ld [$0000], a
    ld a, [rtc_last_a]
    ld c, a
    ld a, [$9824]             ; A
    ld [rtc_last_a], a
    ld a, [$9827]             ; Start
    and a
    jr nz, .freeze
    ld a, [$9826]             ; Select
    and a
    jr nz, .clear
    ld a, [$9824]             ; A
    and a
    jr z, .latch
    ld a, c
    and a
    jr nz, .latch            ; Resume once. Several mapper emulators
                              ; restart their second counter on a write.
    ld b, $0C
    xor a
    call .write
    jr .latch
.freeze:
    ld de, $2512              ; 37 minutes and 18 hours
    ld c, 17
    jr .store_time
.clear:
    ld de, 0
    ld c, 0
.store_time:
    ld b, $0C
    ld a, $40
    call .write
    ld b, $08
    ld a, c
    call .write
    inc b
    ld a, d
    call .write
    inc b
    ld a, e
    call .write
.latch:
    xor a
    ld [$6000], a
    inc a
    ld [$6000], a
    ld b, $09
    call .read
    cp $25
    jr nz, .no_marker
    inc b
    call .read
    cp $12
    jr nz, .no_marker
    ld b, $08
    call .read
    ld c, a
    ld b, $0C
    call .read
    bit 6, a
    ld a, c
    jr z, .running
    cp 17
    jr nz, .wrong_timestamp
    ld a, 3                  ; Exact frozen timestamp
    jr .display
.running:
    cp 18
    jr c, .wrong_timestamp
    cp 60
    jr nc, .wrong_timestamp
    ld a, 2                  ; Seconds have advanced at least once
    jr .display
.wrong_timestamp:
    ld a, 1
    jr .display
.no_marker:
    xor a
.display:
    ld [$9A33], a
    xor a
    ld [$0000], a
    ret
.read:
    ld a, b
    ld [$4000], a
    ld a, [$A000]
    ret
.write:
    push af
    ld a, b
    ld [$4000], a
    pop af
    ld [$A000], a
    ret
