"""Focused input-contract coverage for opt-in VHDL validation jobs."""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import main  # noqa: E402


WRAPPER = """library ieee;
use ieee.std_logic_1164.all;
use std.env.all;
library fixture_lib;
use fixture_lib.fixture_settings.all;

entity processorci_top is
  generic (ENABLE : boolean := false);
  port (
    sys_clk : in std_logic; rst_n : in std_logic;
    core_cyc : out std_logic; core_stb : out std_logic;
    core_we : out std_logic; core_addr : out std_logic_vector(31 downto 0);
    core_data_out : out std_logic_vector(31 downto 0);
    core_data_in : in std_logic_vector(31 downto 0);
    core_ack : in std_logic
  );
end entity;
architecture rtl of processorci_top is
begin
  core_cyc <= '1' when rst_n = '1' and ENABLE and SIGNATURE_ENABLED else '0';
  core_stb <= '1' when rst_n = '1' and ENABLE and SIGNATURE_ENABLED else '0';
  core_we <= '1' when rst_n = '1' and ENABLE and SIGNATURE_ENABLED else '0';
  core_addr <= x"0000003C";
  core_data_out <= x"00000005";
  process
  begin
    wait for 100 ns;
    stop;
    wait;
  end process;
end architecture;
"""
PACKAGE = "package fixture_settings is constant SIGNATURE_ENABLED : boolean := true; end package;\n"
OTHER = "package other_settings is end package;\n"


def invoke(wrapper: Path, *options: str):
    stdout, stderr = io.StringIO(), io.StringIO()
    argv = ['main.py', '--validate', '-p', 'synthetic_vhdl',
            '--wrapper-path', str(wrapper), *options]
    with mock.patch.object(sys, 'argv', argv), redirect_stdout(stdout), redirect_stderr(stderr):
        with unittest.TestCase().assertRaises(SystemExit) as caught:
            main.main()
    return caught.exception.code, stdout.getvalue(), stderr.getvalue()


class VhdlJobOptionsTests(unittest.TestCase):
    def test_ordered_typed_kwargs_and_omitted_defaults(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            wrapper, first, second = (root / name for name in ('top.vhd', 'pkg.vhd', 'other.vhdl'))
            for path in (wrapper, first, second):
                path.write_text('fixture\n')
            with mock.patch.object(main, 'validate_wrapper_simulation', return_value={'status': 'pass'}) as validator:
                code, stdout, _ = invoke(
                    wrapper, '--rtl-file', str(first), '--rtl-file', str(second),
                    '--vhdl-standard', '93c', '--vhdl-work-library', 'work',
                    '--vhdl-source-library', 'fixture_lib', '--vhdl-source-library', 'work',
                    '--vhdl-generic', 'ENABLE=true', '--vhdl-generic', 'COUNT=-12')
                self.assertEqual(code, 0)
                self.assertEqual(len(stdout.splitlines()), 1)
                kwargs = validator.call_args.kwargs
                self.assertEqual(kwargs['files_list'], [os.path.abspath(first), os.path.abspath(second)])
                self.assertEqual(kwargs['vhdl_standard'], '93c')
                self.assertEqual(kwargs['vhdl_work_library'], 'work')
                self.assertEqual(kwargs['vhdl_source_libraries'], ['fixture_lib', 'work'])
                self.assertEqual(kwargs['vhdl_generics'], {'ENABLE': True, 'COUNT': -12})
                self.assertFalse(Path(kwargs['build_dir']).exists())
                validator.reset_mock()
                code, _, _ = invoke(wrapper, '--rtl-file', str(first))
                self.assertEqual(code, 0)
                self.assertTrue({'vhdl_standard', 'vhdl_work_library', 'vhdl_source_libraries',
                                 'vhdl_generics'}.isdisjoint(validator.call_args.kwargs))
                validator.reset_mock()
                code, _, _ = invoke(wrapper, '--simulation-mode', 'strict')
                self.assertEqual(code, 0)
                self.assertTrue(validator.call_args.kwargs['is_vhdl'])
                self.assertEqual(validator.call_args.kwargs['simulation_mode'], 'strict')

    def test_invalid_inputs_rejected_before_build(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            wrapper, sv, source = (root / name for name in ('top.vhd', 'top.sv', 'pkg.vhd'))
            for path in (wrapper, sv, source):
                path.write_text('fixture\n')
            cases = [
                (wrapper, ('--rtl-file', str(source), '--vhdl-source-library', 'work',
                           '--vhdl-source-library', 'work'), 'count must match'),
                (wrapper, ('--vhdl-work-library', '9bad'), 'library identifier'),
                (wrapper, ('--vhdl-source-library', 'bad-name'), 'library identifier'),
                (wrapper, ('--vhdl-generic', '9BAD=true'), 'VHDL identifier'),
                (wrapper, ('--vhdl-generic', 'ENABLE=True'), 'canonical boolean'),
                (wrapper, ('--vhdl-generic', 'ENABLE=01'), 'canonical boolean'),
                (wrapper, ('--vhdl-generic', 'ENABLE=1+2'), 'canonical boolean'),
                (wrapper, ('--vhdl-generic', 'ENABLE=true', '--vhdl-generic', 'enable=false'), 'duplicate'),
                (sv, ('--vhdl-standard', '08'), 'requires a VHDL wrapper'),
                (sv, ('--vhdl-work-library', 'work'), 'requires a VHDL wrapper'),
                (sv, ('--vhdl-source-library', 'work'), 'requires a VHDL wrapper'),
                (sv, ('--vhdl-generic', 'ENABLE=true'), 'requires a VHDL wrapper'),
            ]
            with mock.patch.object(main.tempfile, 'TemporaryDirectory') as build, \
                 mock.patch.object(main, 'validate_wrapper_simulation') as validator:
                for selected, options, expected in cases:
                    with self.subTest(options=options):
                        code, stdout, stderr = invoke(selected, *options)
                        self.assertEqual(code, 2)
                        self.assertEqual(stdout, '')
                        self.assertIn(expected, stderr)
                build.assert_not_called()
                validator.assert_not_called()

    @unittest.skipUnless(shutil.which('ghdl'), 'GHDL is unavailable')
    def test_real_ghdl_explicit_positive_and_negative(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            caller = root / 'caller'
            caller.mkdir()
            (caller / 'outputs').mkdir()
            (caller / 'outputs' / 'sentinel').write_bytes(b'keep\n')
            wrapper, source, other = (root / name for name in ('top.vhdl', 'settings.vhd', 'other.vhd'))
            for path, content in ((wrapper, WRAPPER), (source, PACKAGE), (other, OTHER)):
                path.write_text(content, encoding='utf-8')
            original = {path: path.read_bytes() for path in (wrapper, source, other)}
            common = [sys.executable, str(ROOT / 'main.py'), '--validate', '-p', 'synthetic_vhdl',
                      '--wrapper-path', str(wrapper), '--rtl-file', str(source), '--rtl-file', str(other),
                      '--vhdl-standard', '08', '--vhdl-work-library', 'work',
                      '--vhdl-source-library', 'fixture_lib', '--vhdl-source-library', 'work',
                      '--simulation-cycles', '30']
            for enabled, expected in ((True, 'pass'), (False, 'signature_missing')):
                with self.subTest(enabled=enabled):
                    result = subprocess.run(
                        [*common, '--vhdl-generic', f'ENABLE={str(enabled).lower()}'],
                        cwd=caller, capture_output=True, text=True, timeout=120, check=False)
                    self.assertEqual(len(result.stdout.splitlines()), 1, result.stderr + result.stdout)
                    payload = json.loads(result.stdout)
                    self.assertEqual(payload['status'], expected, result.stderr + result.stdout)
                    self.assertEqual(payload['stage'], 'signature')
                    self.assertIs(payload['smoke_only'], enabled)
                    self.assertIs(payload['signature_found'], enabled)
                    self.assertEqual(result.returncode, 0 if enabled else 1)
                    if enabled:
                        self.assertIn('signature-only', payload['reason'])
                        self.assertFalse(payload['transaction_validation']['complete'])
                    self.assertEqual({path: path.read_bytes() for path in original}, original)
                    self.assertEqual(sorted(p.name for p in caller.iterdir()), ['outputs'])
                    self.assertEqual((caller / 'outputs' / 'sentinel').read_bytes(), b'keep\n')


if __name__ == '__main__':
    unittest.main()
