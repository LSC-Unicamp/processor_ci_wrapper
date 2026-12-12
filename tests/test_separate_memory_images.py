"""Focused evidence for independent split harness image initialization."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.hdl_process import validate_wrapper_simulation
from core.transaction_oracle import ExpectedEvent, compare, parse_accepted_events
from core.wishbone_response_monitor import monitor

FIXTURE = Path(__file__).resolve().parent / 'fixtures' / 'separate_memory' / 'processorci_top.sv'


class SeparateMemoryImagesTest(unittest.TestCase):
    def test_distinct_same_address_reads_and_signature(self):
        with tempfile.TemporaryDirectory(prefix='separate-memory-images-') as tmp:
            root = Path(tmp)
            core_image = root / 'core.hex'
            data_image = root / 'data.hex'
            core_image.write_text('@08\nA1B2C3D4\n', encoding='utf-8')
            data_image.write_text('@08\n11223344\n', encoding='utf-8')
            with patch.dict(os.environ, {'TRACE_WB_EDGES': '1'}):
                result = validate_wrapper_simulation(
                    cpu_name='separate_memory', files_list=[], include_flags=[],
                    wrapper_path=FIXTURE, build_dir=root / 'build',
                    second_memory=True, memory_file=core_image,
                    data_memory_file=data_image, simulation_cycles=30,
                )
            self.assertEqual(result['status'], 'pass', result)
            self.assertTrue(result['signature_found'])
            self.assertTrue(result['smoke_only'])
            self.assertEqual(result['directed_validation']['status'], 'unknown')
            stdout = result['stdout_tail']
            observed = monitor(stdout)
            self.assertEqual(observed.status, 'pass', observed.reason)
            self.assertEqual(
                {(event.port, event.cycle, event.we, event.addr, event.sel,
                  event.wdata, event.rdata) for event in observed.completions},
                {('core', 12, False, 0x20, 0xF, 0, 0xA1B2C3D4),
                 ('data_mem', 12, False, 0x20, 0xF, 0, 0x11223344),
                 ('core', 14, True, 0x3C, 0xF, 5, 0),
                 ('data_mem', 14, True, 0x3C, 0xF, 5, 0)},
            )
            self.assertEqual(len(observed.completions), 4)
            selected = [event.raw_line for event in parse_accepted_events(stdout)[0]
                        if event.port == 'data_mem']
            oracle = compare([
                ExpectedEvent('data_mem', False, 0x20, 0xF, 0, 0x11223344, 12),
                ExpectedEvent('data_mem', True, 0x3C, 0xF, 5, 0, 14),
            ], '\n'.join(selected))
            self.assertEqual(oracle.status, 'pass', oracle.reason)
            self.assertEqual(oracle.event_count, 2)

    def test_invalid_data_image_setup(self):
        with tempfile.TemporaryDirectory(prefix='separate-memory-setup-') as tmp:
            root = Path(tmp)
            missing = root / 'missing-data.hex'
            for second_memory, is_vhdl in ((False, False), (False, True)):
                with self.subTest(second_memory=second_memory, is_vhdl=is_vhdl):
                    with self.assertRaisesRegex(ValueError, 'data_memory_file requires'):
                        validate_wrapper_simulation(
                            'separate_memory', [], [], wrapper_path=FIXTURE,
                            build_dir=root / 'build', second_memory=second_memory,
                            is_vhdl=is_vhdl, data_memory_file=missing,
                        )
            result = validate_wrapper_simulation(
                'separate_memory', [], [], wrapper_path=FIXTURE,
                build_dir=root / 'build', second_memory=True,
                data_memory_file=missing,
            )
            self.assertEqual(result['status'], 'missing_memory_file')
            self.assertEqual(result['stage'], 'setup')
            self.assertIn(str(missing), result['reason'])
