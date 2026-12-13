"""Focused checks for the opt-in F03x production binding gate."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import main
from core import f03x_checked_binding as profile
from core.f03x_checked_binding import check_binding, check_identity, PREFIX, ROWS, SOURCE_HASHES

RV = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
SOURCE = RV / 'cores/F03x'
TOP = SOURCE / PREFIX / 'STR-Klessydra_top.vhd'
OVERLAY = RV / 'overlay/F03x/wrappers/F03x.vhd'
CONFIG = RV / 'config/cores/F03x.json'
PATCH = RV / 'overlay/_repos/F03x/patches/F03x.patch'


class F03xCheckedConsumerTest(unittest.TestCase):
    def test_complete_map_contains_reviewed_critical_manifest(self):
        report = json.loads((Path(__file__).resolve().parents[1] /
                             'docs/f03x-ack-response-2026-12-10.json').read_text())
        critical = report['checked_binding']
        complete = {row[0]: row for row in ROWS}
        self.assertEqual(len(critical['ports']), 17)
        self.assertEqual(len(ROWS), 40)
        for port, binding in zip(critical['ports'], critical['bindings'], strict=True):
            name = port['name']
            self.assertEqual(complete[name], (
                name, port['direction'], port['width'], port['role'],
                binding['kind'], binding['expression'],
            ))

    def test_complete_map_and_pins(self):
        check_identity(CONFIG, PATCH, SOURCE, OVERLAY, [PREFIX + n for n in SOURCE_HASHES])
        self.assertEqual(len(check_binding(TOP, OVERLAY, {'PIPELINED_WISHBONE': True})), 40)

    def test_saved_semantic_evidence_is_required_before_selected_render(self):
        with tempfile.TemporaryDirectory() as directory:
            changed = Path(directory) / 'ports.json'
            saved = json.loads(profile.SAVED_GHDL_PORTS.read_text())
            saved['accepted_roles'][7]['role'] = 'data_request'
            changed.write_text(json.dumps(saved))
            with patch.object(profile, 'SAVED_GHDL_PORTS', changed):
                with self.assertRaisesRegex(ValueError, 'artifact SHA-256 drift'):
                    check_binding(TOP, OVERLAY, {'PIPELINED_WISHBONE': True})
                with patch.object(profile, 'SAVED_GHDL_SHA', hashlib.sha256(changed.read_bytes()).hexdigest()):
                    with self.assertRaisesRegex(ValueError, 'port, role, clock or reset differs'):
                        check_binding(TOP, OVERLAY, {'PIPELINED_WISHBONE': True})

    def test_missing_swapped_and_generic_drift(self):
        source = TOP.read_text()
        overlay = OVERLAY.read_text()
        with tempfile.TemporaryDirectory() as directory:
            candidate = Path(directory) / 'F03x.vhd'
            for changed, diagnostic in (
                (overlay.replace('instr_gnt_i         => core_cyc,', ''), 'instr_gnt_i'),
                (overlay.replace('instr_rvalid_i      => core_ack_mux,', 'instr_rvalid_i      => data_mem_ack_mux,'), 'instr_rvalid_i'),
                (overlay.replace("test_en_i           => '0',", "test_en_i           => '1',"), 'test_en_i'),
            ):
                candidate.write_text(changed)
                with self.subTest(diagnostic=diagnostic), self.assertRaisesRegex(ValueError, diagnostic):
                    check_binding(TOP, candidate, {'PIPELINED_WISHBONE': True})
            changed_top = Path(directory) / 'top.vhd'
            changed_top.write_text(source.replace('debug_addr_i        : in  std_logic_vector(14 downto 0)',
                                                  'debug_addr_i        : in  std_logic_vector(13 downto 0)'))
            with self.assertRaisesRegex(ValueError, 'debug_addr_i'):
                check_binding(changed_top, OVERLAY, {'PIPELINED_WISHBONE': True})
            changed_top.write_text(source.replace('N_EXT_PERF_COUNTERS : integer := 0',
                                                  'N_EXT_PERF_COUNTERS : integer := 1'))
            with self.assertRaisesRegex(ValueError, 'generic/default drift'):
                check_binding(changed_top, OVERLAY, {'PIPELINED_WISHBONE': True})
            with self.assertRaisesRegex(ValueError, 'PIPELINED_WISHBONE=true'):
                check_binding(TOP, OVERLAY, None)

    def test_checked_route_fails_before_processing_and_omitted_route_passes(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            common = dict(config=str(CONFIG.parent), processor='F03x', context=10,
                          model='unused', processor_path=str(SOURCE), output=str(output),
                          convert=False, format=False, vhdl_overlay=str(OVERLAY),
                          ghdl_omit_verilator_latches=True,
                          ghdl_pipelined_wishbone_generic=True)
            with patch.object(main, 'process_vhdl', side_effect=AssertionError('HDL processing reached')):
                with self.assertRaisesRegex(ValueError, 'PIPELINED_WISHBONE=true'):
                    main._build_wrapper(**{**common, 'ghdl_pipelined_wishbone_generic': False,
                                           'f03x_checked_binding': True})
            with patch.object(main, 'process_vhdl', return_value=(TOP.read_text(), [], [], [str(TOP)])), \
                 patch.object(main, 'simulate_to_check') as simulate:
                main._build_wrapper(**common, f03x_checked_binding=True)
                simulate.assert_called_once()
                self.assertEqual((output / 'F03x.vhd').read_bytes(), OVERLAY.read_bytes())
            with patch.object(main, 'check_f03x_binding', side_effect=AssertionError('gate called')):
                with patch.object(main, 'process_vhdl', return_value=(TOP.read_text(), [], [], [str(TOP)])), \
                     patch.object(main, 'simulate_to_check'):
                    main._build_wrapper(**common)

    def test_public_pin_drift_fails_before_simulation(self):
        with tempfile.TemporaryDirectory() as directory:
            cfg = Path(directory) / 'config'
            cfg.mkdir()
            data = json.loads(CONFIG.read_text())
            data['interface']['memory_interface'] = 'Single'
            (cfg / 'F03x.json').write_text(json.dumps(data))
            with patch.object(main, '_resolve_patch_path', return_value=PATCH), \
                 patch.object(main, 'simulate_to_check', side_effect=AssertionError('simulation reached')):
                with self.assertRaisesRegex(ValueError, 'config SHA-256 drift'):
                    main.build_wrapper(str(cfg), 'F03x', 10, 'unused', str(SOURCE),
                                       str(Path(directory) / 'output'), False, False,
                                       vhdl_overlay=str(OVERLAY), f03x_checked_binding=True)


if __name__ == '__main__':
    unittest.main()
