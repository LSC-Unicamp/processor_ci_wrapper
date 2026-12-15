"""One selected Vex Dual uncached byte-store and byte-load oracle."""

import hashlib
from pathlib import Path
import shutil
import subprocess

from core import vexriscv_dual_admission as pin
from core.vexriscv_dual_direct_plan import build_pinned_vexriscv_dual_direct_plan
from core.vexriscv_dual_protocol import classify_pinned_vexriscv_dual
from core.vexriscv_dual_selected_renderer import render_selected_vexriscv_dual_simulation

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / 'core/fixtures/vexriscv_dual_store_load_tb.sv'
ENDPOINT = ROOT / 'internal/vexriscv_wb_word30_endpoint.sv'
PINS = {
    BENCH: '39339a89a91eb5be0d5499372a08587cf8519e70d01c50e0c4348eb78af0abe2',
    ENDPOINT: '345f98d301fe16a8d707d7fca381258060244fe7b037fc0f731da0568d11d5f5',
    pin._SOURCE: pin._SOURCE_SHA256,
    pin._CONFIG: pin._CONFIG_SHA256,
    pin._TOOL: pin._TOOL_SHA256,
}
CANDIDATE = 'af1499bc47f9de177a48ba4a9c47745db7d82923ae5cee4152602a5838547a22'


def sha(path):
    assert path.is_file() and not path.is_symlink()
    return hashlib.sha256(path.read_bytes()).hexdigest()


def feature_bench():
    text = BENCH.read_text()
    replacements = {
        "logic [31:0] stored_word = 0;": "logic [31:0] stored_word = 32'h1122_3344;",
        "30'h2000_0003: program_word = 32'h02a0_0113;": "30'h2000_0003: program_word = 32'h05a0_0113;",
        "30'h2000_0004: program_word = 32'h0020_a023;": "30'h2000_0004: program_word = 32'h0020_80a3;",
        "30'h2000_0005: program_word = 32'h0000_a183;": "30'h2000_0005: program_word = 32'h0010_c183;",
        "data_mem_sel != 4'hf ||": "data_mem_sel != (d_sink_requests == 9 ? 4'h2 : 4'hf) ||",
        "(d_sink_requests == 9 && data_mem_wdata != 32'd42))": "(d_sink_requests == 9 && data_mem_wdata[15:8] != 8'h5a))",
        "if (data_mem_we) stored_word = data_mem_wdata;": "if (data_mem_we) begin\n            for (int lane = 0; lane < 4; lane++)\n              if (data_mem_sel[lane])\n                stored_word[lane*8 +: 8] = data_mem_wdata[lane*8 +: 8];\n          end",
        "(cpu_d_responses == 9 && dBusWishbone_DAT_MISO != 32'd42))": "(cpu_d_responses == 9 && dBusWishbone_DAT_MISO != 32'h1122_5a44))",
        "dut.Processor.lastStageInstruction == 32'h0000_a183)": "dut.Processor.lastStageInstruction == 32'h0010_c183)",
        "dut.Processor.lastStageRegFileWrite_payload_data != 32'd42)": "dut.Processor.lastStageRegFileWrite_payload_data != 32'h5a)",
        "stored_word != 32'd42 || core_err || data_mem_err)": "stored_word != 32'h1122_5a44 || core_err || data_mem_err)",
        "VEX_PUBLIC_DATA_PASS i_req=": "VEX_SELECTED_BYTE_ORDER_PASS i_req=",
    }
    for old, new in replacements.items():
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text


def test_selected_vex_uncached_byte_order(tmp_path):
    for path, expected in PINS.items():
        assert sha(path) == expected, path
    available = next(int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()
                     if line.startswith('MemAvailable:'))
    assert available >= 12 * 1024 * 1024
    assert shutil.disk_usage(tmp_path).free >= 4 * 1024**3
    saved = ROOT / 'core/data/p2a-vex-top-observation-2026-12-14.json'
    admission = pin.admit_pinned_vexriscv_dual(pin._CONFIG, pin._CHECKOUT,
                                               saved, pin.pinned_vexriscv_roles())
    protocol = classify_pinned_vexriscv_dual(pin._CONFIG, pin._CHECKOUT, saved)
    plan = build_pinned_vexriscv_dual_direct_plan(
        admission, protocol, interrupt_policy='interrupts-low-v1',
        error_policy='error-free-sink-v1', burst_policy='linear-cti-bte-per-beat-v1')
    wrapper = tmp_path / 'processorci_top.sv'
    wrapper.write_text(render_selected_vexriscv_dual_simulation(plan, sink_policy='error-free-sink-v1'))
    assert sha(wrapper) == CANDIDATE
    bench = tmp_path / 'tb.sv'
    bench.write_text(feature_bench())
    obj = tmp_path / 'obj'
    argv = [str(pin._TOOL), '--binary', '--timing', '-j', '1', '-Wno-fatal',
            '--top-module', 'tb', '--Mdir', str(obj), str(bench), str(wrapper),
            str(pin._SOURCE), str(ENDPOINT)]
    (tmp_path / 'compile.argv').write_text('\n'.join(argv) + '\n')
    compiled = subprocess.run(argv, capture_output=True, text=True, timeout=180)
    (tmp_path / 'compile.stdout').write_text(compiled.stdout)
    (tmp_path / 'compile.stderr').write_text(compiled.stderr)
    assert compiled.returncode == 0, compiled.stderr[-1500:]
    run = subprocess.run([str(obj / 'Vtb')], capture_output=True, text=True, timeout=15)
    (tmp_path / 'run.stdout').write_text(run.stdout)
    (tmp_path / 'run.stderr').write_text(run.stderr)
    assert run.returncode == 0, (run.stdout + run.stderr)[-1500:]
    assert run.stdout.count('VEX_SELECTED_BYTE_ORDER_PASS') == 1
    assert 'stored=11225a44' in run.stdout
    for path, expected in PINS.items():
        assert sha(path) == expected, path
