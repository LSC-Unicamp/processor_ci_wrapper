"""Current selected Vex Dual wrapper: pending instruction request across reset."""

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
CANDIDATE_SHA256 = 'af1499bc47f9de177a48ba4a9c47745db7d82923ae5cee4152602a5838547a22'


def _sha(path: Path) -> str:
    assert path.is_file() and not path.is_symlink(), path
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_selected_vex_pending_request_reset_and_late_ack(tmp_path):
    for path, expected in PINS.items():
        assert _sha(path) == expected, path
    mem_kib = next(int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()
                   if line.startswith('MemAvailable:'))
    assert mem_kib >= 12 * 1024 * 1024
    assert shutil.disk_usage(tmp_path).free >= 4 * 1024**3

    admission = pin.admit_pinned_vexriscv_dual(
        pin._CONFIG, pin._CHECKOUT, ROOT / 'core/data/p2a-vex-top-observation-2026-12-14.json',
        pin.pinned_vexriscv_roles(),
    )
    protocol = classify_pinned_vexriscv_dual(
        pin._CONFIG, pin._CHECKOUT, ROOT / 'core/data/p2a-vex-top-observation-2026-12-14.json',
    )
    plan = build_pinned_vexriscv_dual_direct_plan(
        admission, protocol, interrupt_policy='interrupts-low-v1',
        error_policy='error-free-sink-v1', burst_policy='linear-cti-bte-per-beat-v1',
    )
    candidate = tmp_path / 'processorci_top.sv'
    candidate.write_text(render_selected_vexriscv_dual_simulation(
        plan, sink_policy='error-free-sink-v1'))
    assert _sha(candidate) == CANDIDATE_SHA256

    source = BENCH.read_text()
    prefix = source[:source.index('  // Read a separate data image')]
    bench = tmp_path / 'tb.sv'
    bench.write_text(prefix + r'''
  task automatic tick;
    #5 clk = 1;
    #1;
    #4 clk = 0;
    #1;
  endtask

  initial begin
    bit pending = 0;
    bit resumed = 0;
    repeat (8) tick();
    reset = 0;
    // The pinned first-fetch fixture allows 500 post-reset ticks before
    // the Vex instruction cache starts its first external request.
    for (int n = 0; n < 500; n++) begin
      tick();
      if (core_cyc && core_stb) begin
        if (core_addr != 32'h8000_0000 || core_ack || iBusWishbone_ACK)
          $fatal(1, "unexpected first fetch: addr=%h ack=%b cpu_ack=%b",
                 core_addr, core_ack, iBusWishbone_ACK);
        pending = 1;
        break;
      end
    end
    if (!pending) $fatal(1, "no pending instruction request before reset");

    // The independent sink has accepted the request but is not quiescent.
    i_wait = 1;
    reset = 1;
    tick();
    if (core_cyc || core_stb || iBusWishbone_ACK || iBusWishbone_ERR)
      $fatal(1, "reset did not cancel the CPU-facing request");

    // An unreset sink returns the old ACK after reset release. It must not
    // complete a fresh CPU request or escape through the endpoint.
    reset = 0;
    core_ack = 1;
    tick();
    if (iBusWishbone_ACK || iBusWishbone_ERR || core_cyc)
      $fatal(1, "late pre-reset ACK attributed to post-reset request");
    core_ack = 0;
    i_wait = 0;
    for (int n = 0; n < 500; n++) begin
      tick();
      if (core_cyc && core_stb) begin
        if (core_addr != 32'h8000_0000 || iBusWishbone_ACK)
          $fatal(1, "post-reset fetch shape differs: addr=%h ack=%b",
                 core_addr, iBusWishbone_ACK);
        resumed = 1;
        break;
      end
    end
    if (!resumed) $fatal(1, "no fresh instruction request after late ACK drain");
    core_rdata = 32'h0000_0013;
    repeat (2) begin
      tick();
      if (!core_cyc || !core_stb || iBusWishbone_ACK)
        $fatal(1, "fresh request did not hold before independent ACK");
    end
    core_ack = 1;
    tick();
    if (!iBusWishbone_ACK || iBusWishbone_ERR || iBusWishbone_DAT_MISO != 32'h0000_0013)
      $fatal(1, "fresh request completion mismatch");
    $display("VEX_SELECTED_RESET_TRAFFIC_PASS canceled=1 late_ack_drained=1 fresh_ack=1");
    $finish;
  end
endmodule
''')
    obj = tmp_path / 'obj'
    argv = [str(pin._TOOL), '--binary', '--timing', '-j', '1', '-Wno-fatal',
            '--top-module', 'tb', '--Mdir', str(obj), str(bench), str(candidate),
            str(pin._SOURCE), str(ENDPOINT)]
    (tmp_path / 'compile.argv').write_text('\n'.join(argv) + '\n')
    compiled = subprocess.run(argv, capture_output=True, text=True, timeout=180)
    (tmp_path / 'compile.stdout').write_text(compiled.stdout)
    (tmp_path / 'compile.stderr').write_text(compiled.stderr)
    assert compiled.returncode == 0, compiled.stderr[-2000:]
    run = subprocess.run([str(obj / 'Vtb')], capture_output=True, text=True,
                         timeout=15)
    (tmp_path / 'run.stdout').write_text(run.stdout)
    (tmp_path / 'run.stderr').write_text(run.stderr)
    assert run.returncode == 0, (run.stdout + run.stderr)[-2000:]
    assert run.stdout.count('VEX_SELECTED_RESET_TRAFFIC_PASS') == 1
    for path, expected in PINS.items():
        assert _sha(path) == expected, path
