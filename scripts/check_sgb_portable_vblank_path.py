#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify that the early NTSC viewport DMA preserves the ordinary commit."""

import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path


DMA_ENABLE = '420B'
TILE_BASE = '210C'
FULL_VIEWPORT_MASKS = {'40', 'C0'}
TRACE_FIELDS = 48


def verify_trace(events, first_field=650):
    early_fields = set()
    full_uploads = 0
    pending = None
    previous_clock = -1
    for row in events:
        field, clock = int(row['field']), int(row['clock'])
        event, address = row['event'], row['address']
        if not first_field <= field < first_field + TRACE_FIELDS or clock < previous_clock:
            raise ValueError('record falls outside the ordered observation window')
        previous_clock = clock
        if event == 'early':
            if pending is not None or field in early_fields:
                raise ValueError('overlapping early viewport DMA')
            if row['frame_ready'] != '1':
                raise ValueError('early viewport DMA needs a complete staged image')
            early_fields.add(field)
            pending = ('request', clock)
        if event != 'write':
            continue
        if address == DMA_ENABLE and row['value'] in FULL_VIEWPORT_MASKS:
            full_uploads += 1
        if pending is None:
            continue
        phase, start = pending
        if phase == 'request':
            if address != DMA_ENABLE or row['value'] not in FULL_VIEWPORT_MASKS:
                raise ValueError('early viewport path did not request a full upload')
            # At the execute callback the instruction has yet to write
            # $420B. Mesen delivers the bus callback for the same STA.
            if not 0 < clock - start <= 128:
                raise ValueError('early viewport request does not follow its instruction')
            pending = ('commit', clock)
        elif address == TILE_BASE:
            if clock - start < 5760 * 8 or row['value'] not in ('00', '01'):
                raise ValueError('viewport tile base switched before the full upload')
            pending = None
        elif address == DMA_ENABLE:
            raise ValueError('another DMA began before the early viewport committed')
    if not early_fields or pending is not None:
        raise ValueError('trace lacks a complete early viewport DMA sequence')
    return {'early_fields': sorted(early_fields), 'full_upload_requests': full_uploads}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path, help='bounded Mesen CSV or .csv.gz capture')
    parser.add_argument('--first-field', type=int, default=650)
    args = parser.parse_args()
    try:
        opener = gzip.open if args.trace.suffix == '.gz' else open
        with opener(args.trace, 'rt', newline='') as stream:
            result = verify_trace(csv.DictReader(stream), args.first_field)
        result['trace_sha256'] = hashlib.sha256(args.trace.read_bytes()).hexdigest()
        print(json.dumps(result, indent=2))
    except (OSError, KeyError, ValueError) as error:
        parser.exit(1, f'SGB viewport dispatch check failed: {error}\n')


if __name__ == '__main__':
    main()
