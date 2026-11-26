from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from core.transaction_oracle import ExpectedEvent, compare

REPO_ROOT = Path(__file__).resolve().parents[1]
INTERNAL_DIR = REPO_ROOT / 'internal'
FIXTURE_DIR = REPO_ROOT / 'tests' / 'fixtures' / 'accepted_bus_trace'


def _accepted_event_expected(port, we, addr, sel, wdata, rdata, cycle):
    return ExpectedEvent(port=port, we=we, addr=addr, sel=sel,
                         wdata=wdata, rdata=rdata, cycle=cycle)


def _bus_line(we, addr, wdata, rdata, sel, cycle):
    kind = 'W' if we else 'R'
    return f'BUS:{kind},0x{addr:08X},0x{wdata:08X},0x{rdata:08X},{cycle}'


def _accepted_event_line(port, we, addr, sel, wdata, rdata, cycle):
    kind = 'W' if we else 'R'
    return f'ACCEPTED_EVENT:{port},{kind},0x{addr:08X},0x{sel:X},0x{wdata:08X},0x{rdata:08X},{cycle}'


def _parse_bus_events(stdout):
    """Return list of (we, addr, wdata, rdata, cycle) tuples from legacy BUS lines.

    The legacy BUS line is the 5-field format
    ``BUS:<W|R>,0x<addr>,0x<wdata>,0x<rdata>,<cycle>`` (byte-for-byte
    original, no SEL) consumed by the legacy parser.
    """
    events = []
    for line in stdout.splitlines():
        m = re.match(
            r'BUS:([WR]),0x([0-9A-Fa-f]+),0x([0-9A-Fa-f]+),0x([0-9A-Fa-f]+),(\d+)$',
            line,
        )
        if m:
            events.append((
                m.group(1) == 'W',
                int(m.group(2), 16),
                int(m.group(3), 16),
                int(m.group(4), 16),
                int(m.group(5)),
            ))
    return events


def _parse_accepted_events(stdout):
    """Return list of (port, we, addr, sel, wdata, rdata, cycle) tuples from
    ACCEPTED_EVENT lines.

    The accepted-event record is the clearly named, separate trace line
    ``ACCEPTED_EVENT:<port>,<W|R>,0x<addr>,0x<sel>,0x<wdata>,0x<rdata>,<cycle>``,
    sampled on the active posedge using pre-edge cyc/stb/ack. The ``port``
    identity disambiguates split port selection (ENABLE_SECOND_MEMORY). Trace
    evidence only: no behavioral qualification or completion claim.
    """
    events = []
    for line in stdout.splitlines():
        m = re.match(
            r'ACCEPTED_EVENT:(core|data_mem),([WR]),0x([0-9A-Fa-f]+),0x([0-9A-Fa-f]+),0x([0-9A-Fa-f]+),0x([0-9A-Fa-f]+),(\d+)$',
            line,
        )
        if m:
            events.append((
                m.group(1),
                m.group(2) == 'W',
                int(m.group(3), 16),
                int(m.group(4), 16),
                int(m.group(5), 16),
                int(m.group(6), 16),
                int(m.group(7)),
            ))
    return events


def _compile_and_run(processor_top_sv, memory_sv, sim_cycles=200):
    """Compile verification_top.sv + soc_main.cpp + the given processor +
    memory directly with Verilator, run the simulation, return stdout."""
    with tempfile.TemporaryDirectory(prefix='accepted-bus-trace-') as td:
        root = Path(td)

        # Copy the harness files.
        shutil.copy(INTERNAL_DIR / 'verification_top.sv', root / 'verification_top.sv')
        shutil.copy(INTERNAL_DIR / 'soc_main.cpp', root / 'soc_main.cpp')

        # Point verification_top at a local memory.hex (required include path).
        (root / 'memory.hex').write_text('00000000\n', encoding='utf-8')
        verification_top_text = (root / 'verification_top.sv').read_text(encoding='utf-8')
        verification_top_text = verification_top_text.replace(
            '"processor_ci_connector/internal/memory.hex"',
            '"memory.hex"',
        )
        (root / 'verification_top.sv').write_text(verification_top_text, encoding='utf-8')

        # Write the synthetic fixture and memory.
        (root / 'processorci_top.sv').write_text(processor_top_sv, encoding='utf-8')
        (root / 'memory.sv').write_text(memory_sv, encoding='utf-8')

        build_dir = root / 'obj_dir'
        build_dir.mkdir(parents=True, exist_ok=True)

        verilator_cmd = [
            'verilator',
            '--cc', '--exe', '--build', '--trace',
            '--no-assert', '--timing', '--bbox-unsup',
            '-Wno-fatal', '-DSIMULATION', '-DSYNTHESIS', '-DSYNTH',
            '-Wall',
            '-Wno-PROCASSWIRE', '-Wno-UNOPTFLAT',
            '-Wno-IMPLICIT', '-Wno-TIMESCALEMOD', '-Wno-UNUSED',
            '-Wno-EOFNEWLINE', '-Wno-DECLFILENAME', '-Wno-DEFOVERRIDE',
            '-Wno-PINCONNECTEMPTY', '-Wno-PINMISSING', '-Wno-WIDTHEXPAND',
            '-Wno-IMPLICITSTATIC', '-Wno-MODDUP', '-Wno-style',
            '-Wno-BLKANDNBLK', '-Wno-SYMRSVDWORD', '-Wno-STMTDLY',
            '--top-module', 'verification_top',
            '--Mdir', str(build_dir),
            'soc_main.cpp',
            'verification_top.sv',
            'processorci_top.sv',
            'memory.sv',
            '-CFLAGS', '-std=c++17',
        ]
        compile_proc = subprocess.run(
            verilator_cmd, cwd=root, capture_output=True, text=True
        )
        if compile_proc.returncode != 0:
            raise AssertionError(
                'Verilator compilation failed:\n'
                f'STDOUT:\n{compile_proc.stdout}\n'
                f'STDERR:\n{compile_proc.stderr}'
            )

        sim_exe = build_dir / 'Vverification_top'
        run_proc = subprocess.run(
            [str(sim_exe)], cwd=root, capture_output=True, text=True,
            timeout=60,
        )
        return run_proc.stdout


class AcceptedBusTraceTests(unittest.TestCase):
    """Real Verilator synthetic fixture tests for accepted bus trace.

    These tests exercise the ack-gated bus trace emission in soc_main.cpp:
      * one BUS event per accepted request (cyc && stb && ack on posedge),
      * no BUS event for cyc && stb without ack.

    They are trace-level evidence only, not protocol validation.
    """

    # Minimal standard memory that asserts ack combinatorially (ack = cyc && stb).
    _STANDARD_MEMORY_SV = '''
module Memory #(
    parameter MEMORY_FILE = "",
    parameter MEMORY_SIZE = 4096,
    parameter DATA_WIDTH = 32
)(
    input  logic        clk,
    input  logic        cyc_i,
    input  logic        stb_i,
    input  logic        we_i,
    input  logic [3:0]  sel_i,
    input  logic [31:0] addr_i,
    input  logic [DATA_WIDTH-1:0] data_i,
    output logic [DATA_WIDTH-1:0] data_o,
    output logic        ack_o
);
    assign data_o = '0;
    assign ack_o = cyc_i && stb_i;
endmodule
'''

    # ------------------------------------------------------------------
    # One event per accepted request (cyc && stb && ack).
    # ------------------------------------------------------------------
    def test_one_event_per_accepted_request(self):
        """A single accepted write produces exactly one BUS event."""
        stdout = _compile_and_run(
            (FIXTURE_DIR / 'processorci_top_accept.sv').read_text(encoding='utf-8'),
            self._STANDARD_MEMORY_SV,
            sim_cycles=200,
        )

        events = _parse_bus_events(stdout)
        self.assertEqual(len(events), 1, f'expected exactly 1 BUS event, got {len(events)}: {events}')

        we, addr, wdata, rdata, cycle = events[0]
        self.assertTrue(we)
        self.assertEqual(addr, 0x0000_003C)
        self.assertEqual(wdata, 0x0000_0005)
        self.assertGreaterEqual(cycle, 0)

        # The separate ACCEPTED_EVENT record must also be emitted once, with
        # port identity, WE, addr, SEL, write/read data, and cycle.
        accepted = _parse_accepted_events(stdout)
        self.assertEqual(len(accepted), 1, f'expected exactly 1 ACCEPTED_EVENT, got {len(accepted)}: {accepted}')
        port, we2, addr2, sel, wdata2, rdata2, cycle2 = accepted[0]
        self.assertIn(port, ('core', 'data_mem'))
        self.assertTrue(we2)
        self.assertEqual(addr2, 0x0000_003C)
        self.assertEqual(sel, 0xF)
        self.assertEqual(wdata2, 0x0000_0005)
        self.assertEqual(cycle2, cycle)
        plan = [_accepted_event_expected('core', True, 0x3C, 0xF, 0x5, 0, 12)]
        result = compare(plan, stdout)
        self.assertEqual(result.status, 'pass', result.reason)

        # Legacy signature line and END_OF_SIM must still be present.
        self.assertIn('0x0000003C,0x00000005,', stdout)
        self.assertRegex(stdout, r'END_OF_SIM,\d+')

    # ------------------------------------------------------------------
    # No event for cyc && stb without ack.
    # ------------------------------------------------------------------
    def test_no_event_without_ack(self):
        """Driving cyc && stb while ack stays low yields no BUS events."""
        processor_top = (FIXTURE_DIR / 'processorci_top_noack.sv').read_text(encoding='utf-8')
        memory_noack = (FIXTURE_DIR / 'memory_noack.sv').read_text(encoding='utf-8')

        stdout = _compile_and_run(processor_top, memory_noack, sim_cycles=200)

        events = _parse_bus_events(stdout)
        self.assertEqual(len(events), 0, f'expected 0 BUS events without ack, got {len(events)}: {events}')

        # No ACCEPTED_EVENT either, since nothing was accepted.
        accepted = _parse_accepted_events(stdout)
        self.assertEqual(len(accepted), 0, f'expected 0 ACCEPTED_EVENTs without ack, got {len(accepted)}: {accepted}')
        result = compare([], stdout)
        self.assertEqual(result.status, 'pass', result.reason)

        # END_OF_SIM must still be emitted (sim ran to completion).
        self.assertRegex(stdout, r'END_OF_SIM,\d+')

    # ------------------------------------------------------------------
    # Delayed ACK: one event at the accepting posedge, none while ack low.
    # ------------------------------------------------------------------
    def test_one_event_with_delayed_ack(self):
        """A request held until ack arrives yields exactly one BUS event at the
        accepting posedge (post-edge sampling would miss it because the FSM
        leaves WRITE on that same edge)."""
        processor_top = (FIXTURE_DIR / 'processorci_top_delayedack.sv').read_text(encoding='utf-8')
        memory = (FIXTURE_DIR / 'memory_delayedack.sv').read_text(encoding='utf-8')

        stdout = _compile_and_run(processor_top, memory, sim_cycles=200)

        events = _parse_bus_events(stdout)
        self.assertEqual(len(events), 1, f'expected exactly 1 BUS event, got {len(events)}: {events}')

        we, addr, wdata, rdata, cycle = events[0]
        self.assertTrue(we)
        self.assertEqual(addr, 0x0000_0040)
        self.assertEqual(wdata, 0x0000_0007)
        self.assertGreaterEqual(cycle, 0)

        # The separate ACCEPTED_EVENT record must also be emitted once.
        accepted = _parse_accepted_events(stdout)
        self.assertEqual(len(accepted), 1, f'expected exactly 1 ACCEPTED_EVENT, got {len(accepted)}: {accepted}')
        port, we2, addr2, sel, wdata2, rdata2, cycle2 = accepted[0]
        self.assertIn(port, ('core', 'data_mem'))
        self.assertTrue(we2)
        self.assertEqual(addr2, 0x0000_0040)
        self.assertEqual(sel, 0xF)
        self.assertEqual(wdata2, 0x0000_0007)
        self.assertEqual(cycle2, cycle)
        plan = [_accepted_event_expected('core', True, 0x40, 0xF, 0x7, 0, 16)]
        result = compare(plan, stdout)
        self.assertEqual(result.status, 'pass', result.reason)

        self.assertIn('0x00000040,0x00000007,', stdout)
        self.assertRegex(stdout, r'END_OF_SIM,\d+')

    # ------------------------------------------------------------------
    # Back-to-back writes: one event per accepted request across a state switch.
    # ------------------------------------------------------------------
    def test_back_to_back_accepted_requests(self):
        """Two consecutive accepted writes produce exactly two BUS events with
        distinct addresses/SELs, catching the next-state switch at the
        accepting posedge."""
        stdout = _compile_and_run(
            (FIXTURE_DIR / 'processorci_top_backtoback.sv').read_text(encoding='utf-8'),
            self._STANDARD_MEMORY_SV,
            sim_cycles=200,
        )

        events = _parse_bus_events(stdout)
        self.assertEqual(len(events), 2, f'expected exactly 2 BUS events, got {len(events)}: {events}')

        we1, addr1, wdata1, rdata1, cycle1 = events[0]
        self.assertTrue(we1)
        self.assertEqual(addr1, 0x0000_003C)
        self.assertEqual(wdata1, 0x0000_0005)

        we2, addr2, wdata2, rdata2, cycle2 = events[1]
        self.assertTrue(we2)
        self.assertEqual(addr2, 0x0000_0044)
        self.assertEqual(wdata2, 0x0000_0009)

        self.assertLess(cycle1, cycle2, 'second accepted request must occur at a later cycle')

        # The separate ACCEPTED_EVENT record must also be emitted once per
        # accepted request, capturing port identity, WE, addr, SEL, write/read
        # data, and cycle for each.
        accepted = _parse_accepted_events(stdout)
        self.assertEqual(len(accepted), 2, f'expected exactly 2 ACCEPTED_EVENTs, got {len(accepted)}: {accepted}')
        (p1, w1, a1, s1, wd1, rd1, c1), (p2, w2, a2, s2, wd2, rd2, c2) = accepted
        self.assertIn(p1, ('core', 'data_mem'))
        self.assertIn(p2, ('core', 'data_mem'))
        self.assertTrue(w1)
        self.assertEqual(a1, 0x0000_003C)
        self.assertEqual(s1, 0xF)
        self.assertEqual(wd1, 0x0000_0005)
        self.assertEqual(c1, cycle1)
        self.assertTrue(w2)
        self.assertEqual(a2, 0x0000_0044)
        self.assertEqual(s2, 0x3)
        self.assertEqual(wd2, 0x0000_0009)
        self.assertEqual(c2, cycle2)
        self.assertLess(c1, c2, 'second accepted event must occur at a later cycle')
        plan = [
            _accepted_event_expected('core', True, 0x3C, 0xF, 0x5, 0, 12),
            _accepted_event_expected('core', True, 0x44, 0x3, 0x9, 0, 14),
        ]
        result = compare(plan, stdout)
        self.assertEqual(result.status, 'pass', result.reason)

        self.assertIn('0x0000003C,0x00000005,', stdout)
        self.assertIn('0x00000044,0x00000009,', stdout)
        self.assertRegex(stdout, r'END_OF_SIM,\d+')


if __name__ == '__main__':
    unittest.main()
