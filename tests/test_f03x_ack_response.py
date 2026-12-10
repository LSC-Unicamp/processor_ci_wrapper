import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('f03x_probe', ROOT / 'scripts/f03x_ack_response_probe.py')
PROBE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PROBE)


class F03xArtifactTest(unittest.TestCase):
    def test_reviewed_critical_mapping_matches_pinned_overlay(self):
        artifact = PROBE.reviewed_binding()
        mapping = artifact['candidate_port_map']
        self.assertEqual(mapping['instr_gnt_i'], 'core_cyc')
        self.assertEqual(mapping['instr_rvalid_i'], 'core_ack_mux')
        self.assertEqual(mapping['instr_rdata_i'], 'core_data_in_mux')
        self.assertEqual(mapping['data_gnt_i'], 'data_mem_cyc')
        self.assertEqual(mapping['data_rvalid_i'], 'data_mem_ack_mux')
        self.assertEqual(mapping['clock_en_i'], "'1'")

    def test_saved_probe_has_bounded_real_runs(self):
        report = json.loads((ROOT / 'docs/f03x-ack-response-2026-12-10.json').read_text())
        self.assertEqual(report['pin_status'], 'matched')
        self.assertEqual(report['compile']['returncode'], 0)
        self.assertEqual(report['elaborate']['returncode'], 0)
        self.assertEqual([r['scenario'] for r in report['runs']], [1, 2, 3])
        self.assertTrue(all(r['returncode'] == 0 for r in report['runs']))
        self.assertEqual(report['reviewed_translation'], {'PIPELINED_WISHBONE': True})
        self.assertEqual(report['pin_timing']['status'], 'measured')
        self.assertTrue(all(report['pin_timing']['checks'].values()))
        sample = report['pin_timing']['selected_samples']['single']
        self.assertEqual(sample[1]['instr_rvalid_i'], '0')
        self.assertEqual(sample[2]['instr_rvalid_i'], '1')
        self.assertEqual(sample[2]['instr_rdata_i'], '00000013')
        self.assertEqual(sample[3]['instr_rdata_i'], '00000013')
        self.assertEqual(sample[4]['instr_rvalid_i'], '0')
        changed = [name for name, digest in report['private_patched_source_sha256'].items()
                   if digest != report['pins']['selected_source_sha256'][name]]
        self.assertEqual(changed, [
            'klessydra-f0-3th/RTL-Processing_Pipeline_TMR.vhd',
            'klessydra-f0-3th/RTL-Program_Counter_unit_TMR.vhd',
        ])


if __name__ == '__main__': unittest.main()
