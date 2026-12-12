"""Pure checked-map checkpoint for the pinned, selected generated T02x wrapper."""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from core.checked_vhdl_binding import Binding, BindingError, Port, checked_port_map
from main import _check_typed_overlay_port_map


ROOT = Path(__file__).resolve().parents[1]
OBSERVATION = ROOT / 'docs/p2a-t02x-ghdl-ports-2026-12-12.json'
EARLIER_JOB = ROOT / 'docs/cfg02-wrapper-t02x-actual-job.json'
MAIN_JOB = ROOT / 'docs/cfg02-wrapper-klessydra-main-actual-jobs.json'
CONFIG = ROOT / 'tests/fixtures/t02x_original_known_bad.json'
RV_BENCH = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
SOURCE = RV_BENCH / 'cores/T02x'

# Name, direction, resolved width, reviewed role, binding kind, selected expression.
# The first four columns are independent of the saved generated association text.
ROWS = (
    ('clk_i', 'in', 1, 'clock', 'signal', 'clk_core'),
    ('clock_en_i', 'in', 1, 'clock_enable', 'signal', 'clk_core'),
    ('rst_ni', 'in', 1, 'reset_active_low', 'signal', 'not rst_core'),
    ('test_en_i', 'in', 1, 'test_enable', 'constant', "'0'"),
    ('boot_addr_i', 'in', 32, 'boot_address', 'constant', "(others => '0')"),
    ('core_id_i', 'in', 4, 'core_id', 'constant', "(others => '0')"),
    ('cluster_id_i', 'in', 6, 'cluster_id', 'constant', "(others => '0')"),
    ('instr_req_o', 'out', 1, 'instruction_request', 'signal', 'core_cyc'),
    ('instr_gnt_i', 'in', 1, 'grant', 'signal', '(core_cyc)'),
    ('instr_rvalid_i', 'in', 1, 'instruction_response_valid', 'signal', 'core_ack_mux'),
    ('instr_addr_o', 'out', 32, 'instruction_address', 'signal', 'core_addr'),
    ('instr_rdata_i', 'in', 32, 'instruction_response_data', 'signal', 'core_data_in_mux'),
    ('data_req_o', 'out', 1, 'data_request', 'signal', 'data_mem_cyc'),
    ('data_gnt_i', 'in', 1, 'grant', 'signal', '(data_mem_cyc)'),
    ('data_rvalid_i', 'in', 1, 'data_response_valid', 'signal', 'data_mem_ack_mux'),
    ('data_we_o', 'out', 1, 'data_write_enable', 'signal', 'data_mem_we'),
    ('data_be_o', 'out', 4, 'data_byte_enable', 'signal', 'data_mem_sel'),
    ('data_addr_o', 'out', 32, 'data_address', 'signal', 'data_mem_addr'),
    ('data_wdata_o', 'out', 32, 'data_write_data', 'signal', 'data_mem_data_out'),
    ('data_rdata_i', 'in', 32, 'data_response_data', 'signal', 'data_mem_data_in_mux'),
    ('data_err_i', 'in', 1, 'data_error', 'constant', "'0'"),
    ('irq_i', 'in', 1, 'interrupt', 'constant', "'0'"),
    ('irq_id_i', 'in', 5, 'interrupt_id', 'constant', "(others => '0')"),
    ('irq_ack_o', 'out', 1, 'interrupt_ack', 'open', 'open'),
    ('irq_id_o', 'out', 5, 'interrupt_id_output', 'open', 'open'),
    ('irq_sec_i', 'in', 1, 'interrupt_security', 'constant', "'0'"),
    ('sec_lvl_o', 'out', 1, 'security_level', 'open', 'open'),
    ('debug_req_i', 'in', 1, 'debug_request', 'constant', "'0'"),
    ('debug_gnt_o', 'out', 1, 'debug_grant', 'open', 'open'),
    ('debug_rvalid_o', 'out', 1, 'debug_response_valid', 'open', 'open'),
    ('debug_addr_i', 'in', 15, 'debug_address', 'constant', "(others => '0')"),
    ('debug_we_i', 'in', 1, 'debug_write_enable', 'constant', "'0'"),
    ('debug_wdata_i', 'in', 32, 'debug_write_data', 'constant', "(others => '0')"),
    ('debug_rdata_o', 'out', 32, 'debug_response_data', 'open', 'open'),
    ('debug_halted_o', 'out', 1, 'debug_halted', 'open', 'open'),
    ('debug_halt_i', 'in', 1, 'debug_halt', 'constant', "'0'"),
    ('debug_resume_i', 'in', 1, 'debug_resume', 'constant', "'0'"),
    ('fetch_enable_i', 'in', 1, 'fetch_enable', 'constant', "'1'"),
    ('core_busy_o', 'out', 1, 'core_busy', 'open', 'open'),
    ('ext_perf_counters_i', 'in', 2, 'external_performance_counters', 'constant', "(others => '0')"),
)
PORTS = [Port(name, direction, width, role) for name, direction, width, role, _, _ in ROWS]
BINDINGS = [Binding(name, kind, expr, width, role)
            for name, _, width, role, kind, expr in ROWS]


def selected_text(earlier, main):
    prior = earlier['current']['wrapper_text']
    old = "fetch_enable_i      => 1'b1"
    new = "fetch_enable_i      => '1'"
    if prior.count(old) != 1 or prior.count("1'b1") != 1:
        raise AssertionError('captured wrapper literal identity drift')
    selected = prior.replace(old, new)
    if hashlib.sha256(selected.encode()).hexdigest() != main['rendered_wrapper_sha256']:
        raise AssertionError('selected generated wrapper SHA mismatch')
    return selected


class T02xCheckedMapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.observation = json.loads(OBSERVATION.read_text())
        cls.earlier = json.loads(EARLIER_JOB.read_text())
        cls.main = json.loads(MAIN_JOB.read_text())['cases']['T02x']
        cls.config = json.loads(CONFIG.read_text())
        cls.selected = selected_text(cls.earlier, cls.main)

    def test_exact_pins_source_identity_and_original_defaults(self):
        obs, main = self.observation, self.main
        self.assertEqual((obs['status'], obs['pin_status'], obs['comparison']['status']),
                         ('matched', 'verified', 'matched'))
        self.assertEqual(obs['generic_comparison']['status'], 'matched')
        self.assertEqual(obs['generic_selection']['state'], 'omitted')
        self.assertIsNone(obs['generic_selection']['selected_generic_map'])
        subprocess.check_call(['git', 'cat-file', '-e', obs['rv_bench_revision'] + '^{commit}'],
                              cwd=RV_BENCH)
        self.assertEqual(obs['source_revision'], main['source_revision'])
        self.assertEqual(obs['source_revision'],
                         subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=SOURCE, text=True).strip())
        for item in (*obs['fixed_inputs'].values(), *obs['sources']):
            with self.subTest(path=item['path']):
                pinned = CONFIG if item is obs['fixed_inputs']['config'] else Path(item['path'])
                self.assertEqual(hashlib.sha256(pinned.read_bytes()).hexdigest(), item['sha256'])
        self.assertEqual(main['config_sha256'], obs['fixed_inputs']['config']['sha256'])
        self.assertEqual(main['patch_sha256'], obs['fixed_inputs']['patch']['sha256'])
        self.assertEqual(main['wrapper_selection'], 'generated')
        self.assertIsNone(main['overlay_sha256'])
        self.assertEqual([str(Path('klessydra-t0-2th') / Path(p['path']).name)
                          for p in obs['sources']], main['selected_files'])
        self.assertEqual(hashlib.sha256(self.earlier['current']['wrapper_text'].encode()).hexdigest(),
                         self.earlier['current']['wrapper_sha256'])
        self.assertEqual(main['prior_current_wrapper_diff'], "fetch_enable_i: 1'b1 -> '1' only")

    def test_selected_generated_40_port_map_structural_candidate(self):
        obs = self.observation
        self.assertEqual(obs['port_count'], 40)
        self.assertEqual(len(ROWS), 40)
        self.assertEqual([(p['name'], p['mode'], p['type']['width']) for p in obs['ports']],
                         [(n, d, w) for n, d, w, _, _, _ in ROWS])
        candidate = checked_port_map(PORTS, BINDINGS)
        self.assertEqual(len(candidate), 40)
        with tempfile.TemporaryDirectory() as directory:
            wrapper = Path(directory) / 'T02x.vhd'
            wrapper.write_text(self.selected)
            _check_typed_overlay_port_map(wrapper, candidate)
        self.assertEqual(candidate['instr_gnt_i'], '(core_cyc)')
        self.assertEqual(candidate['data_gnt_i'], '(data_mem_cyc)')
        self.assertEqual(candidate['instr_rvalid_i'], 'core_ack_mux')
        self.assertEqual(candidate['data_rvalid_i'], 'data_mem_ack_mux')

    def test_swapped_instruction_data_response_valid_rejected(self):
        swapped = self.selected.replace('instr_rvalid_i      => core_ack_mux',
                                        'instr_rvalid_i      => data_mem_ack_mux').replace(
            'data_rvalid_i       => data_mem_ack_mux', 'data_rvalid_i       => core_ack_mux')
        self.assertNotEqual(swapped, self.selected)
        with tempfile.TemporaryDirectory() as directory:
            wrapper = Path(directory) / 'swapped.vhd'
            wrapper.write_text(swapped)
            with self.assertRaisesRegex(ValueError, 'association mismatch: instr_rvalid_i'):
                _check_typed_overlay_port_map(wrapper, checked_port_map(PORTS, BINDINGS))
        wrong = BINDINGS.copy()
        index = next(i for i, binding in enumerate(wrong) if binding.port == 'instr_rvalid_i')
        wrong[index] = Binding('instr_rvalid_i', 'signal', 'data_mem_ack_mux', 1,
                               'data_response_valid')
        with self.assertRaisesRegex(BindingError, 'width/role mismatch: instr_rvalid_i'):
            checked_port_map(PORTS, wrong)

    def test_omitted_required_instruction_grant_rejected(self):
        without_grant = [b for b in BINDINGS if b.port != 'instr_gnt_i']
        with self.assertRaisesRegex(BindingError, 'missing required binding: instr_gnt_i'):
            checked_port_map(PORTS, without_grant)

    def test_authored_null_states_and_clock_enable_semantic_gap(self):
        connections = self.config['connections']
        self.assertIn('connections', self.config)
        for name in ('core_we', 'core_sel', 'core_data_out'):
            self.assertIn(name, connections)
            self.assertIsNone(connections[name])
            self.assertIn(name, self.main['authored_connections'])
            self.assertIsNone(self.main['authored_connections'][name])
        for name in ('generic_map', 'work_library', 'source_files', 'parameters'):
            self.assertNotIn(name, self.config)
        self.assertEqual(self.main['wrapper_selection'], 'generated')
        self.assertIsNone(self.main['overlay_sha256'])
        overlay = Path(self.observation['fixed_inputs']['overlay']['path']).read_text()
        self.assertRegex(overlay, r"\bcore_we\s*<=\s*'0'")
        self.assertRegex(overlay, r"\bcore_sel\s*<=\s*\(others\s*=>\s*'1'\)")
        for name in ('core_we', 'core_sel', 'core_data_out'):
            self.assertIsNone(re.search(r'\b' + name + r'\s*<=', self.selected))
        self.assertEqual(connections['clock_en_i'], "1'b1")
        self.assertEqual(self.main['clock_en_binding_observation'],
                         {'authored': "1'b1", 'generated': 'clk_core', 'pinned_overlay': "'1'"})
        self.assertEqual(checked_port_map(PORTS, BINDINGS)['clock_en_i'], 'clk_core')
        self.assertEqual(self.main['effective_connections']['fetch_enable_i'], "'1'")
        self.assertEqual(connections['fetch_enable_i'], "1'b1")


if __name__ == '__main__':
    unittest.main()
