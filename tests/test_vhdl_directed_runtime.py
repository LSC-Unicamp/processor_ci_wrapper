"""Bounded VHDL harness report checks. Real GHDL is opt-in for the supervisor.

This synthetic master is not production processor or classic Wishbone
qualification. Source-emitted markers and a signature alone earn no promotion.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.hdl_process import validate_wrapper_simulation
from core.vhdl_response_oracle import VhdlAckEvent


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / 'tests/fixtures/vhdl_response_parity/processorci_top.vhd'
PLAN = [
    VhdlAckEvent(True, 0x20, 0xA1B2C3D4, 0, 0),
    VhdlAckEvent(False, 0x20, 0, 0xA1B2C3D4, 0),
    VhdlAckEvent(True, 0x3C, 5, 0, 0),
    VhdlAckEvent(True, 0xFC, 0xC0DEF00D, 0, 0),
]
FINAL = (0xFC, 0xC0DEF00D)
GOOD_REPORT = '\n'.join([
    'VHDL_ACCEPT:W,0x00000020,0xA1B2C3D4,2',
    'VHDL_RESPONSE:W,0x00000000,2',
    'VHDL_ACCEPT:R,0x00000020,0x00000000,3',
    'VHDL_RESPONSE:R,0xA1B2C3D4,3',
    'VHDL_ACCEPT:W,0x0000003C,0x00000005,4',
    'VHDL_RESPONSE:W,0x00000000,4',
    'HARNESS_SIGNATURE',
    'VHDL_ACCEPT:W,0x000000FC,0xC0DEF00D,5',
    'VHDL_RESPONSE:W,0x00000000,5',
    'HARNESS_COMPLETE',
]) + '\n'


class DirectedRuntimeTest(unittest.TestCase):
    def run_mocked(self, report: str | None, *, opt_in: bool = True,
                   second_memory: bool = False):
        with tempfile.TemporaryDirectory() as directory:
            build = Path(directory)
            calls = []

            def run(cmd, cwd, env=None, timeout=None):
                calls.append(list(cmd))
                if cmd[1] == '-r' and report is not None:
                    (build / 'vhdl_directed_ack_report.txt').write_text(report)
                # The synthetic source may print convincing ACK lines. They
                # must never count as trusted harness observations.
                return subprocess.CompletedProcess(cmd, 0,
                    'Expected output reached\n' + GOOD_REPORT, '')

            kwargs = dict(wrapper_path=FIXTURE, build_dir=build,
                          is_vhdl=True, simulation_cycles=20,
                          second_memory=second_memory)
            if opt_in:
                kwargs.update(vhdl_expected_ack_events=PLAN,
                              vhdl_final_write=FINAL)
            with patch('core.hdl_process._run_capture', side_effect=run):
                result = validate_wrapper_simulation('synthetic', [], [], **kwargs)
            return result, calls, (build / 'verification_top.vhd').read_text(), (
                build / 'verification_tb.vhd').read_text()

    def test_default_command_and_label_unchanged(self):
        result, calls, top, tb = self.run_mocked(None, opt_in=False)
        self.assertEqual((result['status'], result['stage'], result['smoke_only']),
                         ('pass', 'signature', True))
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[-1][1:3], ['-r', '--std=08'])
        self.assertNotIn('data_in  : out', top)
        self.assertNotIn('HARNESS_COMPLETE', tb)

    def test_early_rejects(self):
        with tempfile.TemporaryDirectory() as directory:
            base = dict(wrapper_path=FIXTURE, build_dir=directory,
                        is_vhdl=True, simulation_cycles=20)
            for overrides in (
                {'vhdl_expected_ack_events': PLAN},
                {'vhdl_final_write': FINAL},
                {'vhdl_expected_ack_events': [], 'vhdl_final_write': FINAL},
                {'vhdl_expected_ack_events': PLAN, 'vhdl_final_write': (0xFC, 1)},
                {'vhdl_expected_ack_events': PLAN, 'vhdl_final_write': FINAL,
                 'vhdl_standard': '93c'},
            ):
                with self.subTest(overrides=overrides):
                    with self.assertRaises(ValueError):
                        validate_wrapper_simulation('synthetic', [], [],
                                                    **base, **overrides)

    def test_report_classification_and_source_only(self):
        cases = (
            (GOOD_REPORT, 'pass', 'passed'),
            (GOOD_REPORT.replace('0xA1B2C3D4,3', '0x00000000,3'),
             'directed_failed', 'failed'),
            (GOOD_REPORT.replace('VHDL_RESPONSE:R,0xA1B2C3D4,3\n', ''),
             'directed_failed', 'failed'),
            (GOOD_REPORT.replace('HARNESS_COMPLETE\n', ''),
             'directed_failed', 'failed'),
            (GOOD_REPORT + 'VHDL_RESPONSE:R,0x00000000,6\n',
             'directed_failed', 'failed'),
            (GOOD_REPORT.replace('VHDL_RESPONSE:R,0xA1B2C3D4,3',
                                 'VHDL_RESPONSE:R,BAD,3'),
             'directed_failed', 'failed'),
            (None, 'directed_failed', 'failed'),
        )
        for report, status, directed in cases:
            with self.subTest(report=report):
                result, _, top, tb = self.run_mocked(report)
                self.assertEqual(result['status'], status, result)
                self.assertEqual(result['directed_validation']['status'], directed)
                self.assertEqual(result['smoke_only'], status != 'pass')
                self.assertIn('ack      : out std_logic', top)
                self.assertIn('HARNESS_COMPLETE', tb)

    def test_second_memory_selects_data_ack_and_read_port(self):
        result, _, top, _ = self.run_mocked(GOOD_REPORT, second_memory=True)
        self.assertEqual(result['status'], 'pass', result)
        self.assertIn('ack      <= data_mem_ack;', top)
        self.assertIn('data_in  <= data_mem_data_in;', top)

    @unittest.skipUnless(os.environ.get('RUN_VHDL_DIRECTED_GHDL') == '1',
                         'supervisor runs bounded real GHDL check separately')
    def test_real_synthetic_good_and_load_address_mutant(self):
        if not __import__('shutil').which('ghdl'):
            self.skipTest('ghdl unavailable')
        with tempfile.TemporaryDirectory() as directory:
            for bad in (False, True):
                build = Path(directory) / ('bad' if bad else 'good')
                result = validate_wrapper_simulation(
                    'synthetic', [], [], wrapper_path=FIXTURE, build_dir=build,
                    is_vhdl=True, simulation_cycles=20, timeout=120,
                    vhdl_generics={'BAD_LOAD_ADDRESS': bad},
                    vhdl_expected_ack_events=PLAN, vhdl_final_write=FINAL,
                )
                self.assertEqual(result['status'],
                                 'directed_failed' if bad else 'pass', result)
                self.assertEqual(result['smoke_only'], bad, result)
                directed = result['directed_validation']
                self.assertEqual(directed['status'], 'failed' if bad else 'passed')
                self.assertEqual((directed['observed_count'], directed['expected_count']),
                                 (4, 4))
                self.assertEqual((directed['signature_count'], directed['completion_count']),
                                 (1, 1))
                self.assertEqual(directed['first_mismatch'], 1 if bad else None)
                self.assertEqual(directed['observed_events'][1]['addr'],
                                 0x24 if bad else 0x20)
                self.assertEqual(directed['observed_events'][-1]['addr'], 0xFC)


if __name__ == '__main__':
    unittest.main()
