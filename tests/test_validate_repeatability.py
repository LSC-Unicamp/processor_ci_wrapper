"""P0-C criterion (3): bounded, pinned repeatability checkpoint for the
accepted SystemVerilog ``main.py --validate`` CLI (commit ``b0991d5``).

What this file does
-------------------
* Asserts hard-coded SHA-256 pins for the synthetic ``known_good`` wrapper
  fixture and the default signature memory image (``internal/memory.hex``,
  the validator default when ``--memory-file`` is omitted), plus the pinned
  Verilator version and absolute executable identity, BEFORE any validation
  runs.
* Invokes the SAME exact ``--validate`` argv twice, in two isolated
  temporary caller directories, with the same pinned inputs. This file is
  the only Verilator activity for this checkpoint: exactly two real builds,
  both through the CLI.
* Requires both runs to exit 0 with exactly one structured JSON record:
  status ``pass`` / stage ``runtime``, ``signature_found`` true,
  ``smoke_only`` true and ``directed_validation.status`` ``unknown``.
* Compares the two results field by field — including the parsed bus-trace
  record and the raw trace/signature tail — normalizing ONLY the explicitly
  identified ephemeral temporary build directory (and temporary caller
  directory) paths, which are the only legitimate run-to-run differences.
* Verifies the pinned fixture/memory bytes are unchanged after both runs
  and that no wrapper/build artifact appears under either caller directory.

What this file is NOT (honesty boundaries)
------------------------------------------
Two matching signature smokes are repeatability evidence only. They are NOT
behavioral qualification of the wrapper, do NOT close P0-C (the
failed-generation preservation criterion and the full milestone remain
open), imply no VHDL parity (this CLI route rejects VHDL outright), and are
NOT real-core evidence: the fixture is synthetic and the validator result is
smoke-only by construction (no behavioral oracle). A mismatch between the
two runs fails this test with a per-field diff. If a full stable comparison
ever proves impossible, the exact volatile field must be documented here and
the assertion honestly limited to the remaining stable fields; no such
limitation is applied in this version.

Pinned inputs (captured with sha256sum at commit ``6b8e823`` on this host)
--------------------------------------------------------------------------
tests/fixtures/known_good/processorci_top.sv
    SHA-256 93ca9c121aa704727caa7d74fd4d17a59f424162f76efa31c37afa53f75d7a13
internal/memory.hex (validator default signature image)
    SHA-256 5adad510333a71b8b538f440db4f082579a40e8b06e678910994e4571344d5ec
Verilator identity on this host
    Verilator 5.054 2026-11-01 rev v5.054 at /usr/bin/verilator
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
MAIN_PY = REPO_ROOT / 'main.py'
KNOWN_GOOD_WRAPPER = (
    REPO_ROOT / 'tests' / 'fixtures' / 'known_good' / 'processorci_top.sv'
)
DEFAULT_MEMORY = REPO_ROOT / 'internal' / 'memory.hex'

# Hard-coded pins; drift of any pinned input fails before a single build.
KNOWN_GOOD_WRAPPER_SHA256 = (
    '93ca9c121aa704727caa7d74fd4d17a59f424162f76efa31c37afa53f75d7a13'
)
DEFAULT_MEMORY_SHA256 = (
    '5adad510333a71b8b538f440db4f082579a40e8b06e678910994e4571344d5ec'
)
PINNED_VERILATOR_VERSION = 'Verilator 5.054 2026-11-01 rev v5.054'
PINNED_VERILATOR_EXECUTABLE = '/usr/bin/verilator'

# The SAME exact argv tuple for both runs (module-level constant so the two
# subprocess invocations cannot accidentally diverge). No --memory-file: the
# pinned validator default internal/memory.hex is used.
VALIDATE_ARGV = (
    '-p', 'synthetic_known_good',
    '--wrapper-path', str(KNOWN_GOOD_WRAPPER),
)

# Sentinels replacing the ONLY explicitly identified ephemeral paths:
# each run's temporary build directory (main.py prefix
# 'processorci-validate-', containing build/top.vcd and
# build/Vverification_top) and each run's temporary caller directory.
_BUILD_SENTINEL = '<EPHEMERAL-TEMP-BUILD-DIR>'
_CALLER_SENTINEL = '<EPHEMERAL-TEMP-CALLER-DIR>'

EXPECTED_SIGNATURE = (0x3C, 0x5)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _has_expected_signature(text: str) -> bool:
    """Signature-line presence, mirroring core.hdl_process._parse_signature."""
    for line in (text or '').splitlines():
        values = line.strip().split(',')
        if len(values) != 3:
            continue
        try:
            addr = int(values[0], 16)
            data = int(values[1], 16)
        except ValueError:
            continue
        if (addr, data) == EXPECTED_SIGNATURE:
            return True
    return False


def _field_diffs(a, b, path: str = '') -> list[str]:
    """Human-readable per-field differences between two result structures."""
    diffs: list[str] = []
    if isinstance(a, dict) and isinstance(b, dict):
        for key in sorted(set(a) | set(b)):
            child = f'{path}.{key}' if path else str(key)
            if key not in a:
                diffs.append(f'{child}: missing in run A (run B: {b[key]!r})')
            elif key not in b:
                diffs.append(f'{child}: missing in run B (run A: {a[key]!r})')
            else:
                diffs.extend(_field_diffs(a[key], b[key], child))
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            diffs.append(
                f'{path}: length differs (run A={len(a)}, run B={len(b)})'
            )
        for index, (x, y) in enumerate(zip(a, b)):
            diffs.extend(_field_diffs(x, y, f'{path}[{index}]'))
    elif a != b:
        diffs.append(f'{path}: run A={a!r} vs run B={b!r}')
    return diffs


class ValidateRepeatabilityTests(unittest.TestCase):
    """P0-C criterion (3): same pinned inputs reproduce the CLI result."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.verilator = shutil.which('verilator')
        if cls.verilator is None:
            raise unittest.SkipTest(
                'Verilator is not available; this pinned repeatability '
                'checkpoint requires the real tool (two CLI builds).'
            )

    # -- pinning -----------------------------------------------------------

    def _assert_pins(self) -> None:
        """Pinned fixture/memory bytes and toolchain identity, before runs."""
        self.assertEqual(
            _sha256(KNOWN_GOOD_WRAPPER), KNOWN_GOOD_WRAPPER_SHA256,
            'known_good wrapper fixture drift: the pinned SHA-256 no longer '
            'matches; the repeatability checkpoint is invalid until re-pinned '
            'and re-reviewed.',
        )
        self.assertEqual(
            _sha256(DEFAULT_MEMORY), DEFAULT_MEMORY_SHA256,
            'default memory.hex drift: the pinned SHA-256 no longer matches; '
            'the repeatability checkpoint is invalid until re-pinned and '
            're-reviewed.',
        )
        version = subprocess.run(
            [self.verilator, '--version'],
            capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertEqual(
            version.stdout.strip(), PINNED_VERILATOR_VERSION,
            'Verilator toolchain drift: the pinned version no longer matches; '
            'repeatability evidence from a different Verilator is not valid '
            'against this checkpoint.',
        )
        self.assertEqual(
            os.path.realpath(self.verilator), PINNED_VERILATOR_EXECUTABLE,
            'Verilator absolute executable identity differs from the pinned '
            'identity captured for this checkpoint.',
        )

    # -- run helpers -------------------------------------------------------

    def _run_validate(self, cwd: Path) -> subprocess.CompletedProcess:
        cmd = [sys.executable, str(MAIN_PY), '--validate', *VALIDATE_ARGV]
        return subprocess.run(
            cmd, cwd=str(cwd), capture_output=True, text=True,
            timeout=900, check=False,
        )

    def _single_json_line(self, text: str, label: str) -> dict:
        lines = [line for line in text.splitlines() if line.strip()]
        self.assertEqual(
            len(lines), 1,
            f'{label}: expected exactly one JSON line on stdout, got '
            f'{len(lines)}: {text!r}',
        )
        return json.loads(lines[0])

    def _assert_structured_pass(self, result: dict, label: str) -> None:
        self.assertEqual(result['status'], 'pass',
                         f'{label}: {result.get("reason")}')
        self.assertEqual(result['stage'], 'runtime',
                         f'{label}: {result.get("reason")}')
        self.assertTrue(result['smoke_only'],
                        f'{label}: signature success must stay smoke-only')
        self.assertTrue(result['signature_found'],
                        f'{label}: expected signature not found')
        self.assertEqual(
            result['directed_validation']['status'], 'unknown',
            f'{label}: no directed workload was selected',
        )
        self.assertIn('Signature found (smoke-only/signature-only)',
                      result['reason'])
        self.assertIn('not protocol validation', result['reason'])
        transactions = result['transaction_validation']
        self.assertGreaterEqual(transactions['transaction_count'], 1,
                                f'{label}: no bus transactions observed')
        self.assertTrue(transactions['trace_consistent'],
                        f'{label}: trace-level consistency not satisfied')
        self.assertTrue(
            _has_expected_signature(result['stdout_tail']),
            f'{label}: signature line (0x3C, 0x5) missing from stdout tail',
        )
        self.assertTrue(
            any(line.strip().startswith('END_OF_SIM,')
                for line in result['stdout_tail'].splitlines()),
            f'{label}: END_OF_SIM marker missing from stdout tail',
        )

    def _assert_caller_clean(self, cwd: Path) -> None:
        """No wrapper/build artifact and no default BUILD_DIR under the caller."""
        self.assertFalse((cwd / 'build').exists(),
                         'validator build must not use a default BUILD_DIR '
                         'in the caller directory')
        self.assertEqual(
            sorted(p.name for p in (cwd / 'outputs').iterdir()), ['sentinel'],
            'caller output directory must keep only its sentinel',
        )
        self.assertEqual(list(cwd.rglob('*.sv')), [],
                         'no wrapper-like artifact may appear in the caller')
        self.assertEqual(list(cwd.rglob('Vverification_top')), [],
                         'no simulation executable may appear in the caller')
        self.assertEqual(list(cwd.rglob('*.vcd')), [],
                         'no VCD may appear in the caller')

    # -- normalization -----------------------------------------------------

    def _ephemeral_build_root(self, result: dict, label: str) -> Path:
        """Derive and explicitly identify the run's ephemeral build root."""
        vcd = Path(result['vcd_path'])
        root = vcd.parent.parent  # <root>/build/top.vcd
        self.assertEqual(vcd.name, 'top.vcd', f'{label}: unexpected vcd path')
        command = result['command']
        self.assertEqual(len(command), 1,
                         f'{label}: expected exactly one recorded command')
        executable = Path(command[0])
        self.assertEqual(executable.name, 'Vverification_top',
                         f'{label}: unexpected simulation executable')
        self.assertEqual(executable.parent.parent, root,
                         f'{label}: command and vcd paths disagree on the '
                         'ephemeral build root')
        temp_root = Path(tempfile.gettempdir()).resolve()
        self.assertEqual(
            os.path.commonpath([str(root), str(temp_root)]), str(temp_root),
            f'{label}: build root is not under the system temp directory: {root}',
        )
        self.assertTrue(
            root.name.startswith('processorci-validate-'),
            f'{label}: build root is not an explicitly identified ephemeral '
            f'CLI temp directory: {root}',
        )
        return root

    def _normalize(self, result: dict, caller_root: Path, label: str) -> dict:
        """Replace only the identified ephemeral paths with sentinels."""
        build_root = self._ephemeral_build_root(result, label)
        replacements = (
            (str(caller_root.resolve()), _CALLER_SENTINEL),
            (str(caller_root), _CALLER_SENTINEL),
            (str(build_root), _BUILD_SENTINEL),
        )

        def walk(value):
            if isinstance(value, str):
                for needle, sentinel in replacements:
                    value = value.replace(needle, sentinel)
                return value
            if isinstance(value, list):
                return [walk(item) for item in value]
            if isinstance(value, dict):
                return {key: walk(item) for key, item in value.items()}
            return value

        return walk(result)

    # -- the checkpoint ----------------------------------------------------

    def test_same_pinned_argv_twice_reproduces_the_validation_result(self):
        # (0) Pinned inputs and toolchain identity, asserted BEFORE any run.
        self._assert_pins()
        before_wrapper = _sha256(KNOWN_GOOD_WRAPPER)
        before_memory = _sha256(DEFAULT_MEMORY)

        # (1) Two isolated caller directories, the SAME exact argv each time.
        runs = []
        holders = []
        try:
            for label in ('run A', 'run B'):
                holder = tempfile.TemporaryDirectory(
                    prefix='wrapper-repeatability-')
                holders.append(holder)
                cwd = Path(holder.name)
                outputs = cwd / 'outputs'
                outputs.mkdir()
                (outputs / 'sentinel').write_text(
                    'caller artifact\n', encoding='utf-8')

                proc = self._run_validate(cwd)
                self.assertEqual(
                    proc.returncode, 0,
                    f'{label}: CLI exited {proc.returncode}: {proc.stderr}',
                )
                result = self._single_json_line(proc.stdout, label)
                self._assert_structured_pass(result, label)
                self._assert_caller_clean(cwd)
                runs.append((cwd, result))
        finally:
            for holder in holders:
                holder.cleanup()

        (cwd_a, result_a), (cwd_b, result_b) = runs

        # (2) Stable semantic fields plus trace/signature output, compared
        # exactly after normalizing only the identified ephemeral paths.
        normalized_a = self._normalize(result_a, cwd_a, 'run A')
        normalized_b = self._normalize(result_b, cwd_b, 'run B')
        self.assertEqual(
            normalized_a['stdout_tail'], normalized_b['stdout_tail'],
            'raw trace/signature output differs between identical pinned '
            'runs',
        )
        self.assertEqual(
            normalized_a['transaction_validation'],
            normalized_b['transaction_validation'],
            'parsed bus-trace record differs between identical pinned runs',
        )
        self.assertEqual(
            normalized_a['wrapper_path'], str(KNOWN_GOOD_WRAPPER),
            'wrapper_path must be the pinned absolute fixture path',
        )
        diffs = _field_diffs(normalized_a, normalized_b)
        self.assertEqual(
            diffs, [],
            'run-to-run field differences for identical pinned inputs:\n'
            + '\n'.join(diffs),
        )

        # (3) Fixture bytes unchanged; pins still hold after both runs.
        self.assertEqual(_sha256(KNOWN_GOOD_WRAPPER), before_wrapper,
                         'known_good wrapper bytes changed during validation')
        self.assertEqual(_sha256(DEFAULT_MEMORY), before_memory,
                         'default memory.hex bytes changed during validation')
        self._assert_pins()


if __name__ == '__main__':
    unittest.main()
