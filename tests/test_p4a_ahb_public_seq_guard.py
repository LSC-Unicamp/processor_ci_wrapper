"""Generated selected AHB SEQ/SINGLE rejection and NONSEQ recovery."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from test_p1a_ahb_public_profile import render
from test_p4a_ahb_public_burst_guard import (
    SV_BENCH as BURST_SV_BENCH,
    SV_CORE as BURST_SV_CORE,
    VHDL_BENCH as BURST_VHDL_BENCH,
    VHDL_CORE as BURST_VHDL_CORE,
)


ROOT = Path(__file__).resolve().parents[1]
SV_CORE = BURST_SV_CORE.replace(
    "assign HTRANS = rst_ni && (phase < 2 || phase == 3) ? 2'b10 : 2'b00;",
    "assign HTRANS = !rst_ni ? 2'b00 : phase < 2 ? 2'b11 : "
    "phase == 3 ? 2'b10 : 2'b00;",
).replace(
    "assign HBURST = phase < 2 ? 3'b001 : 3'b000;",
    "assign HBURST = 3'b000;",
)
VHDL_CORE = BURST_VHDL_CORE.replace(
    '''HTRANS <= "10" when rst_ni = '1' and (phase < 2 or phase = 3) else "00";''',
    '''HTRANS <= "11" when rst_ni = '1' and phase < 2 else
           "10" when rst_ni = '1' and phase = 3 else "00";''',
).replace(
    '''HBURST <= "001" when phase < 2 else "000";''',
    '''HBURST <= "000";''',
)
assert SV_CORE != BURST_SV_CORE and "phase < 2 ? 2'b11" in SV_CORE
assert VHDL_CORE != BURST_VHDL_CORE and 'HTRANS <= "11"' in VHDL_CORE
SV_BENCH = BURST_SV_BENCH.replace(
    "AHB_BURST_GUARD_SV_PASS", "AHB_SEQ_GUARD_SV_PASS")
VHDL_BENCH = BURST_VHDL_BENCH.replace(
    "AHB_BURST_GUARD_VHDL_PASS", "AHB_SEQ_GUARD_VHDL_PASS")


@pytest.mark.parametrize("vhdl", [False, True])
def test_selected_public_seq_rejection_and_nonseq_recovery(vhdl, tmp_path):
    available = re.search(r"^MemAvailable:\s+(\d+)",
                          Path("/proc/meminfo").read_text(), re.M)
    assert available and int(available.group(1)) >= 12 * 1024 * 1024
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    core, _, wrapper = render(
        tmp_path / "generated", vhdl=vhdl,
        core_text=VHDL_CORE if vhdl else SV_CORE,
    )
    assert wrapper.read_text().count("SINGLE_ONLY_RUNTIME_GUARD") == 1
    bench = tmp_path / ("tb.vhd" if vhdl else "tb.sv")
    bench.write_text(VHDL_BENCH if vhdl else SV_BENCH)
    if vhdl:
        ghdl = shutil.which("ghdl")
        assert ghdl
        commands = [
            [ghdl, "-a", "--std=08", f"--workdir={tmp_path}",
             str(ROOT / "internal/ahblite_to_wishbone.vhd"),
             str(core), str(wrapper), str(bench)],
            [ghdl, "-e", "--std=08", f"--workdir={tmp_path}", "tb"],
            [ghdl, "-r", "--std=08", f"--workdir={tmp_path}", "tb",
             "--assert-level=error", "--stop-time=300ns"],
        ]
    else:
        verilator = shutil.which("verilator")
        assert verilator
        obj = tmp_path / "obj"
        commands = [
            [verilator, "--binary", "--timing", "--Wno-fatal", "-j", "1",
             "-DSIMULATION", "--top-module", "tb", "--Mdir", str(obj),
             str(bench), str(wrapper), str(core),
             str(ROOT / "internal/ahblite_to_wishbone.sv")],
            [str(obj / "Vtb")],
        ]
    outputs = []
    for command in commands:
        result = subprocess.run(command, cwd=tmp_path, capture_output=True,
                                text=True, timeout=120 if not vhdl else 30)
        outputs.append(result.stdout + result.stderr)
        assert result.returncode == 0, (command, outputs)
    output = outputs[-1]
    marker = ("AHB_SEQ_GUARD_VHDL_PASS" if vhdl
              else "AHB_SEQ_GUARD_SV_PASS")
    assert output.count(marker) == 1, output
    if vhdl:
        assert output.count("AHB_ERROR_FIRST") == 1, output
        assert output.count("AHB_ERROR_DONE") == 1, output
        assert output.count("AHB_SINGLE_RECOVERED") == 1, output
