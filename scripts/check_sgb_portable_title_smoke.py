#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Play a caller-supplied cartridge for a bounded, observable SGB smoke check."""

import argparse
from array import array
import hashlib
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from check_sgb_portable_libretro import Harness, WIDTH


STEPS = ((850, ()), (4, ('start',)), (80, ()), (4, ('a',)),
         (130, ()), (20, ('right',)), (45, ()))


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def viewport_rgb(screen):
    return b''.join(screen[(y * WIDTH + 48) * 3:(y * WIDTH + 208) * 3]
                    for y in range(40, 184))


def measure(core, firmware, cartridge, cartridge_sha, region, model):
    with TemporaryDirectory(prefix='gbb-sgb-title-smoke-') as name:
        work = Path(name)
        game = work / 'game.gb'
        shutil.copyfile(cartridge, game)
        if sha256(game) != cartridge_sha:
            raise ValueError('cartridge changed while preparing the isolated run')
        harness = Harness(core, work)
        harness.core.retro_init()
        try:
            harness.load(firmware, game)
            try:
                if harness.core.retro_get_region() != region:
                    raise ValueError('core reported a different video region')
                stages = []
                for index, (frames, buttons) in enumerate(STEPS):
                    viewports = []
                    harness.samples = array('h')
                    harness.exercise(work, model, f'stage-{index}', frames, pads=(buttons,),
                                     verifier=lambda rgb: viewports.append(viewport_rgb(rgb)),
                                     capture=False)
                    viewport, = viewports
                    stages.append({
                        'frames': frames, 'buttons': buttons,
                        'viewport_sha256': hashlib.sha256(viewport).hexdigest(),
                        'pcm_frames': len(harness.samples) // 2,
                        'pcm_peak': max(map(abs, harness.samples), default=0),
                    })
            finally:
                harness.core.retro_unload_game()
        finally:
            harness.core.retro_deinit()
    return stages


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('core', type=Path)
    parser.add_argument('suite', type=Path)
    parser.add_argument('model', choices=('sgb1', 'sgb2'))
    parser.add_argument('cartridge', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    suite, core, cart = (path.resolve() for path in (args.suite, args.core, args.cartridge))
    try:
        if args.output.exists() or args.output.is_symlink():
            raise ValueError('report already exists')
        manifest = json.loads((suite / 'manifest.json').read_text())
        region = manifest['region']
        firmware = suite / f'{args.model}.sfc'
        image_sha = sha256(firmware)
        if image_sha != manifest['files'][firmware.name]['sha256']:
            raise ValueError('firmware differs from the suite manifest')
        if not 32768 <= cart.stat().st_size <= 8 * 1024 * 1024:
            raise ValueError('expected a raw Game Boy cartridge of 32 KiB to 8 MiB')
        cart_sha = sha256(cart)
        stages = measure(core, firmware, cart, cart_sha,
                         {'ntsc': 0, 'pal': 1}[region], int(args.model[-1]))
        distinct = len({stage['viewport_sha256'] for stage in stages})
        audible = stages[-1]['pcm_peak'] >= 32
        report = {'schema': 'gbb-sgb-title-smoke-v1', 'model': args.model, 'region': region,
                  'core_sha256': sha256(core), 'cartridge_sha256': cart_sha,
                  'firmware_sha256': image_sha, 'distinct_viewports': distinct,
                  'final_audio_audible': audible, 'stages': stages}
        with args.output.open('x') as output:
            json.dump(report, output, indent=2)
            output.write('\n')
        if distinct < 2 or not audible:
            raise ValueError(f'smoke check observed {distinct} pictures and final PCM peak '
                             f'{stages[-1]["pcm_peak"]}')
    except (OSError, KeyError, RuntimeError, ValueError) as error:
        parser.exit(1, f'SGB title smoke check failed: {error}\n')


if __name__ == '__main__':
    main()
