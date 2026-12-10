"""Bounded synthetic classic SV/VHDL response evidence from real simulators."""

from __future__ import annotations

import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.directed_workload import WORKLOAD_ID  # noqa: E402
from core.hdl_process import validate_wrapper_simulation  # noqa: E402


FIXTURES = Path(__file__).resolve().parent / "fixtures"
EXPECTED = [
    (True, 0x20, 0xA1B2C3D4, 0),
    (False, 0x20, 0, 0xA1B2C3D4),
]
ACCEPT = re.compile(r"VHDL_ACCEPT:([WR]),0x([0-9A-Fa-f]{8}),0x([0-9A-Fa-f]{8}),(\d+)")
RESPONSE = re.compile(r"VHDL_RESPONSE:([WR]),0x([0-9A-Fa-f]{8}),(\d+)")


def vhdl_events(stdout: str) -> list[tuple[bool, int, int, int, int]]:
    """Pair edge reports, retaining the memory port value sampled on ACK."""
    requests = [ACCEPT.search(line).groups() for line in stdout.splitlines()
                if ACCEPT.search(line)]
    responses = [RESPONSE.search(line).groups() for line in stdout.splitlines()
                 if RESPONSE.search(line)]
    if len(requests) != len(responses):
        raise AssertionError(f"unpaired VHDL ACK records: {requests!r}, {responses!r}")
    events = []
    for request, response in zip(requests, responses):
        kind, addr, wdata, cycle = request
        response_kind, rdata, response_cycle = response
        if (kind, cycle) != (response_kind, response_cycle):
            raise AssertionError(f"mismatched VHDL ACK pair: {request!r}, {response!r}")
        events.append((kind == "W", int(addr, 16), int(wdata, 16),
                       int(rdata, 16), int(cycle)))
    if any(later[4] <= earlier[4] for earlier, later in zip(events, events[1:])):
        raise AssertionError(f"unordered VHDL ACK cycles: {events!r}")
    return events


def first_difference(events: list[tuple[bool, int, int, int, int]]) -> int | None:
    """The same independent prefix oracle is applied to positive and mutant."""
    for index, expected in enumerate(EXPECTED):
        if index >= len(events) or events[index][:4] != expected:
            return index
    return len(EXPECTED) if len(events) != len(EXPECTED) else None


class VhdlResponseParityTest(unittest.TestCase):
    def test_classic_prefix_and_load_address_mutant(self) -> None:
        with tempfile.TemporaryDirectory(prefix="wrapper-vhdl-parity-") as directory:
            root = Path(directory)
            sv = validate_wrapper_simulation(
                "parity_sv", [], [],
                wrapper_path=FIXTURES / "directed_workload" / "processorci_top.sv",
                build_dir=root / "sv", simulation_cycles=40,
                directed_workload=WORKLOAD_ID, timeout=120,
            )
            vhdl = validate_wrapper_simulation(
                "parity_vhdl", [], [], is_vhdl=True,
                wrapper_path=FIXTURES / "vhdl_response_parity" / "processorci_top.vhd",
                build_dir=root / "vhdl", simulation_cycles=40, timeout=120,
                directed_workload=WORKLOAD_ID,
            )
            mutant = validate_wrapper_simulation(
                "parity_vhdl_mutant", [], [], is_vhdl=True,
                wrapper_path=FIXTURES / "vhdl_response_parity" / "processorci_top.vhd",
                build_dir=root / "vhdl_mutant", simulation_cycles=40,
                vhdl_generics={"BAD_LOAD_ADDRESS": True}, timeout=120,
                directed_workload=WORKLOAD_ID,
            )

        self.assertEqual((sv["status"], sv["stage"]), ("pass", "directed"), sv["reason"])
        self.assertFalse(sv["smoke_only"])
        sv_evidence = sv["directed_validation"]
        self.assertEqual(sv_evidence["status"], "passed")
        self.assertEqual((sv_evidence["monitor_status"], sv_evidence["oracle_status"]),
                         ("pass", "pass"))
        sv_events = sv_evidence["observed_events"]
        sv_responses = sv_evidence["response_events"]
        self.assertEqual(len(sv_events), 4)
        self.assertEqual(len(sv_responses), 4)
        sv_prefix = [(event["we"], event["addr"], event["wdata"],
                      response["rdata"], event["cycle"])
                     for event, response in zip(sv_events[:2], sv_responses[:2])]
        self.assertIsNone(first_difference(sv_prefix), sv_prefix)
        self.assertEqual([event[4] for event in sv_prefix], [12, 14])
        self.assertEqual((sv_events[2]["we"], sv_events[2]["addr"],
                          sv_events[2]["wdata"]), (True, 0x3C, 5))

        for result in (vhdl, mutant):
            self.assertEqual((result["status"], result["stage"]),
                             ("pass", "signature"), result["reason"])
            self.assertTrue(result["signature_found"])
            self.assertTrue(result["smoke_only"])
            self.assertEqual(result["directed_validation"]["status"], "unsupported")
            self.assertIn("Expected output reached", result["stdout_tail"])

        good_events = vhdl_events(vhdl["stdout_tail"])
        bad_events = vhdl_events(mutant["stdout_tail"])
        self.assertIsNone(first_difference(good_events), good_events)
        self.assertEqual(first_difference(bad_events), 1, bad_events)
        self.assertEqual(bad_events[0][:4], EXPECTED[0])
        self.assertEqual(bad_events[1][:4], (False, 0x24, 0, 0))
        self.assertEqual([event[4] for event in good_events],
                         [event[4] for event in bad_events])
        self.assertEqual([event[4] for event in good_events], [2, 3])


if __name__ == "__main__":
    unittest.main()
