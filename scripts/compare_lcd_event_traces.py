#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Find the FIRST differing bracketed LCD/PPU event; do not align final images."""
import argparse
import json
from pathlib import Path

KINDS = ('lcd_edge', 'ly_transition', 'vblank_entry', 'frame_notification')


def categories(rows):
    result = {key: [] for key in KINDS}
    for row in rows:
        kind = row['event']
        if kind == 'lcdc_write' and (row['old'] ^ row['value']) & 128:
            result['lcd_edge'].append((bool(row['value'] & 128), row))
        elif kind == 'ppu_transition':
            if row['old_ly'] != row['ly']:
                result['ly_transition'].append((row['ly'], row))
            if row['old_mode'] != 1 and row['mode'] == 1:
                result['vblank_entry'].append((row['ly'], row))
        elif kind == 'frame_notification':
            result[kind].append((row['count'], row))
    return result


def compare(left, right):
    a, b = categories(left), categories(right)
    differences = {}
    for kind in KINDS:
        mismatch = None
        for index in range(max(len(a[kind]), len(b[kind]))):
            x = a[kind][index] if index < len(a[kind]) else None
            y = b[kind][index] if index < len(b[kind]) else None
            reason = ('missing_event' if x is None or y is None else
                      'event_value' if x[0] != y[0] else
                      'disjoint_clock_intervals' if max(x[1]['begin_8mhz'], y[1]['begin_8mhz'])
                      > min(x[1]['end_8mhz'], y[1]['end_8mhz']) else None)
            if reason:
                mismatch = dict(index=index, reason=reason,
                                gbb=x[1] if x else None, sameboy=y[1] if y else None)
                break
        differences[kind] = dict(gbb_events=len(a[kind]), sameboy_events=len(b[kind]),
                                 first_observed_difference=mismatch)
    return dict(schema='gbb-lcd-event-comparison-v1', qualification=False,
                # Overlapping observation brackets do not establish exact edge equality.
                anchor='elapsed_8mhz_after_boot_unmap_pc_0100', categories=differences)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('gbb', type=Path)
    parser.add_argument('sameboy', type=Path)
    args = parser.parse_args()
    try:
        def load(path):
            if path.stat().st_size > 64 * 1024 * 1024:
                raise ValueError('trace too large')
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            if len(rows) > 262144:
                raise ValueError('trace exceeds event limit')
            previous = 0
            for row in rows:
                begin, end = row['begin_8mhz'], row['end_8mhz']
                if (type(begin) is not int or type(end) is not int or
                        not 0 <= begin <= end <= 200020000 or end < previous or
                        row['event'] not in ('lcdc_write', 'ppu_transition', 'frame_notification')):
                    raise ValueError('invalid event interval')
                previous = end
            return rows
        report = compare(load(args.gbb), load(args.sameboy))
        print(json.dumps(report, indent=2))
        return int(any(row['first_observed_difference'] for row in report['categories'].values()))
    except (OSError, KeyError, ValueError, TypeError) as error:
        parser.exit(2, f'LCD trace comparison failed: {error}\n')


if __name__ == '__main__':
    raise SystemExit(main())
