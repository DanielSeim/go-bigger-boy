#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Owned gate parameter isolation, sanitized observations and matrix rejection checks."""
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
sys.path.insert(0, str(ROOT/'tests'))
from build_sgb_gate_timing_fixture import CASES, build, score_payload
from build_sgb_timing_fixture import build as old_build, timing_payload
from check_sgb_gate_timing_reference import check_matrix, run
from check_sgb_timing_reference import observe
from probe_sgb_apu_takeover import (PORT_SEQUENCE, fixture as takeover_fixture, measure_ports,
                                    single_program_fixture, sound_hook_packets)
from probe_sgb_score_gates import CASES as PORTABLE_CASES, fixture as portable_fixture, timer_events, verify_reference
from probe_sgb_tremolo import MODULATIONS, compare_timing, fixture as tremolo_fixture, gain_events, load_reference
from check_sgb_portable_catalog_clock import REFERENCE as CATALOG_CLOCK_REFERENCE
from schedule_sgb_score import schedule
from sgb_timing_fixture_tests import trace


def matrix():
    results = []
    for model in ('sgb','sgb2'):
        for case, (tempo, art, duration) in CASES.items():
            interval = int(87000*duration/16*96/tempo)
            gate = {'control': 74000, 'half-duration': 31000, 'long-duration': 118000,
                    'half-duration-short': 20000, 'long-duration-short': 76000,
                    'middle-tempo': 55000, 'middle-tempo-short': 34500,
                    'double-tempo-short': 22500}[case]
            results.append({'model': model, 'case': case, 'tempo': tempo,
                            'articulation': art, 'duration': duration,
                            **observe(io.StringIO(trace(interval, gate)))})
    return results


class GateTimingFixtures(unittest.TestCase):
    def test_cartridge_sound_hook_targets_each_legacy_entry(self):
        baseline = single_program_fixture()
        self.assertEqual(hashlib.sha256(baseline).hexdigest(),
                         '8274080050af0d5fc78aabefd08eb25def624f7d6ddeb3c6bed0a89cef42b8e5')
        for alias, address in ((False, 0xC573), (True, 0xC576)):
            with self.subTest(address=hex(address)):
                packets = sound_hook_packets(alias)
                self.assertEqual(packets[-1][:8], bytes.fromhex('79 00 08 00 03 4c 00 09'))
                code = bytearray()
                for packet in packets[:-1]:
                    kind, target, bank, size = struct.unpack_from('<BHBB', packet)
                    self.assertEqual(len(packet), 16)
                    self.assertEqual((kind, target, bank), (0x79, 0x900 + len(code), 0))
                    self.assertLessEqual(size, 11)
                    code.extend(packet[5:5 + size])
                self.assertIn(b'\x20' + address.to_bytes(2, 'little'), code)
                rom = single_program_fixture(lead_frames=4, hook=alias)
                self.assertEqual(len(rom), 0x8000)
                self.assertEqual(rom[0x4000:], baseline[0x4000:])
                self.assertEqual((sum(rom[0x134:0x14E]) + 25) & 255, 0)
                self.assertEqual(int.from_bytes(rom[0x14E:0x150], 'big'),
                                 sum(rom[:0x14E] + rom[0x150:]) & 65535)

    def test_spc_takeover_requires_ordered_program_and_ipl_markers(self):
        rom = takeover_fixture()
        self.assertEqual(len(rom), 32768)
        self.assertEqual((sum(rom[0x134:0x14E]) + 25) & 255, 0)
        self.assertEqual(struct.unpack_from('<HH', rom, 0x4000), (257, 0x0600))
        self.assertEqual((rom[0x4004], rom[0x4104]), (0x3C, 0xC3))
        writes = [(index * 10, *pair) for index, pair in enumerate(PORT_SEQUENCE)]
        writes.insert(6, (55, 0xF4, 0xAA))  # Ordinary upload-token echo.
        measured, passed = measure_ports(writes, ipl_pair_limit=32)
        self.assertTrue(passed)
        self.assertEqual([(row['port'], row['value']) for row in measured], list(PORT_SEQUENCE))
        self.assertFalse(measure_ports(writes[:-1], ipl_pair_limit=32)[1])
        self.assertFalse(measure_ports(writes[:3] + writes[4:], ipl_pair_limit=32)[1])
        mesen_writes = [(clock // 40 * 40 + (100 if clock >= 60 else 0), port, value)
                        for clock, port, value in writes]
        self.assertTrue(measure_ports(mesen_writes, ipl_pair_limit=336)[1])

    def test_tremolo_reference_rebuilds_every_witness(self):
        path = ROOT / 'tests/fixtures/sgb/portable/tremolo-delay.json'
        cases = {(row['model'], row['tempo'], row['paired']) for row in json.loads(path.read_text())['observations']}
        self.assertEqual(cases, {('sgb1', 96, False), ('sgb1', 96, True), ('sgb1', 192, False),
                                 ('sgb2', 96, False), ('sgb2', 96, True)})
        for model, tempo, paired in sorted(cases):
            digest = hashlib.sha256(tremolo_fixture(tempo, paired)).hexdigest()
            identity = {'model': model, 'tempo': tempo, 'paired': paired, 'cartridge_sha256': digest}
            reference = load_reference(path, identity)
            self.assertEqual(compare_timing(reference['notes'], reference['notes'])[1], [])
            with self.assertRaisesRegex(ValueError, 'different tremolo score'):
                load_reference(path, {**identity, 'cartridge_sha256': '0' * 64})

    def test_tremolo_delay_control_and_gate(self):
        solo = tremolo_fixture(96, False)
        paired = tremolo_fixture(96, True)
        self.assertNotEqual(solo, paired)
        self.assertNotEqual(solo, tremolo_fixture(192, False))
        for rom in (solo, paired):
            self.assertEqual(len(rom), 32768)
            self.assertEqual((sum(rom[0x134:0x14E]) + 25) & 255, 0)
            self.assertEqual(int.from_bytes(rom[0x14E:0x150], 'big'), sum(rom[:0x14E] + rom[0x150:]) & 65535)
        lines = ['kind,master_clock,spc_cycle,pcm_sample,address,value']

        def write(clock, address, value):
            lines.append(f'D,0,{clock},0,{address},{value}')

        # A concurrent sample at another slot must not be mistaken for
        # the instrument under observation.
        write(0, 0x24, 0x27)
        write(0, 0x4C, 4)
        for index, effect in enumerate(MODULATIONS):
            start = 100000 * index
            source = (0, 2, 0x26)[index % 3]
            for address, value in ((0x22, 32 + index), (0x23, 4), (0x20, 20), (0x24, source), (0x4C, 4)):
                write(start, address, value)
            if effect:
                write(start + 3000, 0x20, 20)
                write(start + 5000, 0x20, 8)
                write(start + 7000, 0x20, 20)
        write(start + 25000, 0x5C, 4)
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / 'tremolo.csv'
            path.write_text('\n'.join(lines) + '\n')
            actual = gain_events(path)
        timings, errors = compare_timing(actual, actual)
        self.assertEqual(errors, [])
        self.assertEqual([row['delay'] for row in timings], [0, 1, 2, 4, 8, 4, 4])
        self.assertEqual((actual[0]['first_write'], actual[0]['first_change']), (3000, 5000))
        self.assertEqual(actual[-1]['write_count'], 0)
        shifted = deepcopy(actual)
        shifted[2]['first_write'] += 2049
        shifted[-1]['write_count'] = 1
        _, errors = compare_timing(actual, shifted)
        self.assertEqual(errors, ['note 3 first gain write differs by 2049 SPC clocks',
                                  'gain writes continued after EC'])

    def test_paired_catalog_clock_reference_matches_owned_witnesses(self):
        reference = json.loads(CATALOG_CLOCK_REFERENCE.read_text())
        self.assertEqual(reference['format'], 'gbb-sgb-score-gates-v1')
        rows = reference['observations']
        self.assertEqual(len(rows), 10)
        self.assertEqual(len({(r['model'], r['cartridge_sha256']) for r in rows}), 10)
        self.assertEqual({r['model'] for r in rows}, {'sgb1', 'sgb2'})
        for row in rows:
            with self.subTest(model=row['model'], digest=row['cartridge_sha256']):
                self.assertEqual(row['tracks'], 'paired')
                self.assertNotIn('candidate', row)
                self.assertEqual(len(row['reference']['notes']), 8)
                self.assertEqual(row['reference']['notes'][0]['on'], 0)
                upload = row.get('upload')
                data = portable_fixture(row['tempo'], row['durations'], row['velocity'], row['tracks'],
                                        row.get('leading_rest', 0),
                                        resident=row.get('instrument') == 'resident' and upload is None,
                                        aligned=row.get('peer') == 'aligned',
                                        combined=upload == 'combined', spare_asset=upload == 'spare-asset')
                digest = hashlib.sha256(data).hexdigest()
                verify_reference(row, {'cartridge_sha256': digest}, 'paired')
                with self.assertRaisesRegex(ValueError, 'different witness'):
                    verify_reference(row, {'cartridge_sha256': '0' * 64}, 'paired')

    def test_paired_asset_controls_and_hardware_only_timer_extract(self):
        args = (*PORTABLE_CASES['short'], 'paired')
        images = [portable_fixture(*args, **options) for options in (
            {}, {'aligned': True}, {'resident': True}, {'combined': True}, {'spare_asset': True})]
        self.assertEqual(len(set(images)), 5)
        for rom in images:
            self.assertEqual(len(rom), 32768)
            self.assertEqual((sum(rom[0x134:0x14E]) + 25) & 255, 0)
        # A combined upload copies the same score and descriptor/sample
        # records as the split case, in a single payload.
        score_size, = struct.unpack_from('<H', images[0], 0x4000)
        end = 0x4000 + 4 + score_size
        self.assertEqual(images[0][0x4000:end], images[3][0x4000:end])
        self.assertEqual(images[0][0x5000:0x5023], images[3][end:end + 35])
        self.assertEqual(images[0][0x4000:end], images[4][0x4000:end])
        self.assertEqual(struct.unpack_from('<HH', images[4], 0x5000), (4, 0x4B0C))
        self.assertEqual(struct.unpack_from('<HHB', images[4], 0x5008), (6, 0x4C42, 3))

        rows = [dict(kind=kind, address=address, value=value, spc_half_clock=clock)
                for kind, address, value, clock in (
                    ('W', 0xF1, 0x85, 100), ('w', 0x43, 0x12, 150),
                    ('K', 0xF3, 0x0C, 200), ('R', 0xFD, 0, 300),
                    ('R', 0xFD, 2, 400), ('K', 0x43, 4, 550), ('K', 0xF3, 4, 600))]
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / 'timer.json'
            path.write_text(json.dumps({'format': 'gbb-apu-bus-v2', 'events': rows}))
            measured = timer_events(path, [{'on': 100}, {'on': 300}])
            self.assertEqual([r['address'] for r in measured], [0xF1, 0xF3, 0xFD, 0xF3])
            self.assertEqual([r['half_after_first_key'] for r in measured], [-100, 0, 200, 400])
            with self.assertRaisesRegex(ValueError, 'does not cover'):
                timer_events(path, [{'on': 100}, {'on': 301}])

    def test_control_and_parameter_isolation(self):
        self.assertEqual(build('control'), old_build('baseline'))
        control = score_payload('control')
        for case, (tempo, art, duration) in CASES.items():
            with self.subTest(case=case):
                rom, payload = build(case), score_payload(case)
                self.assertEqual(len(rom),32768)
                self.assertEqual(rom[0x4000:0x5000],payload)
                self.assertEqual((sum(rom[0x134:0x14E])+25)&255,0)
                self.assertEqual(int.from_bytes(rom[0x14E:0x150],'big'),sum(rom[:0x14E]+rom[0x150:])&65535)
                self.assertEqual(struct.unpack_from('<HH',payload),(54,0x2B00))
                self.assertEqual(struct.unpack_from('<HH',payload,58),(0,0x0400))
                self.assertEqual(payload[62:],bytes(4096-62))
                expected = {49: tempo,50: duration,51: art}
                self.assertEqual({i for i,(a,b) in enumerate(zip(control,payload)) if a!=b},
                                 {i for i,value in expected.items() if control[i]!=value})
                for offset,value in expected.items():
                    self.assertEqual(payload[offset],value)
                timeline = schedule(payload[4:58],0x2B10)
                notes = [event for event in timeline['events'] if event['kind']=='note']
                self.assertEqual([event['note'] for event in notes],[24,25,36])
                self.assertEqual([event['duration'] for event in notes],[duration]*3)
                self.assertEqual([event['articulation'] for event in notes],[art]*3)
                self.assertEqual(timeline['ticks'],duration*3+1)
        with self.assertRaises(ValueError):
            build('missing')

    def test_invalid_parameters_reject(self):
        for parameters in ((0,127,16),(256,127,16),(True,127,16),(96,-1,16),
                           (96,128,16),(96,127,0),(96,127,128),(96,127,False)):
            with self.subTest(parameters=parameters),self.assertRaises(ValueError):
                timing_payload(*parameters)

    def test_complete_matrix_and_regression_rejection(self):
        good = matrix()
        self.assertEqual(len(check_matrix(good)),14)
        invalid = [None,[],good[:-1],good+[good[0]], [good[0]]*16]
        for case, field, value in (
                ('half-duration','onset_intervals_spc_cycles',[87000]*2),
                ('half-duration','gate_spc_cycles',[37000]*3),
                ('middle-tempo','onset_intervals_spc_cycles',[87000]*2),
                ('half-duration-short','gate_spc_cycles',[39000]*3),
                ('long-duration-short','onset_intervals_spc_cycles',[120000]*2),
                ('control','gate_spc_cycles',[True]*3),
                ('control','gate_spc_cycles',[1,74000,74000]),
                ('control','duration',8), ('control','tempo',128),
                ('control','gate_spc_cycles',[])):
            changed = deepcopy(good)
            next(row for row in changed if row['model']=='sgb2' and row['case']==case)[field] = value
            invalid.append(changed)
        changed = deepcopy(good)
        next(row for row in changed if row['model']=='sgb2' and row['case']=='middle-tempo')['gate_spc_cycles'] = [57500]*3
        invalid.append(changed)
        for changed in invalid:
            with self.subTest(changed=changed),self.assertRaises(ValueError):
                check_matrix(changed)

    def test_child_output_sanitization_and_bounds(self):
        def child(command,**kwargs):
            self.assertEqual(kwargs['timeout'],180)
            self.assertTrue(kwargs['capture_output'])
            self.assertEqual(command[command.index('--instruction-limit')+1],'8000000')
            self.assertIn('--sync-gb-sgb2',command)
            Path(command[-1]).write_text(trace(65250,55000)+'R,0,999999,0,100,private sample sentinel\n')
            return subprocess.CompletedProcess(command,4,b'private stdout sentinel',b'private stderr sentinel')
        with tempfile.TemporaryDirectory() as directory:
            base=Path(directory)
            (base/'sgb2.program.rom').write_bytes(b'owned test dummy')
            (base/'spc700.rom').write_bytes(bytes(64))
            with patch('check_sgb_timing_reference.subprocess.run',side_effect=child):
                result=run(Path('unused-trace'),base,'sgb2','middle-tempo')
            self.assertEqual((result['tempo'],result['articulation'],result['duration']),(128,127,16))
            self.assertNotIn('sentinel',json.dumps(result))
            failed=subprocess.CompletedProcess([],3,b'private stdout sentinel',b'private stderr sentinel')
            with patch('check_sgb_timing_reference.subprocess.run',return_value=failed),self.assertRaises(ValueError) as error:
                run(Path('unused-trace'),base,'sgb2','middle-tempo')
            self.assertNotIn('sentinel',str(error.exception))

    def test_cli_preserves_output_and_fails_without_partial_report(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'fixture.gb'
            command=[sys.executable,str(ROOT/'scripts/build_sgb_gate_timing_fixture.py'),
                     '--case','half-duration','--output',str(path)]
            subprocess.run(command,check=True,capture_output=True)
            image=path.read_bytes()
            result=subprocess.run(command,capture_output=True)
            self.assertNotEqual(result.returncode,0)
            self.assertEqual(path.read_bytes(),image)
            result=subprocess.run([sys.executable,str(ROOT/'scripts/check_sgb_gate_timing_reference.py'),
                                   '--trace','missing-trace','--firmware-dir',directory],capture_output=True)
            self.assertNotEqual(result.returncode,0)
            self.assertEqual(result.stdout,b'')
            self.assertNotIn(b'sentinel',result.stderr)


if __name__=='__main__':
    unittest.main()
