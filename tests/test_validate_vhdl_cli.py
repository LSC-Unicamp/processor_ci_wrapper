"""Bounded real-GHDL coverage of the existing-wrapper VHDL CLI route."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
import main  # noqa: E402


WRAPPER = """library ieee;
use ieee.std_logic_1164.all;
use std.env.all;
use work.fixture_settings.all;

entity processorci_top is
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
  core_cyc <= '1' when rst_n = '1' and SIGNATURE_ENABLED else '0';
  core_stb <= '1' when rst_n = '1' and SIGNATURE_ENABLED else '0';
  core_we <= '1' when rst_n = '1' and SIGNATURE_ENABLED else '0';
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


def source_text(enabled: bool) -> str:
    value = 'true' if enabled else 'false'
    return ("package fixture_settings is\n"
            f"  constant SIGNATURE_ENABLED : boolean := {value};\n"
            "end package;\n")


class ValidateVhdlCliTests(unittest.TestCase):
    def test_real_ghdl_signature_and_missing_signature(self) -> None:
        for enabled, expected_status, expected_exit in (
            (True, 'pass', 0), (False, 'signature_missing', 1),
        ):
            with self.subTest(enabled=enabled), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                caller = root / 'caller'
                caller.mkdir()
                (caller / 'outputs').mkdir()
                (caller / 'outputs' / 'sentinel').write_bytes(b'keep\n')
                wrapper = root / 'processorci_top.vhdl'
                source = root / 'fixture_settings.vhd'
                wrapper.write_text(WRAPPER, encoding='utf-8')
                source.write_text(source_text(enabled), encoding='utf-8')
                wrapper_before, source_before = wrapper.read_bytes(), source.read_bytes()
                proc = subprocess.run(
                    [sys.executable, str(REPO_ROOT / 'main.py'), '--validate',
                     '-p', 'synthetic_vhdl', '--wrapper-path', str(wrapper),
                     '--rtl-file', str(source), '--simulation-cycles', '30'],
                    cwd=caller, capture_output=True, text=True, timeout=120,
                    check=False,
                )
                self.assertEqual(proc.returncode, expected_exit, proc.stderr + proc.stdout)
                self.assertEqual(len(proc.stdout.splitlines()), 1, proc.stdout)
                result = json.loads(proc.stdout)
                self.assertEqual(result['status'], expected_status, result['reason'])
                self.assertEqual(result['stage'], 'signature')
                self.assertIs(result['smoke_only'], enabled)
                self.assertIs(result['signature_found'], enabled)
                if enabled:
                    self.assertIn('signature-only', result['reason'])
                    self.assertFalse(result['transaction_validation']['complete'])
                self.assertEqual(wrapper.read_bytes(), wrapper_before)
                self.assertEqual(source.read_bytes(), source_before)
                self.assertEqual(sorted(p.name for p in caller.iterdir()), ['outputs'])
                self.assertEqual(sorted(p.name for p in (caller / 'outputs').iterdir()), ['sentinel'])
                self.assertFalse((caller / 'build').exists())

    def test_vhdl_flags_and_upfront_rejections(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            wrapper = root / 'wrapper.vhd'
            source = root / 'source.vhdl'
            sv = root / 'mixed.sv'
            data = root / 'data.hex'
            for path in (wrapper, source, sv, data):
                path.write_text('fixture\n', encoding='utf-8')

            def invoke(*args: str) -> tuple[int, str, str]:
                stdout, stderr = io.StringIO(), io.StringIO()
                with mock.patch.object(sys, 'argv', ['main.py', '--validate', '-p', 'synthetic_vhdl',
                                                    '--wrapper-path', str(wrapper), *args]), \
                     redirect_stdout(stdout), redirect_stderr(stderr):
                    with self.assertRaises(SystemExit) as exit_info:
                        main.main()
                return exit_info.exception.code, stdout.getvalue(), stderr.getvalue()

            with mock.patch.object(main, 'validate_wrapper_simulation', return_value={
                'status': 'pass', 'stage': 'signature', 'smoke_only': True,
                'signature_found': True,
            }) as validator, mock.patch.object(main, 'build_wrapper') as generation:
                code, stdout, stderr = invoke('--rtl-file', str(source),
                                         '--include-dir', str(root),
                                         '--extra-flag=--warn-no-binding',
                                         '--simulation-cycles', '30', '--timeout', '20')
                self.assertEqual(code, 0, stderr)
                self.assertEqual(json.loads(stdout)['status'], 'pass')
                kwargs = validator.call_args.kwargs
                self.assertIs(kwargs['is_vhdl'], True)
                self.assertEqual(kwargs['files_list'], [os.path.abspath(source)])
                self.assertEqual(kwargs['include_flags'], [f'-I{os.path.abspath(root)}'])
                self.assertEqual(kwargs['extra_flags'], ['--warn-no-binding'])
                self.assertEqual(kwargs['simulation_cycles'], 30)
                self.assertEqual(kwargs['timeout'], 20)
                self.assertFalse(Path(kwargs['build_dir']).exists())
                generation.assert_not_called()

                validator.reset_mock()
                code, stdout, stderr = invoke('--simulation-mode', 'strict')
                self.assertEqual(code, 0, stderr)
                self.assertEqual(json.loads(stdout)['status'], 'pass')
                self.assertEqual(validator.call_args.kwargs['simulation_mode'], 'strict')

                for args, phrase in (
                    (('--rtl-file', str(sv)), 'VHDL .vhd/.vhdl'),
                    (('--data-memory-file', str(data)), 'requires --second-memory'),
                ):
                    with self.subTest(args=args):
                        validator.reset_mock()
                        code, stdout, stderr = invoke(*args)
                        self.assertEqual(code, 2)
                        self.assertEqual(stdout, '')
                        self.assertIn(phrase, stderr)
                        validator.assert_not_called()
                generation.assert_not_called()


if __name__ == '__main__':
    unittest.main()
