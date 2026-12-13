"""Regression tests for Wrapper fixtures exercising real validation logic.

These tests call `core.hdl_process.validate_wrapper_simulation` directly against
explicit synthetic fixtures under `tests/fixtures/**`. They exercise the actual
validation pipeline (Verilator compilation, simulation execution, signature
parsing, and observed BUS trace evidence) plus an independent test-side expectation;
the default production success gate remains signature-only; a separate named synthetic directed profile is opt-in. They are independent of external core commits, RTL repos, Ollama,
or network access.

Each fixture asserts the structured result (status, stage, reason) plus the
provenance fields (smoke_only, signature_found, transaction_validation) so that
both the outcome and *why* it occurred are captured.

Legacy independent oracle (test-side, not in core/hdl_process.py):
  `_independent_bus_oracle` parses the machine-readable BUS trace
  (`BUS:<W|R>,0x<addr>,0x<wdata>,0x<rdata>,<cycle>`) emitted by `soc_main.cpp`
  and compares it against a specified expected transaction list, reporting the
  first divergence (index, kind, expected, actual). This is test-side evidence
  only; it does not alter `validate_wrapper_simulation` results. The validator
  leaves legacy signature success smoke-only regardless of oracle outcome.
  The separately named synthetic directed profile uses the production gate.
"""

from __future__ import annotations

import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import hdl_process  # noqa: E402
from core.hdl_process import validate_wrapper_simulation  # noqa: E402
from core.directed_workload import (  # noqa: E402
    MASKED_DELAY_WORKLOAD_ID,
    WORKLOAD_ID,
)
from core.transaction_oracle import ExpectedEvent, compare  # noqa: E402
from core.wishbone_response_monitor import monitor  # noqa: E402

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def fixture_path(name: str) -> Path:
    return FIXTURES_DIR / name / "processorci_top.sv"


# Machine-readable behavioral bus trace lines emitted by soc_main.cpp:
#   BUS:<W|R>,0x<addr>,0x<wdata>,0x<rdata>,<cycle>
_BUS_LINE_RE = re.compile(
    r'^BUS:([WR]),(0x[0-9A-Fa-f]+),(0x[0-9A-Fa-f]+),(0x[0-9A-Fa-f]+),(\d+)\s*$'
)


def _parse_bus_transactions(stdout: str) -> list[dict]:
    """Parse BUS trace lines from simulation stdout into ordered transactions."""
    transactions = []
    for line in (stdout or '').splitlines():
        match = _BUS_LINE_RE.match(line.strip())
        if match:
            transactions.append(
                {
                    'type': match.group(1),
                    'addr': int(match.group(2), 16),
                    'wdata': int(match.group(3), 16),
                    'rdata': int(match.group(4), 16),
                    'cycle': int(match.group(5)),
                }
            )
    return transactions


def _dedup_consecutive(transactions: list[dict]) -> list[dict]:
    """Collapse consecutive identical transactions (same type/addr/wdata).

    soc_main.cpp emits one BUS line per cycle where cyc && stb is high, so a
    single bus transaction can span multiple cycles and produce several
    identical BUS lines. Deduplicating consecutive identical transactions
    recovers the logical transaction stream for oracle comparison.
    """
    if not transactions:
        return []
    deduped = [transactions[0]]
    for tx in transactions[1:]:
        prev = deduped[-1]
        if (tx["type"], tx["addr"], tx["wdata"]) == (
            prev["type"],
            prev["addr"],
            prev["wdata"],
        ):
            continue
        deduped.append(tx)
    return deduped


def _independent_bus_oracle(
    stdout: str, expected_transactions: list[dict]
) -> dict:
    """Independent expected-transaction bus oracle (test-side only).

    Compares the observed bus trace against a specified expected transaction
    list and reports the first divergence. This does NOT change
    `validate_wrapper_simulation` behavior; it is independent evidence used to
    show that a signature pass can coexist with a bus-trace divergence.

    Returns a dict with:
        expected_count : number of expected transactions
        actual_count   : number of observed transactions
        transactions   : observed transaction list
        first_divergence: None if divergence-free, else a dict with
            index   : position in the expected list where divergence occurs
            kind    : 'mismatch' (observed differs), 'extra' (observed has
                      more transactions than expected), or 'missing' (expected
                      transaction never observed)
            expected: the expected transaction at that index, or None
            actual  : the observed transaction at that index, or None
        divergence_free: True when no divergence was found
    """
    actual = _dedup_consecutive(_parse_bus_transactions(stdout))
    first_divergence = None
    for i, expected in enumerate(expected_transactions):
        if i >= len(actual):
            first_divergence = {
                'index': i,
                'kind': 'missing',
                'expected': expected,
                'actual': None,
            }
            break
        actual_tx = actual[i]
        if (actual_tx['type'], actual_tx['addr'], actual_tx['wdata']) != (
            expected['type'],
            expected['addr'],
            expected['wdata'],
        ):
            first_divergence = {
                'index': i,
                'kind': 'mismatch',
                'expected': expected,
                'actual': actual_tx,
            }
            break
    if first_divergence is None and len(actual) > len(expected_transactions):
        first_divergence = {
            'index': len(expected_transactions),
            'kind': 'extra',
            'expected': None,
            'actual': actual[len(expected_transactions)],
        }
    return {
        'expected_count': len(expected_transactions),
        'actual_count': len(actual),
        'transactions': actual,
        'first_divergence': first_divergence,
        'divergence_free': first_divergence is None,
    }


class RegressionFixtureTests(unittest.TestCase):
    """Validate the known-good and known-failing regression fixtures."""

    def _build_dir(self, name: str) -> Path:
        return FIXTURES_DIR / name / "build"

    def test_known_good_passes(self) -> None:
        """A correct wrapper produces the expected signature -> signature-smoke pass.

        The known_good fixture writes 0x5 to addr 0x3C, which _parse_signature
        recognizes as EXPECTED_SIGNATURE == (0x3C, 0x5). Without a named
        directed workload, the validator treats signature success as smoke-only: trace-level consistency
        (ordered cycles + end-of-sim marker) is evidence only, NOT protocol
        validation, and there is no expected-transaction/behavioral oracle.
        Hence known_good is a signature-smoke example only — status "pass" with
        smoke_only=True — and no behavioral pass/failure is asserted.
        """
        result = validate_wrapper_simulation(
            cpu_name="known_good",
            files_list=[],
            include_flags=[],
            wrapper_path=fixture_path("known_good"),
            build_dir=self._build_dir("known_good"),
        )
        self.assertEqual(result["status"], "pass", result["reason"])
        self.assertEqual(result["stage"], "runtime")
        self.assertTrue(result["smoke_only"], "known_good must be signature-smoke, not a full behavioral pass")
        self.assertTrue(result["signature_found"])
        self.assertEqual(result['directed_validation']['status'], 'unknown')
        self.assertIn("Signature found (smoke-only/signature-only)", result["reason"])
        self.assertIn("not protocol validation", result["reason"])
        self.assertIsInstance(result.get("stdout_tail"), str)
        # Positive (independent oracle): the observed bus trace matches the
        # specified expected transaction list (signature write only), so there
        # is no first divergence. This is the positive fixture command:
        #   validate_wrapper_simulation(cpu_name="known_good", ...)
        # Exact expected exit/status: pytest exit 0; validation result
        #   status="pass", stage="runtime", smoke_only=True, signature_found=True,
        #   oracle divergence_free=True.
        stdout = result.get("stdout") or result.get("stdout_tail") or ""
        oracle = _independent_bus_oracle(
            stdout,
            expected_transactions=[
                {'type': 'W', 'addr': 0x3C, 'wdata': 0x5, 'rdata': 0x0},
            ],
        )
        self.assertTrue(oracle["divergence_free"], "known_good bus trace must match expected signature transaction (positive oracle)")
        self.assertEqual(oracle["first_divergence"], None)
        # Independent test-side trace oracle on stdout_tail only: the observed
        # ACCEPTED_EVENT trace matches the single expected signature write
        # exactly (one event, cycle 12). No production result promotion
        # follows; this is trace-level evidence, not a behavioral or protocol
        # pass/fail.
        expected = [
            ExpectedEvent(port='core', we=True, addr=0x3C, sel=0xF,
                          wdata=0x5, rdata=0, cycle=12),
        ]
        trace = compare(expected, result['stdout_tail'])
        self.assertEqual(trace.status, 'pass')
        self.assertEqual(trace.event_count, 1)

    def test_known_failing_compile(self) -> None:
        """Invalid SystemVerilog fails Verilator compilation -> compile_error."""
        result = validate_wrapper_simulation(
            cpu_name="known_failing_compile",
            files_list=[],
            include_flags=[],
            wrapper_path=fixture_path("known_failing_compile"),
            build_dir=self._build_dir("known_failing_compile"),
        )
        self.assertEqual(result["status"], "compile_error", result["reason"])
        self.assertEqual(result["stage"], "compile")
        self.assertTrue(result["reason"], "expected a non-empty compile diagnostic")
        self.assertIsInstance(result.get("command"), list)

    def test_known_failing_signature_missing(self) -> None:
        """A valid wrapper that simulates but never signs -> signature_missing."""
        result = validate_wrapper_simulation(
            cpu_name="known_failing_signature",
            files_list=[],
            include_flags=[],
            wrapper_path=fixture_path("known_failing_signature"),
            build_dir=self._build_dir("known_failing_signature"),
        )
        self.assertEqual(result["status"], "signature_missing", result["reason"])
        self.assertEqual(result["stage"], "signature")
        self.assertIn("expected signature not found", result["reason"].lower())
        self.assertFalse(result["signature_found"])

    def test_signature_pass_but_behavior_fail(self) -> None:
        """Expected signature present plus a wrong transaction -> smoke-only, behavior-unqualified.

        This processorci_top writes the EXPECTED signature (addr 0x3C, data 0x5)
        after reset, so _parse_signature recognizes EXPECTED_SIGNATURE ==
        (0x3C, 0x5) and reports signature_found=True. It ALSO performs an
        additional WRONG/unexpected bus transaction (a second write to addr 0x3C
        with the wrong data 0x9), so the design exhibits a behavior fault.

        Under the current validator, any signature success is reported as
        smoke-only (`pass`, smoke_only=True): there is no expected-transaction
        oracle that could turn the wrong transaction into a behavioral fail, and
        trace-level consistency is not protocol validation. Hence this fixture is
        behavior-unqualified: the signature passes, but no behavioral
        pass/failure is asserted. Assert smoke-only behavior only.
        """
        result = validate_wrapper_simulation(
            cpu_name="signature_pass_behavior_fail",
            files_list=[],
            include_flags=[],
            wrapper_path=fixture_path("signature_pass_behavior_fail"),
            build_dir=self._build_dir("signature_pass_behavior_fail"),
        )
        # The expected signature IS produced (so a naive signature-only check
        # passes), but an additional wrong transaction (0x3C, 0x9) is also
        # emitted. The validator cannot detect the wrong transaction (no oracle),
        # so it reports smoke-only pass — behavior-unqualified.
        self.assertEqual(result["status"], "pass", result["reason"])
        self.assertEqual(result["stage"], "runtime")
        self.assertTrue(result["smoke_only"], "signature_pass_behavior_fail must be smoke-only, not a behavioral pass")
        self.assertTrue(result["signature_found"])
        self.assertIn("Signature found (smoke-only/signature-only)", result["reason"])
        self.assertIn("not protocol validation", result["reason"])
        # Confirm the harness emitted the expected signature AND the wrong
        # transaction, proving the design ran and produced both.
        stdout = (result.get("stdout_tail") or "") + "\n" + (result.get("stdout") or "")
        self.assertIn("0000003C", stdout)
        self.assertIn("00000005", stdout)  # expected signature data present
        self.assertIn("00000009", stdout)  # additional wrong transaction present
        # Negative (independent oracle): the expected transaction list is the
        # signature write only. The observed trace has an additional wrong
        # transaction (0x3C, 0x9), so the oracle reports a first divergence at
        # index 1 (extra transaction). This is the negative fixture command:
        #   validate_wrapper_simulation(cpu_name="signature_pass_behavior_fail", ...)
        # Exact expected exit/status: pytest exit 0; validation result
        #   status="pass", stage="runtime", smoke_only=True, signature_found=True,
        #   oracle divergence_free=False, first_divergence.kind="extra",
        #   first_divergence.actual.wdata=0x9. The validator still reports
        #   smoke-only pass (no behavioral fail) because core/hdl_process.py has
        #   no expected-transaction oracle.
        oracle = _independent_bus_oracle(
            stdout,
            expected_transactions=[
                {'type': 'W', 'addr': 0x3C, 'wdata': 0x5, 'rdata': 0x0},
            ],
        )
        self.assertFalse(oracle["divergence_free"], "signature_pass_behavior_fail bus trace must diverge from expected signature transaction (negative oracle)")
        self.assertIsNotNone(oracle["first_divergence"])
        self.assertEqual(oracle["first_divergence"]["index"], 1)
        self.assertEqual(oracle["first_divergence"]["kind"], "extra")
        self.assertEqual(oracle["first_divergence"]["expected"], None)
        self.assertIsNotNone(oracle["first_divergence"]["actual"])
        self.assertEqual(oracle["first_divergence"]["actual"]["addr"], 0x3C)
        self.assertEqual(oracle["first_divergence"]["actual"]["wdata"], 0x9)

        # Independent test-side trace divergence on stdout_tail only: the
        # observed ACCEPTED_EVENT trace contains the expected signature write
        # (cycle 12) plus an extra accepted event (cycle 14, wdata 0x9). No
        # production result promotion follows; this is trace-level evidence,
        # not a behavioral or protocol pass/fail.
        expected = [
            ExpectedEvent(port='core', we=True, addr=0x3C, sel=0xF,
                          wdata=0x5, rdata=0, cycle=12),
        ]
        accepted = compare(expected, result['stdout_tail'])
        self.assertEqual((accepted.status, accepted.index, accepted.field),
                         ('fail', 1, '<extra>'))
        self.assertEqual(accepted.event_count, 2)
        self.assertIsNotNone(accepted.observed)
        self.assertEqual(accepted.observed.port, 'core')
        self.assertEqual(accepted.observed.we, True)
        self.assertEqual(accepted.observed.addr, 0x3C)
        self.assertEqual(accepted.observed.sel, 0xF)
        self.assertEqual(accepted.observed.wdata, 0x9)
        self.assertEqual(accepted.observed.cycle, 14)
        self.assertTrue(result['smoke_only'])

    def test_named_directed_workload_passes_and_extra_write_fails(self) -> None:
        """The same synthetic classic gate distinguishes exact completion from an extra write."""
        fixture = FIXTURES_DIR / 'directed_workload' / 'processorci_top.sv'
        with tempfile.TemporaryDirectory(prefix='wrapper-directed-') as directory:
            build_root = Path(directory)
            positive = validate_wrapper_simulation(
                'directed_positive', [], [], wrapper_path=fixture,
                build_dir=build_root / 'positive', simulation_cycles=40,
                directed_workload=WORKLOAD_ID,
            )
            extra = validate_wrapper_simulation(
                'directed_extra', [], [], extra_flags=['-DINJECT_EXTRA'],
                wrapper_path=fixture, build_dir=build_root / 'extra',
                simulation_cycles=40, directed_workload=WORKLOAD_ID,
            )

        self.assertEqual((positive['status'], positive['stage']), ('pass', 'directed'))
        self.assertTrue(positive['signature_found'])
        self.assertFalse(positive['smoke_only'])
        evidence = positive['directed_validation']
        self.assertEqual(evidence['status'], 'passed')
        self.assertEqual(evidence['workload_id'], WORKLOAD_ID)
        self.assertEqual((evidence['monitor_status'], evidence['oracle_status']),
                         ('pass', 'pass'))
        self.assertEqual((evidence['response_count'], evidence['accepted_count'],
                          evidence['completion_count']), (4, 4, 1))
        self.assertEqual(evidence['observed_events'][1]['rdata'], 0xA1B2C3D4)
        self.assertEqual(evidence['response_events'][1]['rdata'], 0xA1B2C3D4)
        self.assertEqual(evidence['observed_events'][-1]['addr'], 0xFC)
        self.assertEqual(evidence['observed_events'][-1]['wdata'], 0xC0DEF00D)

        self.assertEqual((extra['status'], extra['stage']), ('directed_failed', 'directed'))
        self.assertTrue(extra['signature_found'])
        self.assertTrue(extra['smoke_only'])
        bad = extra['directed_validation']
        self.assertEqual(bad['status'], 'failed')
        self.assertEqual(bad['monitor_status'], 'pass')
        self.assertEqual(bad['oracle_status'], 'fail')
        self.assertEqual((bad['response_count'], bad['accepted_count'],
                          bad['completion_count']), (5, 5, 1))
        self.assertIn('index 3', bad['reason'])

    def test_strict_assertion_sentinel_fires_under_strict_mode_only(self) -> None:
        """The opt-in assertion sentinel executes under strict and is disabled in compatibility.

        WRAP-01/M1 focused runtime evidence: the directed fixture carries one
        test-gated immediate assertion under -DSTRICT_ASSERT_SENTINEL. On every
        positive edge while the FSM is in STORE after reset it requires an
        impossible core_addr (STORE always drives 0x20) and fails with
        $fatal(1, "STRICT_ASSERT_SENTINEL"). This runs that macro variant
        twice through the real validator in separate temporary build paths:

        * default compatibility keeps --no-assert, under which Verilator never
          evaluates the assertion, so the named directed plan/signature still
          passes exactly as the unmacroed fixture;
        * simulation_mode='strict' enables assertion evaluation, the sentinel
          fires at the first STORE edge, and the run ends in runtime_error
          carrying the sentinel text with no directed promotion.

        Both variants pass exactly five reviewable waivers, one per warning
        class this synthetic fixture/harness emits under -Wall once the
        built-in suppressions are removed (observed via a strict diagnostic
        run; no other class appears, so no broader waiver is used):
          -Wno-DECLFILENAME: filename/module mismatches for the rendered
            memory.sv (module Memory) and the bus adapters axi4_to_wishbone
            (axi4_to_wishbone_simple), axi4lite_to_wishbone
            (AXI4Lite_to_Wishbone) and ahblite_to_wishbone (ahb_to_wishbone);
          -Wno-GENUNNAMED: the unnamed generate block in internal/memory.sv;
          -Wno-WIDTHEXPAND: two lane-arithmetic width expansions inside the
            harness Memory instance in internal/memory.sv;
          -Wno-UNUSEDSIGNAL: fixture input core_data_in and unused addr_i bits
            in internal/memory.sv;
          -Wno-CASEINCOMPLETE: the fixture unique case omits MASKED_STORE
            unless TEST_MASKED_STORE is defined.
        -Wno-fatal, --no-assert and --bbox-unsup are never passed by the test.
        """
        fixture = fixture_path('directed_workload')
        sentinel_flags = [
            '-Wno-DECLFILENAME',
            '-Wno-GENUNNAMED',
            '-Wno-WIDTHEXPAND',
            '-Wno-UNUSEDSIGNAL',
            '-Wno-CASEINCOMPLETE',
            '-DSTRICT_ASSERT_SENTINEL',
        ]
        # Record the real validator commands without altering execution: the
        # pass-through spy wraps _run_capture so both runs still execute real
        # Verilator compilation and simulation; only the argv is observed,
        # because structured results expose the Verilator command only on the
        # compile-failure path.
        real_run_capture = hdl_process._run_capture
        verilator_commands = []

        def recording_run_capture(cmd, *args, **kwargs):
            if cmd and cmd[0] == 'verilator':
                verilator_commands.append(list(cmd))
            return real_run_capture(cmd, *args, **kwargs)

        with tempfile.TemporaryDirectory(prefix='wrapper-strict-sentinel-') as directory:
            build_root = Path(directory)
            with mock.patch.object(hdl_process, '_run_capture',
                                   side_effect=recording_run_capture):
                compat = validate_wrapper_simulation(
                    'strict_sentinel_compat', [], [], extra_flags=sentinel_flags,
                    wrapper_path=fixture, build_dir=build_root / 'compat',
                    simulation_cycles=40, directed_workload=WORKLOAD_ID,
                )
                strict = validate_wrapper_simulation(
                    'strict_sentinel_strict', [], [], extra_flags=sentinel_flags,
                    wrapper_path=fixture, build_dir=build_root / 'strict',
                    simulation_cycles=40, directed_workload=WORKLOAD_ID,
                    simulation_mode='strict',
                    strict_warning_waivers={
                        '-Wno-DECLFILENAME': 'rendered memory and adapter filenames differ from module names',
                        '-Wno-GENUNNAMED': 'selected memory generate block is unnamed',
                        '-Wno-WIDTHEXPAND': 'selected memory lane arithmetic expands width',
                        '-Wno-UNUSEDSIGNAL': 'fixture input and memory address bits are unused',
                        '-Wno-CASEINCOMPLETE': 'fixture MASKED_STORE is selected only by its opt-in macro',
                    },
                    strict_define_reviews={
                        '-DSTRICT_ASSERT_SENTINEL': 'enables only the selected fixture assertion sentinel',
                    },
                )

        # Command policy: the compatibility command retains --no-assert (which
        # disables the sentinel); the strict command omits it together with
        # --bbox-unsup and -Wno-fatal.
        self.assertEqual(len(verilator_commands), 2)
        compat_cmd, strict_cmd = verilator_commands
        self.assertIn('--no-assert', compat_cmd)
        for control in ('--no-assert', '--bbox-unsup', '-Wno-fatal'):
            self.assertNotIn(control, strict_cmd)

        # Compatibility: --no-assert disables the sentinel, so the named
        # directed plan/signature passes unchanged.
        self.assertEqual((compat['status'], compat['stage']), ('pass', 'directed'),
                         compat['reason'])
        self.assertTrue(compat['signature_found'])
        self.assertFalse(compat['smoke_only'])
        compat_evidence = compat['directed_validation']
        self.assertEqual(compat_evidence['status'], 'passed')
        self.assertEqual(compat_evidence['workload_id'], WORKLOAD_ID)
        self.assertEqual((compat_evidence['monitor_status'],
                          compat_evidence['oracle_status']), ('pass', 'pass'))
        self.assertEqual((compat_evidence['response_count'],
                          compat_evidence['accepted_count'],
                          compat_evidence['completion_count']), (4, 4, 1))
        self.assertEqual(compat_evidence['observed_events'][-1]['addr'], 0xFC)
        self.assertEqual(compat_evidence['observed_events'][-1]['wdata'], 0xC0DEF00D)

        # Strict: the assertion is evaluated, the sentinel fires during STORE,
        # and the simulation aborts with the sentinel text. Verilator 5.054
        # emits the $fatal report on stdout, which the runtime_error reason
        # carries (stderr is empty). The directed gate never runs because the
        # simulation exited nonzero, so nothing is promoted.
        self.assertEqual((strict['status'], strict['stage']),
                         ('runtime_error', 'runtime'), strict['reason'])
        self.assertIn('STRICT_ASSERT_SENTINEL', strict['reason'])
        self.assertIn('STRICT_ASSERT_SENTINEL', strict['stdout_tail'])
        self.assertEqual(strict['directed_validation']['status'], 'unknown')
        self.assertNotEqual(strict['status'], 'pass')
        self.assertFalse(strict['signature_found'])

    def test_delayed_harness_preserves_unselected_write_bytes(self) -> None:
        """Consecutive requests keep both selected and unselected lanes observable.

        The delayed harness runs under the explicitly named masked-delay
        directed profile: only when the full monitor/accepted-event/
        response/final-tohost gate passes does the result promote to a
        directed pass with smoke_only cleared. The same fixture with
        -DINJECT_EXTRA keeps the signature and monitor passing but breaks
        the exact plan, so the result stays smoke-only directed_failed.
        """
        with tempfile.TemporaryDirectory(prefix='wrapper-delayed-masked-') as directory:
            build_root = Path(directory)
            positive = validate_wrapper_simulation(
                'delayed_masked_store', [], [],
                extra_flags=['-DWRAPPER_MEMORY_ACK_DELAY_CYCLES=2', '-DTEST_MASKED_STORE'],
                wrapper_path=fixture_path('directed_workload'),
                build_dir=build_root / 'masked', simulation_cycles=46,
                directed_workload=MASKED_DELAY_WORKLOAD_ID, timeout=120,
            )
            # Negative run: the extra accepted write after the signature moves
            # tohost to cycle 46, so give the run enough cycles for the final
            # tohost edge.
            extra = validate_wrapper_simulation(
                'delayed_masked_store_extra', [], [],
                extra_flags=['-DWRAPPER_MEMORY_ACK_DELAY_CYCLES=2',
                             '-DTEST_MASKED_STORE', '-DINJECT_EXTRA'],
                wrapper_path=fixture_path('directed_workload'),
                build_dir=build_root / 'masked_extra', simulation_cycles=50,
                directed_workload=MASKED_DELAY_WORKLOAD_ID, timeout=120,
            )

        self.assertEqual((positive['status'], positive['stage']), ('pass', 'directed'),
                         positive['reason'])
        self.assertTrue(positive['signature_found'])
        self.assertFalse(positive['smoke_only'])
        evidence = positive['directed_validation']
        self.assertEqual(evidence['status'], 'passed')
        self.assertEqual(evidence['workload_id'], MASKED_DELAY_WORKLOAD_ID)
        self.assertEqual((evidence['monitor_status'], evidence['oracle_status']),
                         ('pass', 'pass'))
        self.assertEqual((evidence['response_count'], evidence['accepted_count'],
                          evidence['completion_count']), (5, 5, 1))
        self.assertEqual(evidence['observed_events'][2]['rdata'], 0x11B233D4)
        self.assertEqual(evidence['response_events'][2]['rdata'], 0x11B233D4)

        expected = [
            ExpectedEvent('core', True, 0x20, 0xF, 0xA1B2C3D4, 0, 16),
            ExpectedEvent('core', True, 0x20, 0xA, 0x11223344, 0, 22),
            ExpectedEvent('core', False, 0x20, 0xF, 0, 0x11B233D4, 28),
            ExpectedEvent('core', True, 0x3C, 0xF, 0x5, 0, 34),
            ExpectedEvent('core', True, 0xFC, 0xF, 0xC0DEF00D, 0, 40),
        ]
        stdout = positive['stdout_tail']
        accepted = compare(expected, stdout)
        self.assertEqual(accepted.status, 'pass', accepted.reason)
        response = monitor(stdout)
        self.assertEqual(response.status, 'pass', response.reason)
        self.assertEqual(response.port_counts, (('core', 5),))
        self.assertEqual(response.completions[2].rdata, 0x11B233D4)

        completion_cycles = {event.cycle for event in expected}
        active_edges = [
            (int(cycle), int(ack))
            for ack, cycle in re.findall(
                r'^WB_EDGE:core,1,1,1,([01]),.+,(\d+)$', stdout, re.MULTILINE,
            )
        ]
        self.assertEqual(active_edges, [
            (cycle, int(cycle in completion_cycles)) for cycle in range(12, 42, 2)
        ])

        # Negative run: signature still found and the monitor still passes,
        # but the extra accepted write diverges from the exact plan at index
        # 4, so no promotion is earned.
        self.assertEqual((extra['status'], extra['stage']), ('directed_failed', 'directed'),
                         extra['reason'])
        self.assertTrue(extra['signature_found'])
        self.assertTrue(extra['smoke_only'])
        bad = extra['directed_validation']
        self.assertEqual(bad['status'], 'failed')
        self.assertEqual(bad['workload_id'], MASKED_DELAY_WORKLOAD_ID)
        self.assertEqual(bad['monitor_status'], 'pass')
        self.assertEqual(bad['oracle_status'], 'fail')
        self.assertEqual((bad['response_count'], bad['accepted_count'],
                          bad['completion_count']), (6, 6, 1))
        self.assertIn('index 4', bad['reason'])


if __name__ == "__main__":
    unittest.main()
