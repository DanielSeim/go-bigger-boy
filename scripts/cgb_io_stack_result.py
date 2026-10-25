# SPDX-License-Identifier: GPL-3.0-or-later
"""Post-measurement display for the owned IO-stack suite; never an oracle."""
import cgb_hardware_result as base

FIELDS = ('ff55', 'vram9000_cpu_read', 'lcdc', 'key1', 'ly', 'stat', 'if', 'ie',
          'tima', 'div', 'tma', 'tac', 'wram_stack_low', 'wram_stack_high')
MARKER, RECORD, DONE = 0x2800, 0xc000, 0xc010
RECOVERY_FIELDS = ('vram9000', 'vram90a0', 'vram90b0')


def layout(case):
    target = case['target'] if case['irq'] or case['software'] else None
    rows = ['GBB IO STACK V1', case['id'].upper(), case['screen_category'],
            'MEASUREMENT DONE', 'FF55:00 VR:00', 'LCDC:00 KEY1:00',
            'LY:00 STAT:00', 'IF:00 IE:00', 'TIMA:00 DIV:00', 'TMA:00 TAC:00',
            'WRAM HI LO:00 00', 'WRITE PLAN INFERRED',
            f'HI:{target:04X}:01' if target else 'NO IO WRITE PLAN',
            f'LO:{target - 1:04X}:{case["return_pc"] & 255:02X}' if target else '',
            f'IRQ PC PLAN:{case["return_pc"]:04X}', 'POST:00 00 00',
            'NO HARDWARE ORACLE', 'VR CPU POST LCD OFF']
    if any(len(row) > 20 for row in rows):
        raise ValueError('screen width exceeded')
    return rows


PLACEMENTS = ((0, 4, 5), (1, 4, 11), (2, 5, 5), (3, 5, 13), (4, 6, 3),
              (5, 6, 11), (6, 7, 3), (7, 7, 9), (8, 8, 5), (9, 8, 12),
              (10, 9, 4), (11, 9, 11), (13, 10, 11), (12, 10, 14))


def rows(case, raw, recovery):
    if len(raw) != len(FIELDS) or any(type(v) is not int or not 0 <= v <= 255 for v in raw):
        raise ValueError('invalid captured record')
    result = [list(row.ljust(20)) for row in layout(case)]
    for index, y, x in PLACEMENTS:
        result[y][x:x + 2] = f'{raw[index]:02X}'
    if len(recovery) != 3 or any(type(v) is not int or not 0 <= v <= 255 for v in recovery):
        raise ValueError('invalid post-recovery record')
    for i, value in enumerate(recovery):
        result[15][5 + i * 3:7 + i * 3] = f'{value:02X}'
    return [''.join(row) for row in result]


def assets(case):
    font = base.assets(False, False, 1)[0]
    screen = b''.join(base.tile(row.ljust(32)) for row in layout(case))
    return font, screen


def program(case):
    c = base.Code()
    # All fourteen observations are already stored. Do not write their cells.
    c.emit('f3 31 fe ff af e0 07 ea ff ff f0 55 cb 7f')
    c.branch(0xc2, 'dma_off')
    c.emit('af e0 55')  # Only cancel an ACTIVE transfer; never start GDMA here.
    c.label('dma_off')
    c.emit('f0 40 cb 7f')
    c.branch(0xca, 'lcd_off')
    c.label('vblank')
    c.emit('f0 44 fe 90')
    c.branch(0xda, 'vblank')
    c.label('lcd_off')
    c.emit('af e0 40 e0 42 e0 43')
    # Separate late observations, AFTER cancellation/LCD shutdown. Never pass
    # these off as memory state at the original three-read observation point.
    for index, address in enumerate((0x9000, 0x90a0, 0x90b0)):
        c.word(0xfa, address)
        c.word(0xea, 0xc020 + index)
    c.emit('3e 01 e0 4f')
    c.branch(0xcd, 'clear')
    c.emit('af e0 4f')
    c.branch(0xcd, 'clear')
    font, screen = assets(case)
    for source, dest, count in ((base.FONT, 0x8000, len(font)), (base.MAP, 0x9800, len(screen))):
        c.word(0x11, source)
        c.word(0x21, dest)
        c.word(0x01, count)
        c.branch(0xcd, 'copy')
    c.emit('3e 80 e0 68')
    for value in (255, 127, 0, 0, 255, 127, 0, 0):
        c.data += bytes((0x3e, value, 0xe0, 0x69))
    for index, y, x in PLACEMENTS:
        c.word(0xfa, RECORD + index)
        c.word(0x21, 0x9800 + y * 32 + x)
        c.branch(0xcd, 'hex')
    for index in range(3):
        c.word(0xfa, 0xc020 + index)
        c.word(0x21, 0x9800 + 15 * 32 + 5 + index * 3)
        c.branch(0xcd, 'hex')
    c.emit('3e 91 e0 40 3e d0 ea 10 c0 3e 4e ea 11 c0 3e 02 ea 12 c0')
    c.label('done')
    c.emit('76')
    c.branch(0xc3, 'done')
    c.label('clear')
    c.emit('21 00 80 01 00 20 af')
    c.label('clear_loop')
    c.emit('22 0b 78 b1')
    c.branch(0xc2, 'clear_more')
    c.emit('c9')
    c.label('clear_more')
    c.emit('af')
    c.branch(0xc3, 'clear_loop')
    c.label('copy')
    c.emit('1a 22 13 0b 78 b1')
    c.branch(0xc2, 'copy')
    c.emit('c9')
    c.label('hex')
    c.emit('f5 cb 37')
    c.branch(0xcd, 'digit')
    c.emit('f1')
    c.label('digit')
    c.emit('e6 0f c6 10 fe 1a')
    c.branch(0xda, 'digit_done')
    c.emit('c6 07')
    c.label('digit_done')
    c.emit('22 c9')
    return c.finish()
