"""Executable library and generic gates for the pinned neorv32 source set."""

import hashlib
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

import main
from core import hdl_process


BASELINE = Path(__file__).resolve().parents[1] / 'docs' / 'legacy-wrapper-effective-input-baseline.json'


class PinnedNeorv32LibraryGateTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('ghdl'), 'GHDL is unavailable')
    def test_missing_selections_then_disposable_candidate_runs_final_harness(self):
        pinned = json.loads(BASELINE.read_text(encoding='utf-8'))['configs']['neorv32']
        config_path = Path(pinned['config_path'])
        source_root = Path(pinned['source_root'])
        self.assertEqual(
            hashlib.sha256(config_path.read_bytes()).hexdigest(),
            pinned['config_sha256'],
        )
        revision = subprocess.run(
            ['git', 'rev-parse', 'HEAD'], cwd=source_root, capture_output=True,
            text=True, timeout=10, check=True,
        ).stdout.strip()
        self.assertEqual(revision, pinned['source_git_revision'])
        selected = [str(source_root / path) for path in pinned['wrapper_selected_rtl']]
        self.assertEqual(len(selected), 20)
        self.assertEqual(pinned['vhdl_work_library_declared'], 'neorv32')
        self.assertIsNone(pinned['vhdl_generic_map'])

        with TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / 'output'
            # The pinned config omits connections. An empty map isolates the
            # generic gate without inferring bus wiring from a model.
            with mock.patch.object(main, 'connect_interfaces', return_value={}), \
                    mock.patch.object(main, 'simulate_to_check') as simulation:
                with self.assertRaises(ValueError) as missing:
                    main._build_wrapper(
                        str(config_path.parent), 'neorv32', 10, 'unused',
                        str(source_root), str(output), False, False,
                    )
            simulation.assert_not_called()
            self.assertIn('Missing required VHDL generic values for neorv32_cpu:',
                          str(missing.exception))
            self.assertIn('HART_ID', str(missing.exception))
            self.assertIn('NUM_HW_TRIGGERS', str(missing.exception))
            self.assertFalse((output / 'neorv32.vhd').exists())

            # These test-only selections come from the pinned overlay wrapper.
            # The operational config is not given implicit catalog defaults.
            overlay = source_root.parents[1] / 'overlay/neorv32/wrappers/neorv32.vhd'
            generic_block = overlay.read_text(encoding='utf-8').split(
                'entity processorci_top is', 1
            )[1].split('\n  port (', 1)[0]
            selected_values = dict(re.findall(
                r'(?m)^\s*([A-Za-z_]\w*)\s*:\s*[^;\n]+?\s*:=\s*([^;\n]+?)\s*;?\s*$',
                generic_block,
            ))
            self.assertEqual(len(selected_values), 47)
            candidate_config = root / 'config'
            candidate_config.mkdir()
            candidate = json.loads(config_path.read_text(encoding='utf-8'))
            candidate['generic_map'] = selected_values
            candidate_path = candidate_config / 'neorv32.json'
            candidate_path.write_text(
                json.dumps(candidate), encoding='utf-8',
            )

            with mock.patch.object(main, 'connect_interfaces', return_value={}), \
                    mock.patch.object(main, 'simulate_to_check') as simulation:
                with self.assertRaisesRegex(
                    ValueError,
                    'Unsupported unmapped VHDL input ibus_rsp_i : bus_rsp_t',
                ):
                    main._build_wrapper(
                        str(candidate_config), 'neorv32', 10, 'unused',
                        str(source_root), str(output), False, False,
                    )
            simulation.assert_not_called()
            self.assertFalse((output / 'neorv32.vhd').exists())

            # A direct expression is test-only wiring, not a reviewed bus
            # connection plan or accepted response behavior.
            candidate['connections'] = {
                'ibus_rsp_i': 'rsp_terminate_c',
                'dbus_rsp_i': 'rsp_terminate_c',
            }
            candidate_path.write_text(json.dumps(candidate), encoding='utf-8')

            real_run_capture = hdl_process._run_capture
            observed = []

            def run_bounded(command, cwd, env=None, timeout=None):
                result = real_run_capture(command, cwd, env=env, timeout=5)
                observed.append(result)
                return result

            with mock.patch.object(hdl_process, 'BUILD_DIR', root / 'effective_build'), \
                    mock.patch.object(hdl_process, '_run_capture',
                                      side_effect=run_bounded) as capture, \
                    mock.patch.object(hdl_process.logger, 'error') as failure_log:
                with self.assertRaises(subprocess.CalledProcessError) as raised:
                    main._build_wrapper(
                        str(candidate_config), 'neorv32', 10, 'unused',
                        str(source_root), str(output), False, False,
                    )
            wrapper = output / 'neorv32.vhd'
            rendered = wrapper.read_text(encoding='utf-8')
            self.assertIn('u_processor : entity neorv32.neorv32_cpu', rendered)
            self.assertIn('VENDOR_ID => (others => \'0\')', rendered)
            self.assertIn('NUM_HW_TRIGGERS => 0', rendered)
            self.assertNotIn('no actual for constant interface',
                             raised.exception.stderr)
            self.assertEqual([result.returncode for result in observed], [0, 0, 0, 1])
            self.assertNotIn('not bound', observed[2].stderr)
            self.assertIn('Timeout waiting for expected output', observed[3].stdout)
            self.assertIn('Timeout waiting for expected output', raised.exception.output)
            self.assertEqual(failure_log.call_args.args[1:3],
                             ('runtime', 'runtime_error'))

            commands = [call.args[0] for call in capture.call_args_list]
            self.assertEqual(len(commands), 4)
            self.assertEqual(commands[0][-20:], selected)
            self.assertIn('--work=neorv32', commands[0])
            self.assertIn('--work=work', commands[1])
            self.assertEqual(commands[2][1], '-m')
            self.assertEqual(commands[3][1], '-r')
            self.assertEqual(
                hashlib.sha256(config_path.read_bytes()).hexdigest(),
                pinned['config_sha256'],
            )

            # The image's first instruction loads x11 with 5 and its fifth
            # stores x11 to byte address 0x3c. That independently predicts
            # the harness marker, but does not qualify the bus protocol.
            image = (Path(__file__).resolve().parents[1] / 'internal/memory.hex').read_text().splitlines()
            self.assertEqual((image[0], image[4]), ('00500593', '02b02e23'))
            candidate['wrapper_generic_map'] = {'PIPELINED_WISHBONE': True}
            candidate['connections'] = {
                'core_addr': 'ibus_req_o.addr',
                'core_data_out': 'ibus_req_o.data',
                'core_sel': 'ibus_req_o.ben',
                'core_stb': 'ibus_req_o.stb',
                'core_we': 'ibus_req_o.rw',
                'core_cyc': '1',
                'data_mem_addr': 'dbus_req_o.addr',
                'data_mem_data_out': 'dbus_req_o.data',
                'data_mem_sel': 'dbus_req_o.ben',
                'data_mem_stb': 'dbus_req_o.stb',
                'data_mem_we': 'dbus_req_o.rw',
                'data_mem_cyc': '1',
                'ibus_rsp_i': {
                    'ack': 'core_ack_mux', 'err': "'0'", 'data': 'core_data_in_mux',
                },
                'dbus_rsp_i': {
                    'ack': 'data_mem_ack_mux', 'err': "'0'", 'data': 'data_mem_data_in_mux',
                },
            }
            candidate_path.write_text(json.dumps(candidate), encoding='utf-8')
            observed.clear()
            with mock.patch.object(hdl_process, 'BUILD_DIR', root / 'effective_build'), \
                    mock.patch.object(hdl_process, '_run_capture', side_effect=run_bounded):
                main._build_wrapper(
                    str(candidate_config), 'neorv32', 10, 'unused',
                    str(source_root), str(output), False, False,
                )
            self.assertEqual([result.returncode for result in observed], [0, 0, 0, 0])
            self.assertIn('Expected output reached', observed[-1].stdout)
            waveform = (root / 'effective_build/build/top.vcd').read_text(encoding='utf-8')
            ack_signal = re.search(
                r'\$var\s+\w+\s+1\s+(\S+)\s+core_ack_mux\s+\$end',
                waveform,
            )
            self.assertIsNotNone(ack_signal)
            self.assertRegex(waveform, rf'(?m)^1{re.escape(ack_signal.group(1))}$')
            self.assertEqual(
                hashlib.sha256(config_path.read_bytes()).hexdigest(),
                pinned['config_sha256'],
            )


if __name__ == '__main__':
    unittest.main()
