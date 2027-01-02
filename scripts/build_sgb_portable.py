#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the portable SGB firmware and independently authored test cartridges."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

from gb_hardware_rom import LOGO, checksums
from build_sgb_noise_fixture import CASES as NOISE_CASES, build as build_noise_fixture
from build_sgb_slide_context_fixture import (
    CASES as SLIDE_CONTEXT_CASES, OVERLAP_CASES as SLIDE_OVERLAP_CASES,
    RELEASE_CASES as SLIDE_RELEASE_CASES, build as build_slide_context,
)
from build_sgb_prototype import assemble, build_spc_payload
from build_sgb_vendor_music import build_payload as build_vendor_payload
from build_sgb_vendor_music_fixture import (
    LIVE_TEMPO_CASES, TEMPO_ORDER_CASES, SONG_GAIN_ORDER_CASES, VOICE_GAIN_ORDER_CASES,
    SOLO_GAIN_CASES, PAN_CANCEL_CASES, PAN_ASSIGN_CASES, PATTERN_LEADING_CASES, PATTERN_CARRY_CASES, VOICE_FADE_CASES,
    PATTERN_TAIL_PAN_CASES, PATTERN_TAIL_GAIN_CASES, SOLO_TAIL_GAIN_CASES, VOICE_BOUNDARY_CASES,
    PAIRED_ENVELOPE_CASES,
    PAIRED_SLIDE_CASES, PAIRED_TREMOLO_CASES, ECHO_CHAIN_PLAYBACK_CASES, ECHO_PRELOAD_CASES, ENVELOPE_SLIDE_CASES,
    ACTIVE_CATALOG_ORDERS, APPENDED_SAMPLE_CASES, BOUND_CATALOG_UPDATES, BOUND_SAMPLE_UPDATES,
    BRR_ALTERNATE_LOOP_CASES, BRR_SPLIT_CASES, LEGACY_SCORE_SAMPLE_CASES, RESIDENT_CATALOG_CASES,
    LOW_SAMPLE_SOURCE_CASES,
    ASSET_RELOCATION_CASES, ASSET_STREAM_CASES, ASSET_TUNING_CASE, CACHE_RESUME_CASES, PHRASE_BRANCH_CASES,
    SCORE_RANGE_CASES, SOUND_UPLOAD_ORDER_CASES, TRANSPOSE_OWNER_CASES, TRANSPOSE_TAIL_CASES,
    BOUNDARY_CASES, BOUNDARY_CONTROL_CASES, PATTERN_HANDOFF_CASES, LONG_SCORE_CASES, long_score,
    EMPTY_CHANNEL_CASES, empty_channel_score,
    build as build_vendor_fixture)
from build_sgb_subroutine_fixture import (
    ZERO_CALL_CASES, build as build_subroutine_fixture, build_nested, build_zero_call)
from build_sgb_phrase_fixture import build as build_phrase_fixture
from build_sgb_multi_fixture import build as build_multi_fixture
from build_sgb_polyphonic_fixture import build as build_polyphonic_fixture
from build_sgb_sparse_fixture import build as build_sparse_fixture
from cgb_hardware_result import GLYPHS
from probe_sgb_transfer_window import build_readbacks

ROOT = Path(__file__).resolve().parents[1]
FIRMWARE = ROOT / 'firmware/sgb/portable'
FIXTURE = ROOT / 'tests/fixtures/sgb/portable/viewport.asm'
ROM_SIZES = {'sgb1': 0x40000, 'sgb2': 0x80000}
REGION_CODES = {'ntsc': 0, 'pal': 2}
DECIMAL_SHADE_LEVELS = (0, 3, 7, 10, 14, 17, 21, 24, 28, 31)
SETTLED_GAIN_WITNESSES = (
    'asset-stream-sparse-catalog', 'asset-stream-sparse-catalog-echo', 'call-zero', 'call-zero-paired',
    'call-zero-tie', 'calls', 'directory', 'final-note', 'split-assets', 'stop',
)
SOLO_ECHO_WITNESSES = ('echo-slide', 'echo-slide-zero', 'echo-slide-off')
PAIRED_ECHO_WITNESSES = ('echo-paired', 'echo-paired-zero', 'echo-paired-off',
                         'echo-paired-send', 'echo-paired-setup')
SETTLED_GAIN_FIELDS = 96


def settled_gain_cartridge(cartridge):
    # Wait at the boot-ROM handoff while the LCD is still enabled. Keep the
    # original scenario at $0150 so its transfer and playback code is intact.
    wait = bytes((0x06, SETTLED_GAIN_FIELDS))  # LD B,96
    wait += bytes.fromhex('f044 fe90 30fa')  # Wait for LY < 144.
    wait += bytes.fromhex('f044 fe90 38fa')  # Wait for LY >= 144.
    wait += bytes.fromhex('05 20f1 c35001')  # DEC B; JR NZ to first poll; JP $0150.
    entry = 0x3FC0
    if (len(cartridge) != 0x8000 or cartridge[0x100:0x104] != bytes.fromhex('c3500100')
            or any(cartridge[entry:entry + len(wait)])):
        raise ValueError('settled-gain witness requires the original $0150 entry and unused ROM space')
    image = bytearray(cartridge)
    image[0x101:0x103] = entry.to_bytes(2, 'little')
    image[entry:entry + len(wait)] = wait
    return checksums(image)


def run(*args):
    subprocess.run(args, check=True)


def build_serial_readbacks(directory, tools):
    font = bytearray()
    for code in range(ord(' '), ord('Z') + 1):
        rows = bytes.fromhex(GLYPHS.get(chr(code), '00 00 00 00 00 00 00')) + b'\0'
        for row in rows:
            font += bytes((row << 2, 0))
    (directory / 'serial_font.bin').write_bytes(font)
    source = FIXTURE.with_name('serial_readback.asm')
    files = {}
    for side, value in (('sgb', 0xA6), ('peer', 0x39)):
        for clock, internal in (('external', 0), ('internal', 1)):
            name = f'serial-readback-{side}-{clock}'
            obj, game = directory / f'{name}.o', directory / f'{name}.bin'
            run(tools.rgbasm, '-Wall', '-Wextra', '-I', f'{directory}/', '-D', f'SEND_BYTE={value}',
                '-D', f'CLOCK_OWNER={internal}', '-o', obj, source)
            run(tools.rgblink, '-o', game, obj)
            data = bytearray(game.read_bytes())
            if (len(data) > 0x8000 or data[0x100:0x104] != bytes.fromhex('00c35001')
                    or any(data[0x104:0x150])):
                raise ValueError(f'{name}: invalid serial witness header')
            data.extend(bytes(0x8000 - len(data)))
            data[0x104:0x134] = LOGO
            data[0x134:0x13E] = b'GBB SERIAL'
            data[0x144:0x147] = b'00\x03'
            data[0x14B] = 0x33
            files[f'{name}.gb'] = checksums(data)
    return files


def parse_palette_code(value):
    if not re.fullmatch(r'[0-7][0-9a-fA-F]{3}(?:-[0-7][0-9a-fA-F]{3}){3}', value):
        raise argparse.ArgumentTypeError('enter four RGB555 words as XXXX-XXXX-XXXX-XXXX (0000–7FFF)')
    return value.upper()


def read_palette_passwords(path):
    """Load a local table of explicitly mapped decimal palette passwords."""
    entries = {}
    for line_number, line in enumerate(path.read_text().splitlines(), 1):
        fields = line.split('#', 1)[0].split()
        if not fields:
            continue
        if len(fields) != 2 or not re.fullmatch(r'[0-9]{4}(?:-[0-9]{4}){2}', fields[0]):
            raise ValueError(f'{path}:{line_number}: expected XXXX-XXXX-XXXX and four RGB555 words')
        password, code = fields
        if password in entries:
            raise ValueError(f'{path}:{line_number}: duplicate decimal palette password')
        try:
            entries[password] = parse_palette_code(code)
        except argparse.ArgumentTypeError as error:
            raise ValueError(f'{path}:{line_number}: {error}') from error
    if not 1 <= len(entries) <= 256:
        raise ValueError(f'{path}: expected 1–256 decimal palette mappings')
    return b''.join(word_bytes(password) + word_bytes(entries[password])
                    for password in sorted(entries))


def word_bytes(code):
    return b''.join(int(word, 16).to_bytes(2, 'little') for word in code.split('-'))


def palette_index_rows(path):
    """Read caller-supplied rows in four-shade order."""
    entries = {}
    for line_number, line in enumerate(path.read_text().splitlines(), 1):
        fields = line.split('#', 1)[0].split()
        if not fields:
            continue
        if (len(fields) != 2 or not re.fullmatch(r'[0-9]{3}', fields[0])
                or not re.fullmatch(r'(?:[0-7][0-9a-fA-F]{3})(?:-[0-7][0-9a-fA-F]{3}){3}', fields[1])):
            raise ValueError(f'{path}:{line_number}: expected DDD and four RGB555 words')
        index = int(fields[0])
        if index in entries:
            raise ValueError(f'{path}:{line_number}: duplicate decimal palette index')
        entries[index] = word_bytes(fields[1])
    if not entries:
        raise ValueError(f'{path}: expected at least one decimal palette index')
    return entries


def read_palette_indices(path):
    """Compile caller-supplied index observations into four shade tables."""
    entries = palette_index_rows(path)
    table = bytearray(b'\xFF\xFF' * 4000)
    for index, words in entries.items():
        for shade in range(4):
            position = 2 * (shade * 1000 + index)
            table[position:position + 2] = words[2 * shade:2 * shade + 2]
    return bytes(table), len(entries)


def standard_palette_indices():
    """Build the authored 10×10×10 RGB555 grid used by standalone decimal codes."""
    colors = [red | (green << 5) | (blue << 10)
              for red in DECIMAL_SHADE_LEVELS for green in DECIMAL_SHADE_LEVELS
              for blue in DECIMAL_SHADE_LEVELS]
    return struct.pack('<1000H', *colors) * 4


def palette_index_aliases(table):
    """Link matching color offsets in ascending order within each shade."""
    links = bytearray(b'\xFF\xFF' * 4000)
    colors = struct.unpack('<4000H', table)
    for shade in range(4):
        next_color = {}
        start = 1000 * shade
        for index in range(start + 999, start - 1, -1):
            color = colors[index]
            if color == 0xFFFF:
                continue
            offset = 2 * index
            if color in next_color:
                struct.pack_into('<H', links, offset, next_color[color])
            next_color[color] = offset
    return links


def read_palette_presets(path):
    """Use the 32 medium-intensity preset rows from a local index table."""
    entries = palette_index_rows(path)
    for index in range(704, 736):
        if index not in entries:
            raise ValueError(f'{path}: missing preset index {index}; supply rows 704–735')
    return b''.join(entries[index] for index in range(704, 736))


def validate_program(rom, model, region='ntsc'):
    mapping = (0x30, 0xE3, 9, 0) if model == 'sgb2' else (0x20, 0xE3, 8, 0)
    if len(rom) != ROM_SIZES[model] or rom[0x7FD5:0x7FD9] != bytes(mapping):
        raise ValueError(f'{model}: invalid SGB LoROM layout')
    serial = b'042J' if model == 'sgb2' else b'GBB1'
    title = b'Super GAMEBOY2' if model == 'sgb2' else b'Super GAMEBOY'
    if (rom[0x7FB2:0x7FB6] != serial or rom[0x7FC0:0x7FD5].rstrip() != title
            or rom[0x7FD9] != REGION_CODES[region] or rom[0x7FDA] != 0x33):
        raise ValueError(f'{model}: invalid board identification')
    reset = int.from_bytes(rom[0x7FFC:0x7FFE], 'little')
    if not 0x8000 <= reset < 0xFFB0 or rom[reset - 0x8000] != 0x78:
        raise ValueError(f'{model}: invalid reset vector')
    complement = int.from_bytes(rom[0x7FDC:0x7FDE], 'little')
    checksum = int.from_bytes(rom[0x7FDE:0x7FE0], 'little')
    if complement ^ checksum != 0xFFFF or sum(rom) & 0xFFFF != checksum:
        raise ValueError(f'{model}: invalid LoROM checksum')


def build_program(directory, model, tools, region, *, vendor_cache_page, custom_palette=False,
                  palette_passwords=False, palette_indices=False, palette_presets=False):
    obj = directory / 'host.o'
    linked = directory / 'host.bin'
    defines = ['-D', f'SGB2={int(model == "sgb2")}', '-D', f'REGION={REGION_CODES[region]}',
               '-D', f'VENDOR_CACHE_PAGE={vendor_cache_page}']
    if custom_palette:
        defines += ['-D', 'CUSTOM_INITIAL_PALETTE=1']
    if palette_passwords or palette_indices:
        defines += ['-D', 'LOCAL_PALETTE_PASSWORDS=1']
    if palette_passwords:
        defines += ['-D', 'LOCAL_PALETTE_PASSWORD_OVERRIDES=1']
    if palette_indices:
        defines += ['-D', 'LOCAL_PALETTE_INDICES=1']
    if palette_presets:
        defines += ['-D', 'LOCAL_PALETTE_PRESETS=1']
    run(tools.ca65, '--bin-include-dir', directory, *defines, '-o', obj, FIRMWARE / 'host.asm')
    run(tools.ld65, '-C', FIRMWARE / 'lorom.cfg', '-o', linked, obj)
    rom = bytearray(linked.read_bytes())
    if len(rom) != 0x20000 or any(rom[0x7FDC:0x7FE0]):
        raise ValueError('unexpected linked ROM layout or checksum placeholders')
    rom.extend(bytes(ROM_SIZES[model] - len(rom)))
    checksum = (sum(rom) + 0x1FE) & 0xFFFF
    rom[0x7FDC:0x7FE0] = (checksum ^ 0xFFFF).to_bytes(2, 'little') + checksum.to_bytes(2, 'little')
    validate_program(rom, model, region)
    return bytes(rom)


def build_fixture(directory, tools, *, witness='viewport'):
    obj = directory / 'viewport.o'
    linked = directory / 'viewport.gb'
    defines = ['-DGBB_COMMAND_WITNESS=1'] if witness not in (
        'viewport', 'battery', 'lcd', 'video-rate', 'video-rate-all-rows') else []
    if witness == 'battery':
        defines.append('-DGBB_BATTERY_WITNESS=1')
    if witness in ('attributes', 'attribute-bounds', 'attribute-divider'):
        defines.append('-DGBB_ATTRIBUTE_WITNESS=1')
    if witness == 'attribute-bounds':
        defines.append('-DGBB_ATTRIBUTE_BOUNDS_WITNESS=1')
    if witness == 'attribute-divider':
        defines.append('-DGBB_ATTRIBUTE_DIVIDER_WITNESS=1')
    if witness in ('transfers', 'masked-palettes'):
        defines.append('-DGBB_TRANSFER_WITNESS=1')
    if witness == 'masked-palettes':
        defines.append('-DGBB_MASKED_PALETTE_WITNESS=1')
    if witness in ('attribute-files', 'attribute-only'):
        defines.append('-DGBB_ATTRIBUTE_FILE_WITNESS=1')
    if witness == 'attribute-only':
        defines.append('-DGBB_ATTRIBUTE_ONLY_WITNESS=1')
    if witness == 'borders':
        defines.append('-DGBB_BORDER_WITNESS=1')
    if witness == 'multiplayer':
        defines.append('-DGBB_MULTIPLAYER_WITNESS=1')
    if witness in ('audio', 'all-effects', 'resident-music'):
        defines.append('-DGBB_AUDIO_WITNESS=1')
    if witness == 'all-effects':
        defines.append('-DGBB_EFFECT_WITNESS=1')
    if witness == 'resident-music':
        defines.append('-DGBB_RESIDENT_MUSIC_WITNESS=1')
    if witness == 'sound-transfers':
        defines.append('-DGBB_SOUND_TRANSFER_WITNESS=1')
    if witness == 'wram':
        defines.append('-DGBB_WRAM_WITNESS=1')
    if witness == 'attraction':
        defines.append('-DGBB_ATTRACTION_WITNESS=1')
    if witness == 'retail-commands':
        defines.append('-DGBB_RETAIL_COMMAND_WITNESS=1')
    if witness == 'menu-commands':
        defines.append('-DGBB_MENU_COMMAND_WITNESS=1')
    if witness == 'lcd':
        defines.append('-DGBB_LCD_WITNESS=1')
    if witness in ('video-rate', 'video-rate-all-rows'):
        defines.append('-DGBB_VIDEO_RATE_WITNESS=1')
    if witness == 'video-rate-all-rows':
        defines.append('-DGBB_VIDEO_RATE_ALL_ROWS=1')
    run(tools.rgbasm, '-Wall', '-Wextra', '-I', str(FIXTURE.parent) + '/', *defines, '-o', obj, FIXTURE)
    run(tools.rgblink, '-o', linked, obj)
    rom = bytearray(linked.read_bytes())
    if len(rom) > 0x8000 or rom[0x100:0x104] != bytes.fromhex('00 c3 50 01'):
        raise ValueError('invalid fixture entry or linked size')
    rom.extend(bytes(0x8000 - len(rom)))
    if any(rom[0x104:0x150]):
        raise ValueError('fixture code overlaps cartridge header')
    rom[0x104:0x134] = LOGO
    rom[0x134:0x140] = {'viewport': b'GBB SGB TEST', 'commands': b'GBB SGB CMDS',
                       'battery': b'GBB SGB SRAM',
                       'video-rate': b'GBB SGB RATE',
                       'video-rate-all-rows': b'GBB SGB ROWS',
                       'attributes': b'GBB SGB ATTR', 'transfers': b'GBB SGB XFER',
                       'masked-palettes': b'GBB SGB XFER',
                       'attribute-bounds': b'GBB SGB RECT',
                       'attribute-divider': b'GBB SGB RECT',
                       'attribute-files': b'GBB SGB ATF ', 'attribute-only': b'GBB SGB ATF ',
                       'borders': b'GBB SGB BDR ',
                       'multiplayer': b'GBB SGB PADS', 'audio': b'GBB SGB TONE',
                       'all-effects': b'GBB SGB FX  ',
                       'resident-music': b'GBB SGB BGM ',
                       'sound-transfers': b'GBB SGB SONG', 'wram': b'GBB SGB WRAM',
                       'attraction': b'GBB SGB IDLE', 'lcd': b'GBB SGB LCD ',
                       'retail-commands': b'GBB SGB CTRL', 'menu-commands': b'GBB SGB MENU'}[witness]
    rom[0x144:0x146] = b'00'
    rom[0x146] = 3               # SGB support
    rom[0x14B] = 0x33
    if witness == 'battery':
        rom[0x147] = 0x03       # MBC1 + RAM + battery.
        rom[0x149] = 0x02       # 8 KiB SRAM.
    return checksums(rom)


def build(tools, *, firmware_only=False, custom_palette=None, palette_passwords=None, palette_indices=None,
          palette_presets=None):
    files = {}
    with tempfile.TemporaryDirectory(prefix='gbb-sgb-portable-') as scratch:
        directory = Path(scratch)
        vendor, extension = build_vendor_payload(portable=True)
        (directory / 'vendor-spc.bin').write_bytes(vendor)
        (directory / 'vendor-extension.bin').write_bytes(extension)
        # Place the cache as high as possible below the echo/sample ceiling.
        # Packed samples grow upward. Before promotion the resident player
        # keeps DSP echo writes disabled, so the unused ceiling is safe.
        cache_page = (0xFF00 - len(vendor)) >> 8
        if len(vendor) % 256:
            raise ValueError('SPC driver must occupy whole pages before the extension')
        if cache_page < 0x5E:
            raise ValueError('SPC cache does not fit above the installed driver')
        if 0x5000 + len(extension) > 0x5DB0:
            raise ValueError('SPC extension overlaps packed samples')
        promote = assemble((FIRMWARE / 'vendor_promote.asm').read_text(), 'spc', 0x4F00,
                           {'main_pages': len(vendor) >> 8,
                            'cache_page': cache_page,
                            'cursor_lo': 0x3F, 'cursor_hi': 0x4F})
        # Leave the saved fade above the timer helper. The cold loader
        # sends exactly 64 bytes of copier code in its final IPL block.
        if not 0x40 < len(promote) <= 0x7D or len(extension) + 0x40 != 0xB9F:
            raise ValueError('SPC cache copier overlaps state or changes the cold upload layout')
        (directory / 'vendor-promote.bin').write_bytes(promote[:0x40])
        (directory / 'resident-spc.bin').write_bytes(build_spc_payload(
            portable_effects=True, promotion_clock=promote[0x40:]))
        cleanup = assemble((FIRMWARE / 'vendor_cache_cleanup.asm').read_text(), 'spc', 0x4F00)
        if len(cleanup) > 0x7D:
            raise ValueError('SPC cache cleanup overlaps the saved fade at $4F7D–$4F7F')
        (directory / 'vendor-cache-cleanup.bin').write_bytes(cleanup)
        shift = assemble((FIRMWARE / 'vendor_sample_shift.asm').read_text(), 'spc', 0x5B80)
        if len(shift) > 0xA0:
            raise ValueError('SPC sample mover overlaps its arguments')
        (directory / 'vendor-sample-shift.bin').write_bytes(shift)
        scatter = assemble((FIRMWARE / 'vendor_sample_scatter.asm').read_text(), 'spc', 0x5B80)
        if len(scatter) > 0xA0:
            raise ValueError('SPC sample scatter overlaps its arguments')
        (directory / 'vendor-sample-scatter.bin').write_bytes(scatter)
        (directory / 'cartridge-logo.bin').write_bytes(LOGO)
        if custom_palette is not None:
            code = parse_palette_code(custom_palette)
            (directory / 'custom-palette.bin').write_bytes(word_bytes(code))
        if palette_passwords is not None:
            (directory / 'palette-passwords.bin').write_bytes(palette_passwords)
        if palette_indices is not None:
            (directory / 'palette-indices.bin').write_bytes(palette_indices)
            if palette_passwords is not None:
                (directory / 'palette-aliases.bin').write_bytes(palette_index_aliases(palette_indices))
        if palette_presets is not None:
            (directory / 'palette-presets.bin').write_bytes(palette_presets)
        for model in ('sgb1', 'sgb2'):
            program = build_program(directory, model, tools, tools.region,
                                    custom_palette=custom_palette is not None,
                                    palette_passwords=palette_passwords is not None,
                                    palette_indices=palette_indices is not None,
                                    palette_presets=palette_presets is not None,
                                    vendor_cache_page=cache_page)
            boot = directory / f'{model}.boot.rom'
            run(sys.executable, ROOT / 'scripts/build_dmg_boot_rom.py', '--model',
                'sgb' if model == 'sgb1' else 'sgb2', '--check', '--output', boot,
                '--rgbasm', tools.rgbasm, '--rgblink', tools.rgblink)
            files[f'{model}.program.rom'] = program
            files[boot.name] = boot.read_bytes()
            # ares supports the cartridge's SM83 boot image as a 256-byte trailer.
            files[f'{model}.sfc'] = program + files[boot.name]
        ipl = directory / 'spc700.rom'
        run(sys.executable, ROOT / 'scripts/build_spc700_ipl.py', '--check', '--output', ipl)
        files[ipl.name] = ipl.read_bytes()
        if firmware_only:
            return files
        files.update(build_readbacks(directory, tools))
        files.update(build_serial_readbacks(directory, tools))
        files['viewport.gb'] = build_fixture(directory, tools)
        files['battery.gb'] = build_fixture(directory, tools, witness='battery')
        files['video-rate.gb'] = build_fixture(directory, tools, witness='video-rate')
        files['video-rate-all-rows.gb'] = build_fixture(directory, tools, witness='video-rate-all-rows')
        files['display-commands.gb'] = build_fixture(directory, tools, witness='commands')
        files['attribute-commands.gb'] = build_fixture(directory, tools, witness='attributes')
        files['attribute-bounds.gb'] = build_fixture(directory, tools, witness='attribute-bounds')
        files['attribute-divider.gb'] = build_fixture(directory, tools, witness='attribute-divider')
        files['palette-transfer.gb'] = build_fixture(directory, tools, witness='transfers')
        files['masked-palettes.gb'] = build_fixture(directory, tools, witness='masked-palettes')
        files['attribute-files.gb'] = build_fixture(directory, tools, witness='attribute-files')
        files['attribute-only.gb'] = build_fixture(directory, tools, witness='attribute-only')
        files['border-commands.gb'] = build_fixture(directory, tools, witness='borders')
        files['multiplayer.gb'] = build_fixture(directory, tools, witness='multiplayer')
        files['audio-commands.gb'] = build_fixture(directory, tools, witness='audio')
        files['all-effects.gb'] = build_fixture(directory, tools, witness='all-effects')
        files['resident-music.gb'] = build_fixture(directory, tools, witness='resident-music')
        files['sound-transfers.gb'] = build_fixture(directory, tools, witness='sound-transfers')
        files['wram-commands.gb'] = build_fixture(directory, tools, witness='wram')
        files['attraction.gb'] = build_fixture(directory, tools, witness='attraction')
        files['retail-commands.gb'] = build_fixture(directory, tools, witness='retail-commands')
        files['menu-commands.gb'] = build_fixture(directory, tools, witness='menu-commands')
        files['lcd-lifecycle.gb'] = build_fixture(directory, tools, witness='lcd')
        files['uploaded-music.gb'] = build_vendor_fixture('split-assets')
        files['uploaded-music-stop.gb'] = build_vendor_fixture('stop')
        files['uploaded-music-effects.gb'] = build_vendor_fixture('effects')
        files['uploaded-music-effects-after-startup.gb'] = build_vendor_fixture('effects-after-startup')
        files['uploaded-music-effects-allocation.gb'] = build_vendor_fixture('effects-allocation')
        files['uploaded-music-fade.gb'] = build_vendor_fixture('fade')
        for variant in LONG_SCORE_CASES:
            files[f'uploaded-music-{variant}.gb'] = long_score(variant)
        for variant in EMPTY_CHANNEL_CASES:
            files[f'uploaded-music-{variant}.gb'] = empty_channel_score(variant)
        for variant in (LIVE_TEMPO_CASES + TEMPO_ORDER_CASES + SONG_GAIN_ORDER_CASES + VOICE_GAIN_ORDER_CASES
                        + SOLO_GAIN_CASES + PAN_CANCEL_CASES + PAN_ASSIGN_CASES
                        + PATTERN_LEADING_CASES + PATTERN_CARRY_CASES + VOICE_FADE_CASES
                        + PATTERN_TAIL_PAN_CASES + PATTERN_TAIL_GAIN_CASES + SOLO_TAIL_GAIN_CASES
                        + VOICE_BOUNDARY_CASES
                        + PAIRED_ENVELOPE_CASES + PAIRED_SLIDE_CASES + PAIRED_TREMOLO_CASES + ENVELOPE_SLIDE_CASES):
            files[f'uploaded-music-{variant}.gb'] = build_vendor_fixture(variant)
        for variant in (SOUND_UPLOAD_ORDER_CASES + ASSET_RELOCATION_CASES + ASSET_STREAM_CASES + CACHE_RESUME_CASES
                        + tuple(ACTIVE_CATALOG_ORDERS) + tuple(BOUND_CATALOG_UPDATES) + tuple(BOUND_SAMPLE_UPDATES)
                        + tuple(BRR_SPLIT_CASES) + tuple(BRR_ALTERNATE_LOOP_CASES) + tuple(APPENDED_SAMPLE_CASES)
                        + tuple(LEGACY_SCORE_SAMPLE_CASES)
                        + SCORE_RANGE_CASES + PHRASE_BRANCH_CASES
                        + tuple(PATTERN_HANDOFF_CASES) + (ASSET_TUNING_CASE,)):
            files[f'uploaded-music-{variant}.gb'] = build_vendor_fixture(variant)
        for case in BOUNDARY_CASES:
            files[f'uploaded-music-pattern-{case}.gb'] = build_vendor_fixture(f'pattern-{case}')
        for case in BOUNDARY_CONTROL_CASES:
            files[f'uploaded-music-boundary-{case}.gb'] = build_vendor_fixture(f'boundary-{case}')
        for variant in (*TRANSPOSE_OWNER_CASES, *TRANSPOSE_TAIL_CASES,
                        'tie', 'tie-rest', 'tie-invalid', 'directory', 'transpose', 'tune',
                        'tempo-fade', 'tempo-zero', 'tempo-steady', 'vibrato', 'vibrato-steady',
                        'tempo-paired', 'tempo-paired-fade', 'tempo-paired-steady',
                        'volume-paired', 'volume-paired-fade', 'volume-paired-steady',
                        'vibrato-fade', 'vibrato-fade-zero', 'vibrato-fade-paired', 'tremolo',
                        'long-form', 'long-form-invalid', 'poly-tie', 'poly-tie-rest',
                        'poly-tie-invalid', 'repeat-two', 'repeat-loop', 'repeat-invalid',
                        'pan-phase', 'pan-phase-paired', 'mix-slide-pan', 'mix-slide-voice',
                        'mix-slide-global', 'mix-slide-pan-zero', 'mix-slide-paired',
                        'inherit-solo', 'inherit-paired',
                        'pitch-slide-up', 'pitch-slide-down', 'pitch-slide-asset', 'pitch-slide-invalid',
                        'echo-slide', 'echo-slide-zero', 'echo-slide-off',
                        'echo-paired', 'echo-paired-zero', 'echo-paired-off', 'echo-paired-send',
                        'echo-paired-setup', 'echo-restart', *ECHO_CHAIN_PLAYBACK_CASES, *ECHO_PRELOAD_CASES,
                        'percussion', 'percussion-paired', 'percussion-invalid', 'percussion-resident-tail',
                        *RESIDENT_CATALOG_CASES, *LOW_SAMPLE_SOURCE_CASES,
                        'percussion-late-owner', 'percussion-late-peer',
                        'pitch-envelope-to', 'pitch-envelope-from',
                        'asset-redirect', 'asset-redirect-invalid', 'asset-pair', 'asset-pair-invalid',
                        'asset-packed', 'asset-packed-invalid', 'asset-extended', 'asset-extended-invalid',
                        'vibrato-paired', 'vibrato-paired-steady'):
            files[f'uploaded-music-{variant}.gb'] = build_vendor_fixture(variant)
        for voice in range(8):
            variant = f'voice-{voice}'
            files[f'uploaded-music-{variant}.gb'] = build_vendor_fixture(variant)
        for case in NOISE_CASES:
            files[f'uploaded-music-noise-{case}.gb'] = build_noise_fixture(case)
        for tracks in ('solo', 'paired'):
            for case in (*SLIDE_CONTEXT_CASES, *SLIDE_RELEASE_CASES, *SLIDE_OVERLAP_CASES):
                files[f'uploaded-music-slide-context-{tracks}-{case}.gb'] = build_slide_context(
                    case, paired=tracks == 'paired')
        files['uploaded-music-invalid.gb'] = build_vendor_fixture('dry', 'late-opcode')
        files['uploaded-music-calls.gb'] = build_subroutine_fixture('thrice')
        for case in ZERO_CALL_CASES:
            files[f'uploaded-music-{case}.gb'] = build_zero_call(case)
        files['uploaded-music-call-replaces-return.gb'] = build_nested()
        files['uploaded-music-call-recursive-invalid.gb'] = build_nested(recursive=True)
        files['uploaded-music-duet.gb'] = build_phrase_fixture('short-first')
        for mask in (0, 4, 8):
            files[f'uploaded-music-duet-rest-{mask}.gb'] = build_phrase_fixture(first_note_mask=mask)
        for voice in (2, 3):
            files[f'uploaded-music-solo-{voice}.gb'] = build_sparse_fixture(case=f'solo-{voice}')
        files['uploaded-music-multi.gb'] = build_multi_fixture()
        files['uploaded-music-multi-async.gb'] = build_multi_fixture(asynchronous=True)
        files['uploaded-music-multi-invalid.gb'] = build_multi_fixture(invalid=True)
        for variant in ('outer', 'middle', 'all', 'invalid'):
            files[f'uploaded-music-poly-{variant}.gb'] = build_polyphonic_fixture(variant)
        for variant in (*SETTLED_GAIN_WITNESSES, *SOLO_ECHO_WITNESSES, *PAIRED_ECHO_WITNESSES):
            original = 'uploaded-music.gb' if variant == 'split-assets' else f'uploaded-music-{variant}.gb'
            files[f'uploaded-music-{variant}-settled-gain.gb'] = settled_gain_cartridge(files[original])
        # Use the same command witness with each independent header condition.
        commands = files['display-commands.gb']
        dmg = bytearray(commands)
        dmg[0x146] = 0
        files['header-dmg.gb'] = checksums(dmg)
        for scenario, title, licensee in (
                ('marioland', b'SUPER MARIOLAND', 1), ('marioland2', b'MARIOLAND2', 1),
                ('same-prefix', b'SUPER MARIOLANDX', 1), ('same-title', b'SUPER MARIOLAND', 2),
                ('alleyway', b'ALLEY WAY', 1), ('baseball', b'BASEBALL', 1),
                ('dr-mario', b'DR.MARIO', 1), ('golf', b'GOLF', 1),
                ('f1race', b'F1RACE', 1), ('gbwars', b'GBWARS', 1),
                ('hoshinoka-bi', b'HOSHINOKA-BI', 1), ('mario-yoshi', b'MARIO & YOSHI', 1),
                ('qix', b'QIX', 1), ('qix-other-license', b'QIX', 2),
                ('solarstriker', b'SOLARSTRIKER', 1),
                ('x', b'X', 1), ('x-prefix', b'XENON', 1),
                ('yakuman', b'YAKUMAN', 1), ('yoshi-cookie', b"YOSHI'S COOKIE", 1),
                ('kaeru', b'KAERUNOTAMENI', 1), ('kaeru-other-license', b'KAERUNOTAMENI', 2),
                ('kaeru-prefix', b'KAERUNOTAMENIX', 1), ('balloon-kid', b'BALLOON KID', 1),
                ('zelda', b'ZELDA', 1), ('zelda-other-license', b'ZELDA', 2),
                ('kid-icarus', b'KID ICARUS', 1), ('kirby', b'KIRBY DREAM LAND', 1),
                ('kirby-pinball', b"KIRBY'S PINBALL", 1),
                ('kirby-pinball-other-license', b"KIRBY'S PINBALL", 2),
                ('wario', b'SUPERMARIOLAND3', 1),
                ('world-cup', b'WORLD CUP', 1),
                ('tetris-2', b'TETRIS2', 1),
                ('cookie-japan', b'YOSSY NO COOKIE', 1),
                ('yoshi-japan', b'YOSSY NO TAMAGO', 1),
                ('metroid2', b'METROID2', 1), ('tennis', b'TENNIS', 1), ('tetris', b'TETRIS', 1)):
            automatic = dmg.copy()
            automatic[0x134:0x144] = title.ljust(16, b'\0')
            automatic[0x14B] = licensee
            files[f'header-{scenario}.gb'] = checksums(automatic)
        for scenario, title, licensee, license_code, cgb in (
                ('marioland-new-license', b'SUPER MARIOLAND', 0x33, b'01', 0),
                ('marioland2-alternate', b'MARIOLAND2', 2, b'00', 0),
                ('marioland-dual', b'SUPER MARIOLAND', 1, b'00', 0x80),
                ('alleyway-unlicensed', b'ALLEY WAY', 0, b'00', 0),
                ('tetris-unrelated', b'TETRIS', 0xA4, b'00', 0),
                ('tetris-prefix', b'TETRISX', 1, b'00', 0)):
            automatic = dmg.copy()
            automatic[0x134:0x144] = title.ljust(16, b'\0')
            automatic[0x143] = cgb
            automatic[0x144:0x146] = license_code
            automatic[0x14B] = licensee
            files[f'header-{scenario}.gb'] = checksums(automatic)
        dmg = bytearray(commands)
        dmg[0x14B] = 1
        files['header-old-license.gb'] = checksums(dmg)
        damaged = bytearray(commands)
        damaged[0x104] ^= 1
        files['header-invalid-logo.gb'] = checksums(damaged)
        damaged = bytearray(commands)
        damaged[0x14D] ^= 1
        total = (sum(damaged[:0x14e]) + sum(damaged[0x150:])) & 0xFFFF
        damaged[0x14e:0x150] = total.to_bytes(2, 'big')
        files['header-invalid-checksum.gb'] = bytes(damaged)
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='new output directory')
    parser.add_argument('--region', choices=tuple(REGION_CODES), default='ntsc',
                        help='target video timing declared to the SNES emulator')
    parser.add_argument('--firmware-only', action='store_true',
                        help='export both program and bootstrap images and the open IPL without test cartridges')
    parser.add_argument('--custom-palette', type=parse_palette_code,
                        help='seed the Custom slot on reset with four RGB555 words in shade order')
    parser.add_argument('--palette-passwords', type=Path,
                        help='enable local decimal palette codes using a caller-supplied mapping file')
    parser.add_argument('--palette-indices', type=Path,
                        help='replace the authored decimal color grid with caller-supplied per-shade RGB555 values')
    parser.add_argument('--palette-presets', type=Path,
                        help='load all 32 user presets from rows 704–735 of a local decimal index table')
    for tool in ('ca65', 'ld65', 'rgbasm', 'rgblink'):
        parser.add_argument(f'--{tool}', default=tool)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('output directory already exists')
    try:
        passwords = read_palette_passwords(args.palette_passwords) if args.palette_passwords else None
        if args.palette_indices:
            indices, index_count = read_palette_indices(args.palette_indices)
        elif passwords is not None:
            # A build with an explicit password list can still use a closed list.
            indices, index_count = None, 0
        else:
            indices, index_count = standard_palette_indices(), 1000
        presets = read_palette_presets(args.palette_presets) if args.palette_presets else None
    except (OSError, ValueError) as error:
        parser.error(str(error))
    files = build(args, firmware_only=args.firmware_only, custom_palette=args.custom_palette,
                  palette_passwords=passwords, palette_indices=indices, palette_presets=presets)
    manifest = {
        'scope': ('portable SGB1 and SGB2 firmware' if args.firmware_only
                  else 'portable SGB1 and SGB2 firmware with independent test cartridges'),
        'region': args.region,
        'files': {name: {'size': len(image), 'sha256': hashlib.sha256(image).hexdigest()}
                  for name, image in sorted(files.items())},
    }
    if args.custom_palette is not None:
        manifest['custom_palette'] = args.custom_palette
    if passwords is not None:
        manifest['palette_passwords'] = {'entries': len(passwords) // 14,
                                         'sha256': hashlib.sha256(passwords).hexdigest()}
    if indices is not None:
        manifest['palette_indices'] = {'entries': index_count, 'sha256': hashlib.sha256(indices).hexdigest()}
        if args.palette_indices is None:
            manifest['palette_indices']['source'] = 'authored-rgb-grid'
    if presets is not None:
        manifest['palette_presets'] = {'entries': 32, 'sha256': hashlib.sha256(presets).hexdigest()}
    args.output.mkdir(parents=True, exist_ok=False)
    for name, image in files.items():
        (args.output / name).write_bytes(image)
    (args.output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    (args.output / 'SHA256SUMS').write_text(''.join(f'{record["sha256"]}  {name}\n'
                                                 for name, record in manifest['files'].items()))


if __name__ == '__main__':
    main()
