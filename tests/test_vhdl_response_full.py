"""Full synthetic SV/VHDL response sequence using a test-only GHDL bench.

The GHDL side is validated through the reusable test-only ACK report oracle
(``core.vhdl_response_oracle``); this module keeps the same real-tool fixture
runs and the same positive/negative assertions as before. No production
``hdl_process`` call site consumes this oracle, and nothing here promotes
VHDL directed validation or closes P1-D/M1.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import INTERNAL_DIR  # noqa: E402
from core.directed_workload import WORKLOAD_ID  # noqa: E402
from core.hdl_process import (  # noqa: E402
    _render_vhdl_verification_top, validate_wrapper_simulation,
)
from core.vhdl_response_oracle import (  # noqa: E402
    RESULT_FAIL, RESULT_PASS, VhdlAckEvent, VhdlAckParse, compare_vhdl_ack,
    parse_vhdl_ack_events,
)


FIXTURES = Path(__file__).resolve().parent / "fixtures"
VHDL_FIXTURE = FIXTURES / "vhdl_response_parity"
# Independent of the production directed workload plan and of either trace.
# Cycles in the plan are placeholders only: SV and VHDL ACK timing differs,
# so the comparator never compares cycles against the plan.
EXPECTED = [
    VhdlAckEvent(True, 0x20, 0xA1B2C3D4, 0, 0),
    VhdlAckEvent(False, 0x20, 0, 0xA1B2C3D4, 0),
    VhdlAckEvent(True, 0x3C, 5, 0, 0),
    VhdlAckEvent(True, 0xFC, 0xC0DEF00D, 0, 0),
]


def run_full_vhdl(build: Path, *, bad_load: bool) -> str:
    """Compile the repository Memory and rendered top with the private bench."""
    build.mkdir()
    top = _render_vhdl_verification_top(False).replace(
        '"/eda/processor_ci_connector/internal/memory.hex"',
        f'"{(Path(INTERNAL_DIR) / "memory.hex").resolve()}"',
    )
    if bad_load:
        top = top.replace(
            "  ptop : entity work.processorci_top\n    port map (",
            "  ptop : entity work.processorci_top\n"
            "    generic map (BAD_LOAD_ADDRESS => true)\n    port map (",
            1,
        )
    (build / "verification_top.vhd").write_text(top, encoding="utf-8")
    files = [VHDL_FIXTURE / "processorci_top.vhd",
             Path(INTERNAL_DIR) / "memory.vhd",
             build / "verification_top.vhd",
             VHDL_FIXTURE / "verification_tb_tohost.vhd"]
    for args in (
        ["-a", "--std=08", *(str(path) for path in files)],
        ["-e", "--std=08", "verification_tb_tohost"],
        ["-r", "--std=08", "verification_tb_tohost"],
    ):
        result = subprocess.run(["ghdl", *args], cwd=build, capture_output=True,
                                text=True, timeout=120, check=False)
        if result.returncode:
            raise AssertionError(f"GHDL {args[0]} failed:\n{result.stdout}\n{result.stderr}")
    return result.stdout


def plan_fields(event: VhdlAckEvent) -> tuple:
    """The fields the expected plan compares; cycle is timing, not plan."""
    return (event.we, event.addr, event.wdata, event.rdata)


class VhdlResponseFullTest(unittest.TestCase):
    def test_classic_full_sequence_and_load_address_mutant(self) -> None:
        with tempfile.TemporaryDirectory(prefix="wrapper-vhdl-full-") as directory:
            build = Path(directory)
            sv = validate_wrapper_simulation(
                "full_sv", [], [],
                wrapper_path=FIXTURES / "directed_workload" / "processorci_top.sv",
                build_dir=build / "sv", simulation_cycles=40,
                directed_workload=WORKLOAD_ID, timeout=120,
            )
            good_stdout = run_full_vhdl(build / "vhdl", bad_load=False)
            bad_stdout = run_full_vhdl(build / "vhdl_mutant", bad_load=True)

        self.assertEqual((sv["status"], sv["stage"]), ("pass", "directed"), sv)
        directed = sv["directed_validation"]
        self.assertEqual(directed["status"], "passed", directed)
        sv_requests = directed["observed_events"]
        sv_responses = directed["response_events"]
        self.assertEqual((len(sv_requests), len(sv_responses)), (4, 4))
        sv_events = [VhdlAckEvent(request["we"], request["addr"], request["wdata"],
                                  response["rdata"], request["cycle"])
                     for request, response in zip(sv_requests, sv_responses)]
        sv_result = compare_vhdl_ack(
            EXPECTED, VhdlAckParse(events=tuple(sv_events)),
        )
        self.assertEqual(sv_result.status, RESULT_PASS, sv_result)
        self.assertIsNone(sv_result.first_mismatch, sv_result)
        self.assertEqual([event.cycle for event in sv_events], [12, 14, 16, 18])

        good = parse_vhdl_ack_events(good_stdout)
        bad = parse_vhdl_ack_events(bad_stdout)
        self.assertIsNone(good.issue, good.issue)
        self.assertIsNone(bad.issue, bad.issue)
        for stdout, events in ((good_stdout, good.events), (bad_stdout, bad.events)):
            self.assertIn("TOHOST_TB_DONE:4,1,1", stdout)
            self.assertEqual(len(events), 4, events)
            self.assertEqual([event.cycle for event in events], [2, 3, 4, 5])
            self.assertEqual(sum(event.we and event.addr == 0x3C and event.wdata == 5
                                 for event in events), 1)
            self.assertEqual(sum(event.we and event.addr == 0xFC
                                 and event.wdata == 0xC0DEF00D for event in events), 1)
            self.assertEqual(plan_fields(events[-1]), plan_fields(EXPECTED[-1]))
        good_result = compare_vhdl_ack(EXPECTED, good)
        bad_result = compare_vhdl_ack(EXPECTED, bad)
        self.assertEqual(good_result.status, RESULT_PASS, good_result)
        self.assertIsNone(good_result.first_mismatch, good_result)
        self.assertEqual(bad_result.status, RESULT_FAIL, bad_result)
        self.assertEqual(bad_result.first_mismatch, 1, bad_result)
        self.assertEqual(plan_fields(bad.events[0]), plan_fields(EXPECTED[0]))
        self.assertEqual(plan_fields(bad.events[1]), (False, 0x24, 0, 0))
        self.assertEqual(plan_fields(bad.events[2]), plan_fields(EXPECTED[2]))
        self.assertEqual(plan_fields(bad.events[3]), plan_fields(EXPECTED[3]))


if __name__ == "__main__":
    unittest.main()
