"""Full synthetic SV/VHDL response sequence using a test-only GHDL bench."""

from __future__ import annotations

import re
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


FIXTURES = Path(__file__).resolve().parent / "fixtures"
VHDL_FIXTURE = FIXTURES / "vhdl_response_parity"
# Independent of the production directed workload plan and of either trace.
EXPECTED = [
    (True, 0x20, 0xA1B2C3D4, 0),
    (False, 0x20, 0, 0xA1B2C3D4),
    (True, 0x3C, 5, 0),
    (True, 0xFC, 0xC0DEF00D, 0),
]
ACCEPT = re.compile(r"VHDL_ACCEPT:([WR]),0x([0-9A-Fa-f]{8}),0x([0-9A-Fa-f]{8}),(\d+)")
RESPONSE = re.compile(r"VHDL_RESPONSE:([WR]),0x([0-9A-Fa-f]{8}),(\d+)")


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


def vhdl_events(stdout: str) -> list[tuple[bool, int, int, int, int]]:
    requests = [match.groups() for line in stdout.splitlines()
                if (match := ACCEPT.search(line))]
    responses = [match.groups() for line in stdout.splitlines()
                 if (match := RESPONSE.search(line))]
    if len(requests) != len(responses):
        raise AssertionError(f"VHDL request/response cardinality differs: {requests}, {responses}")
    events = []
    for request, response in zip(requests, responses):
        kind, addr, wdata, cycle = request
        response_kind, rdata, response_cycle = response
        if (kind, cycle) != (response_kind, response_cycle):
            raise AssertionError(f"VHDL ACK report pair differs: {request}, {response}")
        events.append((kind == "W", int(addr, 16), int(wdata, 16),
                       int(rdata, 16), int(cycle)))
    return events


def first_difference(events: list[tuple[bool, int, int, int, int]]) -> int | None:
    for index, expected in enumerate(EXPECTED):
        if index >= len(events) or events[index][:4] != expected:
            return index
    return len(EXPECTED) if len(events) != len(EXPECTED) else None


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
        sv_events = [(request["we"], request["addr"], request["wdata"],
                      response["rdata"], request["cycle"])
                     for request, response in zip(sv_requests, sv_responses)]
        self.assertIsNone(first_difference(sv_events), sv_events)
        self.assertEqual([event[4] for event in sv_events], [12, 14, 16, 18])

        good = vhdl_events(good_stdout)
        bad = vhdl_events(bad_stdout)
        for stdout, events in ((good_stdout, good), (bad_stdout, bad)):
            self.assertIn("TOHOST_TB_DONE:4,1,1", stdout)
            self.assertEqual(len(events), 4, events)
            self.assertEqual([event[4] for event in events], [2, 3, 4, 5])
            self.assertEqual(sum(event[0] and event[1] == 0x3C and event[2] == 5
                                 for event in events), 1)
            self.assertEqual(sum(event[0] and event[1] == 0xFC
                                 and event[2] == 0xC0DEF00D for event in events), 1)
            self.assertEqual(events[-1][:4], EXPECTED[-1])
        self.assertIsNone(first_difference(good), good)
        self.assertEqual(first_difference(bad), 1, bad)
        self.assertEqual(bad[0][:4], EXPECTED[0])
        self.assertEqual(bad[1][:4], (False, 0x24, 0, 0))
        self.assertEqual(bad[2][:4], EXPECTED[2])
        self.assertEqual(bad[3][:4], EXPECTED[3])


if __name__ == "__main__":
    unittest.main()
