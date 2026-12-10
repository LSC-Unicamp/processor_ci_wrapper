from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from core.transaction_oracle import ExpectedEvent, compare
from core.wishbone_response_monitor import monitor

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


def _parse_wb_edge_lines(stdout):
    """Return list of WB_EDGE records as dicts with keys port, rst_n, cyc,
    stb, ack, we, addr, sel, wdata, rdata, cycle.

    The record is emitted only when TRACE_WB_EDGES is set, once per selected
    port rising edge (including idle), using the stable pre-edge bus state:

        WB_EDGE:<port>,<rst_n>,<cyc>,<stb>,<ack>,<we>,0x<addr>,0x<sel>,
        0x<wdata>,0x<rdata>,<cycle>

    Control fields are decimal 0/1; address and data are fixed-width
    eight-digit uppercase hex; SEL is uppercase hex; cycle is the simulator
    loop index. Trace evidence only: no behavioral qualification claim.
    """
    events = []
    for line in stdout.splitlines():
        m = re.match(
            r'WB_EDGE:(core|data_mem),([01]),([01]),([01]),([01]),([01]),'
            r'0x([0-9A-Fa-f]+),0x([0-9A-Fa-f]+),0x([0-9A-Fa-f]+),'
            r'0x([0-9A-Fa-f]+),(\d+)$',
            line,
        )
        if m:
            events.append(
                {
                    'port': m.group(1),
                    'rst_n': int(m.group(2)),
                    'cyc': int(m.group(3)),
                    'stb': int(m.group(4)),
                    'ack': int(m.group(5)),
                    'we': int(m.group(6)),
                    'addr': int(m.group(7), 16),
                    'sel': int(m.group(8), 16),
                    'wdata': int(m.group(9), 16),
                    'rdata': int(m.group(10), 16),
                    'cycle': int(m.group(11)),
                }
            )
    return events


def _compile_and_run(
    processor_top_sv,
    memory_sv,
    sim_cycles=200,
    trace_wb_edges=False,
    second_memory=False,
    reset_at_cycle=None,
    reset_rising_edges=0,
    memory_ack_delay_cycles=None,
    extra_hdl_flags=(),
):
    """Compile verification_top.sv + soc_main.cpp + the given processor +
    memory directly with Verilator, run the simulation, return stdout.

    When ``trace_wb_edges`` is true, a copied process environment with
    ``TRACE_WB_EDGES=1`` is passed to the simulation executable only; compiler
    flags and fixture RTL are unchanged. When false, the existing invocation
    is preserved.

    When ``reset_at_cycle`` is not None, a copied process environment is passed
    to the simulation executable with ``TEST_RESET_AT_CYCLE`` and
    ``TEST_RESET_RISING_EDGES`` set to the supplied integers as strings,
    directing soc_main.cpp to assert/release reset around the given cycle.
    This is combined with ``trace_wb_edges`` handling; when neither trace nor
    reset is requested, the existing invocation (env=None) is preserved.

    When ``second_memory`` is true, the Verilator HDL flag
    ``-DENABLE_SECOND_MEMORY`` is added right before ``-CFLAGS`` so the harness
    elaborates the split data_mem port; when false the command is unchanged.

    A supplied ``memory_ack_delay_cycles`` value sets the internal Memory
    parameter on the harness instances through a Verilator HDL define.
    """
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
        ]
        if second_memory:
            verilator_cmd.append('-DENABLE_SECOND_MEMORY')
        if memory_ack_delay_cycles is not None:
            verilator_cmd.append(
                f'-DWRAPPER_MEMORY_ACK_DELAY_CYCLES={memory_ack_delay_cycles}'
            )
        verilator_cmd.extend([*extra_hdl_flags, '-CFLAGS', '-std=c++17'])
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
        env = None
        if trace_wb_edges or reset_at_cycle is not None:
            env = os.environ.copy()
            if trace_wb_edges:
                env['TRACE_WB_EDGES'] = '1'
            if reset_at_cycle is not None:
                env['TEST_RESET_AT_CYCLE'] = str(int(reset_at_cycle))
                env['TEST_RESET_RISING_EDGES'] = str(int(reset_rising_edges))
        run_proc = subprocess.run(
            [str(sim_exe)], cwd=root, capture_output=True, text=True,
            timeout=60,
            env=env,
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
            trace_wb_edges=True,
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

        response = monitor(stdout)
        self.assertEqual(response.status, 'pass', response.reason)
        self.assertEqual(response.port_counts, (('core', 1),))
        self.assertEqual(len(response.completions), 1)
        self.assertEqual(
            (response.completions[0].port, response.completions[0].cycle),
            ('core', 12),
        )

        # Opt-in WB_EDGE pre-edge evidence: at the accepted-event cycle exactly
        # one edge record captures cyc=stb=ack=we=1 for address 0x3C, sel 0xF,
        # wdata 5, using the stable pre-edge state.
        wb_edges = _parse_wb_edge_lines(stdout)
        accepted_cycle = accepted[0][6]
        at_accepted = [
            e for e in wb_edges
            if e['cycle'] == accepted_cycle
            and e['cyc'] == 1 and e['stb'] == 1 and e['ack'] == 1 and e['we'] == 1
            and e['addr'] == 0x0000_003C
            and e['sel'] == 0xF
            and e['wdata'] == 0x0000_0005
        ]
        self.assertEqual(
            len(at_accepted), 1,
            f'expected exactly 1 WB_EDGE at accepted cycle {accepted_cycle}, '
            f'got {len(at_accepted)}: {wb_edges}',
        )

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

        stdout = _compile_and_run(processor_top, memory_noack, sim_cycles=200, trace_wb_edges=True)

        events = _parse_bus_events(stdout)
        self.assertEqual(len(events), 0, f'expected 0 BUS events without ack, got {len(events)}: {events}')

        # No ACCEPTED_EVENT either, since nothing was accepted.
        accepted = _parse_accepted_events(stdout)
        self.assertEqual(len(accepted), 0, f'expected 0 ACCEPTED_EVENTs without ack, got {len(accepted)}: {accepted}')
        result = compare([], stdout)
        self.assertEqual(result.status, 'pass', result.reason)

        response = monitor(stdout)
        self.assertEqual(response.status, 'fail', response.reason)
        self.assertEqual(response.port, 'core')
        self.assertEqual(response.field, 'cyc')
        self.assertEqual(response.completions, ())
        self.assertIn('stalled request changed cyc', response.reason)

        # WB_EDGE pre-edge evidence: active request edges (cyc && stb) exist
        # while ack is never asserted, so none of them carries ack=1.
        wb_edges = _parse_wb_edge_lines(stdout)
        active = [e for e in wb_edges if e['cyc'] == 1 and e['stb'] == 1]
        self.assertGreater(
            len(active), 0, 'expected active request edges without ack'
        )
        self.assertTrue(
            all(e['ack'] == 0 for e in active),
            f'all active edges must have ack=0: {active}',
        )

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

        stdout = _compile_and_run(processor_top, memory, sim_cycles=200, trace_wb_edges=True)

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

        response = monitor(stdout)
        self.assertEqual(response.status, 'pass', response.reason)
        self.assertEqual(response.port_counts, (('core', 1),))
        self.assertEqual(len(response.completions), 1)
        self.assertEqual(
            (response.completions[0].port, response.completions[0].cycle),
            ('core', 16),
        )

        # WB_EDGE pre-edge evidence: active pre-ACK request edges exist, carry
        # stable we/addr/sel/wdata across the accepting edge, and only the
        # accepting edge has ack=1.
        wb_edges = _parse_wb_edge_lines(stdout)
        accepted_cycle = accepted[0][6]
        active = [e for e in wb_edges if e['cyc'] == 1 and e['stb'] == 1]
        self.assertGreater(len(active), 0, 'expected active pre-ACK request edges')
        pre_ack = [e for e in active if e['cycle'] < accepted_cycle]
        self.assertGreater(
            len(pre_ack), 0,
            f'expected active edges before accepting cycle {accepted_cycle}',
        )
        for e in pre_ack:
            self.assertEqual(e['we'], 1, f'pre-ACK edge must keep we=1: {e}')
            self.assertEqual(e['addr'], 0x0000_0040, f'pre-ACK edge must keep addr: {e}')
            self.assertEqual(e['sel'], 0xF, f'pre-ACK edge must keep sel: {e}')
            self.assertEqual(e['wdata'], 0x0000_0007, f'pre-ACK edge must keep wdata: {e}')
            self.assertEqual(e['ack'], 0, f'pre-ACK edge must have ack=0: {e}')
        accepting = [e for e in active if e['cycle'] == accepted_cycle]
        self.assertEqual(len(accepting), 1)
        self.assertEqual(accepting[0]['ack'], 1)
        self.assertEqual(
            sum(1 for e in active if e['ack'] == 1), 1,
            f'only the accepting edge may have ack=1: {active}',
        )

        self.assertIn('0x00000040,0x00000007,', stdout)
        self.assertRegex(stdout, r'END_OF_SIM,\d+')

    # ------------------------------------------------------------------
    # Reset cancels a pending delayed-ACK request.
    # ------------------------------------------------------------------
    def test_reset_cancels_pending_request(self):
        """A reset asserted while a delayed-ACK core request is pending cancels
        it, and a fresh request completes after reset release in a new epoch."""
        processor_top = (FIXTURE_DIR / 'processorci_top_delayedack.sv').read_text(encoding='utf-8')
        memory = (FIXTURE_DIR / 'memory_delayedack.sv').read_text(encoding='utf-8')

        stdout = _compile_and_run(
            processor_top, memory, sim_cycles=200, trace_wb_edges=True,
            reset_at_cycle=14, reset_rising_edges=2,
        )

        wb_edges = _parse_wb_edge_lines(stdout)

        # Pre-reset: an active core request at cycle 12 with ack=0.
        pre_reset = [e for e in wb_edges if e['cycle'] == 12 and e['port'] == 'core']
        self.assertEqual(
            len(pre_reset), 1,
            f'expected exactly one core WB_EDGE at cycle 12, got {len(pre_reset)}: {wb_edges}',
        )
        self.assertEqual(pre_reset[0]['rst_n'], 1)
        self.assertEqual(pre_reset[0]['cyc'], 1)
        self.assertEqual(pre_reset[0]['stb'], 1)
        self.assertEqual(pre_reset[0]['ack'], 0)
        self.assertEqual(pre_reset[0]['addr'], 0x0000_0040)
        self.assertEqual(pre_reset[0]['we'], 1)
        self.assertEqual(pre_reset[0]['sel'], 0xF)
        self.assertEqual(pre_reset[0]['wdata'], 0x0000_0007)

        # Reset-low WB_EDGE rows exactly at cycles 14 and 16.
        reset_rows = [e for e in wb_edges if not e['rst_n']]
        self.assertEqual(
            [e['cycle'] for e in reset_rows], [14, 16],
            f'expected reset-low WB_EDGE cycles [14, 16], got '
            f'{[e["cycle"] for e in reset_rows]}: {wb_edges}',
        )
        for e in reset_rows:
            self.assertEqual(e['port'], 'core')
            self.assertEqual(e['rst_n'], 0)

        # monitor: pass with exactly one completion in epoch 1 at cycle 24.
        response = monitor(stdout)
        self.assertEqual(response.status, 'pass', response.reason)
        self.assertEqual(response.port_counts, (('core', 1),))
        self.assertEqual(len(response.completions), 1)
        completion = response.completions[0]
        self.assertEqual(completion.port, 'core')
        self.assertEqual(completion.epoch, 1)
        self.assertEqual(completion.cycle, 24)
        self.assertEqual(completion.addr, 0x0000_0040)
        self.assertTrue(completion.we)
        self.assertEqual(completion.sel, 0xF)
        self.assertEqual(completion.wdata, 0x0000_0007)
        self.assertEqual(completion.rdata, 0)

        # Exactly one selected ACCEPTED_EVENT at cycle 24.
        accepted = _parse_accepted_events(stdout)
        self.assertEqual(len(accepted), 1, f'expected exactly 1 ACCEPTED_EVENT, got {len(accepted)}: {accepted}')
        port, we, addr, sel, wdata, rdata, cycle = accepted[0]
        self.assertEqual(port, 'core')
        self.assertTrue(we)
        self.assertEqual(addr, 0x0000_0040)
        self.assertEqual(sel, 0xF)
        self.assertEqual(wdata, 0x0000_0007)
        self.assertEqual(rdata, 0)
        self.assertEqual(cycle, 24)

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
            trace_wb_edges=True,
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

        response = monitor(stdout)
        self.assertEqual(response.status, 'pass', response.reason)
        self.assertEqual(response.port_counts, (('core', 2),))
        self.assertEqual(
            [(item.port, item.cycle, item.addr, item.sel, item.wdata)
             for item in response.completions],
            [('core', 12, 0x3C, 0xF, 0x5),
             ('core', 14, 0x44, 0x3, 0x9)],
        )

        self.assertIn('0x0000003C,0x00000005,', stdout)
        self.assertIn('0x00000044,0x00000009,', stdout)
        self.assertRegex(stdout, r'END_OF_SIM,\d+')

        # Keep the accepted flag-off evidence using the same synthetic RTL.
        unflagged = _compile_and_run(
            (FIXTURE_DIR / 'processorci_top_backtoback.sv').read_text(encoding='utf-8'),
            self._STANDARD_MEMORY_SV,
            sim_cycles=200,
        )
        self.assertNotIn('WB_EDGE', unflagged)

    # ------------------------------------------------------------------
    # Split port: core and data_mem accepted at the same cycle.
    # ------------------------------------------------------------------
    def test_split_port_accepted_same_cycle(self):
        """A core write and a data_mem write accepted at the same cycle in
        split mode produce one WB_EDGE completion per port and a selected
        (data_mem) ACCEPTED_EVENT only."""
        stdout = _compile_and_run(
            (FIXTURE_DIR / 'processorci_top_split.sv').read_text(encoding='utf-8'),
            self._STANDARD_MEMORY_SV,
            sim_cycles=200,
            trace_wb_edges=True,
            second_memory=True,
        )

        response = monitor(stdout)
        self.assertEqual(response.status, 'pass', response.reason)
        self.assertEqual(response.port_counts, (('core', 1), ('data_mem', 1)))
        self.assertEqual(len(response.completions), 2)
        cycles = {c.cycle for c in response.completions}
        self.assertEqual(
            len(cycles), 1, f'completions must share one cycle: {response.completions}'
        )
        by_port = {c.port: c for c in response.completions}
        self.assertIn('core', by_port)
        self.assertIn('data_mem', by_port)
        core = by_port['core']
        data_mem = by_port['data_mem']
        self.assertTrue(core.we)
        self.assertEqual(core.addr, 0x0000_003C)
        self.assertEqual(core.sel, 0xF)
        self.assertEqual(core.wdata, 0x0000_0005)
        self.assertTrue(data_mem.we)
        self.assertEqual(data_mem.addr, 0x0000_0044)
        self.assertEqual(data_mem.sel, 0x3)
        self.assertEqual(data_mem.wdata, 0x0000_0009)

        # Selected-only ACCEPTED_EVENT: one data_mem write at addr 0x44/data 9.
        accepted = _parse_accepted_events(stdout)
        self.assertEqual(
            len(accepted), 1, f'expected exactly 1 ACCEPTED_EVENT, got {len(accepted)}: {accepted}'
        )
        port, we, addr, sel, wdata, rdata, cycle = accepted[0]
        self.assertEqual(port, 'data_mem')
        self.assertTrue(we)
        self.assertEqual(addr, 0x0000_0044)
        self.assertEqual(sel, 0x3)
        self.assertEqual(wdata, 0x0000_0009)
        self.assertEqual(cycle, next(iter(cycles)))

        self.assertRegex(stdout, r'END_OF_SIM,\d+')

    def test_production_memory_opt_in_delay_ack_timing(self):
        """Both split ports complete after two wait edges with internal Memory."""
        stdout = _compile_and_run(
            (FIXTURE_DIR / 'processorci_top_split.sv').read_text(encoding='utf-8'),
            (INTERNAL_DIR / 'memory.sv').read_text(encoding='utf-8'),
            trace_wb_edges=True,
            second_memory=True,
            memory_ack_delay_cycles=2,
        )

        response = monitor(stdout)
        self.assertEqual(response.status, 'pass', response.reason)
        self.assertEqual(response.port_counts, (('core', 1), ('data_mem', 1)))
        self.assertEqual({item.cycle for item in response.completions}, {16})

        expected = {'core': (0x3C, 0xF, 0x5), 'data_mem': (0x44, 0x3, 0x9)}
        edges = _parse_wb_edge_lines(stdout)
        for port, (addr, sel, data) in expected.items():
            with self.subTest(port=port):
                active = [
                    (edge['cycle'], edge['ack'], edge['we'], edge['addr'],
                     edge['sel'], edge['wdata'])
                    for edge in edges
                    if edge['port'] == port and edge['cyc'] and edge['stb']
                ]
                self.assertEqual(active, [
                    (12, 0, 1, addr, sel, data),
                    (14, 0, 1, addr, sel, data),
                    (16, 1, 1, addr, sel, data),
                ])
                self.assertTrue(any(
                    edge['port'] == port and edge['cycle'] > 16
                    and not edge['cyc'] and not edge['stb'] and not edge['ack']
                    for edge in edges
                ))

        result = compare([
            _accepted_event_expected('data_mem', True, 0x44, 0x3, 0x9, 0, 16),
        ], stdout)
        self.assertEqual(result.status, 'pass', result.reason)
        self.assertRegex(stdout, r'END_OF_SIM,\d+')

    def test_seeded_memory_waits_are_independent_per_port(self):
        stdout = _compile_and_run(
            (FIXTURE_DIR / 'processorci_top_split_seeded.sv').read_text(encoding='utf-8'),
            (INTERNAL_DIR / 'memory.sv').read_text(encoding='utf-8'),
            trace_wb_edges=True,
            second_memory=True,
            memory_ack_delay_cycles=5,
            extra_hdl_flags=(
                '-DWRAPPER_CORE_MEMORY_ACK_DELAY_SEED=2',
                '-DWRAPPER_DATA_MEMORY_ACK_DELAY_SEED=5',
            ),
        )

        # Independent fixed vectors for bound 5: seed 2 waits 4, 1;
        # seed 5 waits 1, 5. Requests first appear at cycle 12 on both ports.
        expected = [
            ExpectedEvent('data_mem', True, 0x44, 0xF, 0x55AA3322, 0, 14),
            ExpectedEvent('core', True, 0x3C, 0xF, 0x5, 0, 20),
            ExpectedEvent('core', False, 0x3C, 0xF, 0, 0x5, 24),
            ExpectedEvent('data_mem', False, 0x44, 0xF, 0, 0x55AA3322, 26),
        ]
        response = monitor(stdout)
        self.assertEqual(response.status, 'pass', response.reason)
        self.assertEqual(response.port_counts, (('core', 2), ('data_mem', 2)))
        self.assertEqual([
            ExpectedEvent(item.port, item.we, item.addr, item.sel,
                          item.wdata if item.we else 0,
                          item.rdata if not item.we else 0,
                          item.cycle)
            for item in response.completions
        ], expected)

        edges = _parse_wb_edge_lines(stdout)
        for port, end_cycle, ack_cycles in (
            ('core', 24, {20, 24}),
            ('data_mem', 26, {14, 26}),
        ):
            with self.subTest(port=port):
                active = [
                    (edge['cycle'], edge['ack'])
                    for edge in edges
                    if edge['port'] == port and edge['cyc'] and edge['stb']
                ]
                self.assertEqual(active, [
                    (cycle, int(cycle in ack_cycles)) for cycle in range(12, end_cycle + 1, 2)
                ])

        selected = compare([event for event in expected if event.port == 'data_mem'], stdout)
        self.assertEqual(selected.status, 'pass', selected.reason)


if __name__ == '__main__':
    unittest.main()
