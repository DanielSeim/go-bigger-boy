#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check portable SGB legacy sound entries and SPC port ownership in GBB."""

import argparse
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    for tool in ('ca65', 'ld65', 'rgbasm', 'rgblink'):
        parser.add_argument(f'--{tool}', default=tool)
    args = parser.parse_args()
    scripts = ROOT / 'scripts'
    tool_args = [item for name in ('ca65', 'ld65', 'rgbasm', 'rgblink')
                 for item in (f'--{name}', getattr(args, name))]
    try:
        with TemporaryDirectory(prefix='gbb-sgb-sound-hook-contract-') as name:
            work = Path(name)
            for region in ('ntsc', 'pal'):
                suite = work / region
                subprocess.run([sys.executable, '-B', scripts / 'build_sgb_portable.py', suite,
                                '--firmware-only', '--region', region, *tool_args], check=True, timeout=90)
                for model in ('sgb1', 'sgb2'):
                    for scenario, options in (('c573', ('--hook', 'c573')), ('c576', ('--hook', 'c576')),
                                              ('ownership', ('--port-ownership',))):
                        print(f'{region} {model} {scenario}', flush=True)
                        subprocess.run([sys.executable, '-B', scripts / 'probe_sgb_apu_takeover.py',
                                        args.trace.resolve(), suite, work / f'{region}-{model}-{scenario}.json',
                                        '--model', model, *options], check=True, timeout=90)
    except (OSError, subprocess.SubprocessError) as error:
        parser.exit(1, f'portable SGB sound-hook contract failed: {error}\n')


if __name__ == '__main__':
    main()
