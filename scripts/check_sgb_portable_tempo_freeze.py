#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify that a frozen SGB score sustains, stops, and restarts in Libretro."""

import argparse
from array import array
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from check_sgb_portable_libretro import Harness
from check_sgb_portable_suite import verify_inventory
from probe_sgb_tempo_freeze import CONTROLS, build


def intervals(peaks):
    """Join active fields across the short gaps inside the authored waveforms."""
    activity = []
    for frame, peak in enumerate(peaks):
        # A long, quiet sustained note can fall well below its onset.
        # The idle witness stays at peak 1 and the steady release fades quickly.
        if frame < 65 or peak < 8:
            continue
        if activity and frame - activity[-1][1] <= 8:
            activity[-1][1] = frame
        else:
            activity.append([frame, frame])
    return activity


def observe(core, suite, model, case, paired, region):
    firmware = suite / f'{model}.sfc'
    image = build(CONTROLS[case], paired)
    with TemporaryDirectory(prefix='gbb-sgb-tempo-libretro-') as name:
        work = Path(name)
        game = work / 'score.gb'
        game.write_bytes(image)
        harness = Harness(core, work)
        harness.core.retro_init()
        try:
            harness.load(firmware, game)
            try:
                if harness.core.retro_get_region() != {'ntsc': 0, 'pal': 1}[region]:
                    raise ValueError('core reported a different video region')
                harness.core.retro_set_video_refresh(harness.discard_video_callback)
                peaks = []
                for _ in range(370):
                    harness.samples = array('h')
                    harness.core.retro_run()
                    peaks.append(max(map(abs, harness.samples), default=0))
            finally:
                harness.core.retro_unload_game()
        finally:
            harness.core.retro_deinit()
    return {'region': region, 'model': model, 'case': case, 'tracks': 'paired' if paired else 'solo',
            'cartridge_sha256': hashlib.sha256(image).hexdigest(),
            'firmware_sha256': hashlib.sha256(firmware.read_bytes()).hexdigest(),
            'core_sha256': hashlib.sha256(core.read_bytes()).hexdigest(),
            'pcm_peaks': peaks, 'active_intervals': intervals(peaks)}


def verify(report):
    activity = report['active_intervals']
    if len(activity) != 2 or activity[1][0] - activity[0][1] < 30:
        raise ValueError(f'expected two score intervals separated by a quiet stop: {activity}')
    first_end, second_start = activity[0][1], activity[1][0]
    if max(report['pcm_peaks'][first_end + 12:second_start]) > 2:
        raise ValueError('STOP did not restore the idle PCM floor')
    durations = [last - first + 1 for first, last in activity]
    minimum, maximum = ((60, 160) if report['case'] in ('set-zero', 'fade-zero') else (10, 25))
    if not all(minimum <= duration <= maximum for duration in durations):
        raise ValueError(f'{report["case"]}: unexpected active interval lengths {durations}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('core', type=Path)
    parser.add_argument('suite', type=Path)
    parser.add_argument('model', choices=('sgb1', 'sgb2'))
    parser.add_argument('output', type=Path)
    parser.add_argument('--tracks', choices=('solo', 'paired'), required=True)
    parser.add_argument('--case', choices=CONTROLS, required=True)
    args = parser.parse_args()
    try:
        if args.output.exists() or args.output.is_symlink():
            raise ValueError('report already exists')
        core, suite = args.core.resolve(), args.suite.resolve()
        verify_inventory(suite)
        region = json.loads((suite / 'manifest.json').read_text())['region']
        report = observe(core, suite, args.model, args.case, args.tracks == 'paired', region)
        with args.output.open('x') as output:
            json.dump(report, output, indent=2)
            output.write('\n')
        verify(report)
        print(f'{region} {args.model} {args.tracks} {args.case}: {report["active_intervals"]}')
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f'SGB tempo-freeze observation failed: {error}\n')


if __name__ == '__main__':
    main()
