# SPDX-License-Identifier: GPL-3.0-or-later
"""Owned post-measurement result display. No work here precedes the witness.

ASCII tile numbers and an intentionally small, independently drawn 5x7 font
make photographed values readable without firmware, assets, or a debugger.
"""

START, FONT, MAP = 0x3000, 0x4000, 0x4400
GLYPHS = {
    '0': '0E 11 13 15 19 11 0E', '1': '04 0C 04 04 04 04 0E',
    '2': '0E 11 01 02 04 08 1F', '3': '1E 01 01 0E 01 01 1E',
    '4': '02 06 0A 12 1F 02 02', '5': '1F 10 10 1E 01 01 1E',
    '6': '0E 10 10 1E 11 11 0E', '7': '1F 01 02 04 08 08 08',
    '8': '0E 11 11 0E 11 11 0E', '9': '0E 11 11 0F 01 01 0E',
    'A': '0E 11 11 1F 11 11 11', 'B': '1E 11 11 1E 11 11 1E',
    'C': '0F 10 10 10 10 10 0F', 'D': '1E 11 11 11 11 11 1E',
    'E': '1F 10 10 1E 10 10 1F', 'F': '1F 10 10 1E 10 10 10',
    'G': '0F 10 10 17 11 11 0F', 'H': '11 11 11 1F 11 11 11',
    'I': '0E 04 04 04 04 04 0E', 'J': '07 02 02 02 12 12 0C',
    'K': '11 12 14 18 14 12 11', 'L': '10 10 10 10 10 10 1F',
    'M': '11 1B 15 15 11 11 11', 'N': '11 19 15 13 11 11 11',
    'O': '0E 11 11 11 11 11 0E', 'P': '1E 11 11 1E 10 10 10',
    'Q': '0E 11 11 11 15 12 0D', 'R': '1E 11 11 1E 14 12 11',
    'S': '0F 10 10 0E 01 01 1E', 'T': '1F 04 04 04 04 04 04',
    'U': '11 11 11 11 11 11 0E', 'V': '11 11 11 11 11 0A 04',
    'W': '11 11 11 15 15 1B 11', 'X': '11 11 0A 04 0A 11 11',
    'Y': '11 11 0A 04 04 04 04', 'Z': '1F 01 02 04 08 10 1F',
    ':': '00 04 04 00 04 04 00', '-': '00 00 00 1F 00 00 00',
}


class Code:
    def __init__(self):
        self.data, self.labels, self.fixups = bytearray(), {}, []

    def emit(self, value):
        self.data += bytes.fromhex(value)

    def word(self, op, value):
        self.data += bytes((op, value & 255, value >> 8))

    def label(self, name):
        if name in self.labels:
            raise ValueError('duplicate display label')
        self.labels[name] = START + len(self.data)

    def branch(self, op, label):
        self.fixups.append((len(self.data), op, label))
        self.data += bytes((op, 0, 0))

    def finish(self):
        for pos, op, name in self.fixups:
            value = self.labels[name]
            self.data[pos:pos + 3] = bytes((op, value & 255, value >> 8))
        if START + len(self.data) > FONT:
            raise ValueError('display program overlaps font')
        return bytes(self.data)


def tile(text):
    return bytes(ord(c) - 32 for c in text)


def layout(fast, stack, padding):
    rows = [''] * 18
    rows[0] = 'GBB HALT TIMA V2'
    rows[2] = f'{"DOUBLE" if fast else "NORMAL"} {"STACK" if stack else "OPERAND"} P{padding}'
    rows[4] = 'MEASUREMENT DONE'
    rows[6] = 'RETURN PC: 0000' if stack else 'VALUE: 00'
    rows[7] = '' if stack else 'IF: 00 TIMA: 00'
    rows[8] = 'HI LO: 00 00' if stack else ''
    rows[9] = '' if stack else 'ADDR INFERRED:'
    rows[10] = 'CAPTURED FIRST IRQ' if stack else 'UNKNOWN'
    rows[12] = 'NO EXPECTED VALUE' if stack else 'FF55 NOW: 00'
    rows[14] = 'KEY1: 00'
    rows[16] = 'OBSERVATION ONLY'
    if any(len(row) > 20 for row in rows):
        raise ValueError('display row overflow')
    return rows


def assets(fast, stack, padding):
    font = bytearray()
    for char in range(32, ord('Z') + 1):
        rows = bytes.fromhex(GLYPHS.get(chr(char), '00 00 00 00 00 00 00')) + b'\0'
        for row in rows:
            font += bytes((row << 2, 0))
    screen = b''.join(tile(row.ljust(32)) for row in layout(fast, stack, padding))
    return bytes(font), screen


def program(fast, stack, padding):
    c = Code()
    # Results already live in WRAM. Disable interrupts/timer, then safely stop
    # any HBlank DMA (only if active: FF55=0 while inactive starts GDMA!).
    c.emit('f3 31 fe ff af e0 07 ea ff ff f0 55 ea 03 c0 cb 7f')
    c.branch(0xc2, 'dma_off')
    c.emit('af e0 55')
    c.label('dma_off')
    c.emit('f0 4d ea 04 c0 f0 40 cb 7f')
    c.branch(0xca, 'lcd_off')
    c.label('vblank')
    c.emit('f0 44 fe 90')
    c.branch(0xda, 'vblank')
    c.label('lcd_off')
    c.emit('af e0 40 e0 42 e0 43 3e 01 e0 4f')
    # Initialize both pixel and attribute banks, including cold hardware RAM.
    c.branch(0xcd, 'clear')
    c.emit('af e0 4f')
    c.branch(0xcd, 'clear')
    font, screen = assets(fast, stack, padding)
    for source, dest, count in ((FONT, 0x8000, len(font)), (MAP, 0x9800, len(screen))):
        c.word(0x11, source)
        c.word(0x21, dest)
        c.word(0x01, count)
        c.branch(0xcd, 'copy')
    # Black glyphs on white: color 0 white, color 1 black.
    c.emit('3e 80 e0 68')
    for value in (255, 127, 0, 0, 255, 127, 0, 0):
        c.data += bytes((0x3e, value, 0xe0, 0x69))

    def value(address, row, col):
        c.word(0xfa, address)
        c.word(0x21, 0x9800 + row * 32 + col)
        c.branch(0xcd, 'hex')

    if stack:
        value(0xc001, 6, 11)
        value(0xc000, 6, 13)
        value(0xc001, 8, 7)
        value(0xc000, 8, 10)
    else:
        for address, row, col in ((0xc000, 6, 7), (0xc001, 7, 4),
                                  (0xc002, 7, 13), (0xc003, 12, 10)):
            value(address, row, col)
        # This is explicitly an inference, not a captured electrical bus trace.
        c.emit('fa 03 c0 47 fa 00 c0 fe a6')
        c.branch(0xc2, 'try_ff55')
        c.emit('78 fe a6')
        c.branch(0xca, 'address_done')
        text = 'FFF0'
        c.branch(0xc3, 'draw_fff0')
        c.label('try_ff55')
        c.emit('b8')
        c.branch(0xc2, 'address_done')
        c.word(0x21, 0x9800 + 10 * 32)
        for b in tile('FF55   '):
            c.data += bytes((0x36, b, 0x23))
        c.branch(0xc3, 'address_done')
        c.label('draw_fff0')
        c.word(0x21, 0x9800 + 10 * 32)
        for b in tile(text.ljust(7)):
            c.data += bytes((0x36, b, 0x23))
        c.label('address_done')
    value(0xc004, 14, 6)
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
