"""Bounded behavior probe of the public generated SV core-only legacy adapter."""

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from unittest import mock

import pytest

import main


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    "main.py": "cd5f4372e718864be77278d8a2bda3fdc80b551b937315a0e8e41d1dd9b36606",
    "core/make_wrapper.py": "3c953672e8e27faf0dcedb683330d8c89188a122e826e0ebdc514e81068410c9",
    "core/bus_defines.py": "e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5",
    "templates/wrapper_sv.j2": "dcec084933aec5fc3702c62f8e3cc2d21930a48ba5c4404b00bbb1751762a64e",
    "internal/axi4lite_to_wishbone.sv": "b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a",
}
CHANNELS = (
    "AWADDR", "AWPROT", "AWVALID", "AWREADY", "WDATA", "WSTRB",
    "WVALID", "WREADY", "BRESP", "BVALID", "BREADY", "ARADDR",
    "ARPROT", "ARVALID", "ARREADY", "RDATA", "RRESP", "RVALID",
    "RREADY",
)
CORE = r"""
module fixture_core (
  input logic clk_i, input logic rst_ni,
  output logic [31:0] AWADDR, output logic [2:0] AWPROT,
  output logic AWVALID, input logic AWREADY,
  output logic [31:0] WDATA, output logic [3:0] WSTRB,
  output logic WVALID, input logic WREADY,
  input logic [1:0] BRESP, input logic BVALID, output logic BREADY,
  output logic [31:0] ARADDR, output logic [2:0] ARPROT,
  output logic ARVALID, input logic ARREADY,
  input logic [31:0] RDATA, input logic [1:0] RRESP,
  input logic RVALID, output logic RREADY
);
  int unsigned cycles;
  logic aw_done, w_done;
  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      cycles <= 0;
      aw_done <= 0;
      w_done <= 0;
    end else begin
      cycles <= cycles + 1;
      if (AWVALID && AWREADY) aw_done <= 1;
      if (WVALID && WREADY) w_done <= 1;
    end
  end
  assign AWADDR = 32'h00001040;
  assign AWPROT = 0;
  assign AWVALID = (cycles >= 1) && !aw_done;
  assign WDATA = 32'hA1B2C3D4;
  assign WSTRB = 4'hD;
  assign WVALID = (cycles >= 7) && !w_done;
  assign BREADY = 1'b1;
  assign ARADDR = 0;
  assign ARPROT = 0;
  assign ARVALID = 0;
  assign RREADY = 0;
endmodule
"""
BENCH = r"""
module tb;
  logic clk = 0, rst_n = 0;
  logic core_cyc, core_stb, core_we, core_ack = 0;
  logic [3:0] core_sel;
  logic [31:0] core_addr, core_data_out;
  int cycle = 0, aw_cycle = -1, launch_cycle = -1;
  int w_cycle = -1, ack_cycle = -1, b_cycle = -1;
  int sink_samples = 0;
  logic [68:0] held_request;

  processorci_top dut (
    .sys_clk(clk), .rst_n(rst_n), .core_cyc(core_cyc),
    .core_stb(core_stb), .core_we(core_we), .core_sel(core_sel),
    .core_addr(core_addr), .core_data_out(core_data_out),
    .core_data_in(32'b0), .core_ack(core_ack)
  );

  // Rising-edge observations are pre-NBA samples of actual wrapper pins.
  always @(posedge clk) if (rst_n) begin
    cycle++;
    if (dut.AWVALID && dut.AWREADY) begin
      if (aw_cycle >= 0) $fatal(1, "duplicate AW acceptance");
      aw_cycle = cycle;
      $display("EVENT AW_ACCEPT cycle=%0d addr=%h", cycle, dut.AWADDR);
    end
    if (dut.WVALID && dut.WREADY) begin
      if (w_cycle >= 0) $fatal(1, "duplicate W acceptance");
      w_cycle = cycle;
      $display("EVENT W_ACCEPT cycle=%0d data=%h strb=%h",
               cycle, dut.WDATA, dut.WSTRB);
    end
    if (core_cyc && core_stb && launch_cycle < 0) begin
      launch_cycle = cycle;
      if (!(aw_cycle >= 0 && w_cycle < 0 && !dut.WVALID &&
            core_we && core_addr == 32'h00001040 &&
            core_data_out == 32'hA1B2C3D4 && core_sel == 4'hD))
        $fatal(1, "first WB request was not the pre-W-acceptance write");
      $display("EVENT WB_LAUNCH cycle=%0d addr=%h data=%h sel=%h",
               cycle, core_addr, core_data_out, core_sel);
    end
    if (core_ack) begin
      if (ack_cycle >= 0 || !core_cyc || !core_stb || w_cycle < 0)
        $fatal(1, "unexpected WB ACK");
      ack_cycle = cycle;
      $display("EVENT WB_ACK cycle=%0d", cycle);
    end
    if (dut.BVALID && b_cycle < 0) begin
      if (ack_cycle < 0 || dut.BRESP != 2'b00)
        $fatal(1, "unexpected write response");
      b_cycle = cycle;
      $display("EVENT BVALID cycle=%0d", cycle);
      if (!(aw_cycle >= 0 && aw_cycle < launch_cycle &&
            launch_cycle < w_cycle && w_cycle < ack_cycle &&
            ack_cycle < b_cycle && sink_samples >= 8))
        $fatal(1, "event order or delayed sink completion mismatch");
      $display("GENERATED_LEGACY_BOUNDARY_PASS aw=%0d launch=%0d w=%0d ack=%0d b=%0d samples=%0d",
               aw_cycle, launch_cycle, w_cycle, ack_cycle, b_cycle, sink_samples);
      $finish;
    end
  end

  // Independent sink: hold the observed WB request, then ACK after W
  // acceptance and at least eight falling-edge samples.
  always @(negedge clk) if (!rst_n) begin
    core_ack = 0;
    sink_samples = 0;
  end else if (core_cyc && core_stb) begin
    if (sink_samples == 0)
      held_request = {core_addr, core_we, core_data_out, core_sel};
    else if ({core_addr, core_we, core_data_out, core_sel} !== held_request)
      $fatal(1, "WB fields changed before ACK");
    sink_samples++;
    if (w_cycle >= 0 && sink_samples >= 8) core_ack = 1;
  end else core_ack = 0;

  initial begin
    #2 rst_n = 1;
    repeat (24) begin
      #5 clk = 1;
      #5 clk = 0;
    end
    $fatal(1, "bounded sequence did not reach a write response");
  end
  initial begin #300 $fatal(1, "bounded watchdog"); end
endmodule
"""


def _scratch_bytes(path):
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def test_generated_sv_core_legacy_pre_w_write_launch():
    mem_kib = int(re.search(r"^MemAvailable:\s+(\d+)",
                            Path("/proc/meminfo").read_text(), re.M).group(1))
    assert mem_kib * 1024 >= 12 * 1024**3, "blocked: MemAvailable <12 GiB"
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3, "blocked: /tmp free <4 GiB"
    for relative, expected in PINS.items():
        actual = hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()
        assert actual == expected, f"source pin changed: {relative} {actual}"
    verilator = shutil.which("verilator")
    assert verilator, "blocked: Verilator unavailable"

    with tempfile.TemporaryDirectory(prefix="p4a-generated-legacy-", dir="/tmp") as scratch:
        work = Path(scratch)
        source, config = work / "source", work / "config"
        source.mkdir()
        config.mkdir()
        core = source / "fixture_core.sv"
        core.write_text(CORE)
        (config / "fixture.json").write_text(json.dumps({
            "files": [core.name], "top_module": "fixture_core",
            "interface": {"bus_type": "AXI-Lite", "memory_interface": "Single"},
            "connections": {name: name for name in CHANNELS},
        }))
        output = work / "output"
        with mock.patch.object(main, "process_verilog",
                               return_value=(CORE, [], [], [str(core)])), \
             mock.patch.object(main, "simulate_to_check") as built_in_validation:
            main.build_wrapper(str(config), "fixture", 10, "unused", str(source),
                               str(output), False, False)
        built_in_validation.assert_called_once()
        wrapper = (output / "fixture.sv").read_text()
        assert wrapper.count("u_AXI4Lite_to_Wishbone (") == 1
        instance = re.search(r"AXI4Lite_to_Wishbone\s*#\((.*?)\)\s*"
                             r"u_AXI4Lite_to_Wishbone\s*\((.*?)\);", wrapper, re.S)
        assert instance, "generated core adapter instance absent"
        assert re.search(r"\.ADDR_WIDTH\s*\(32\)", instance[1])
        assert re.search(r"\.DATA_WIDTH\s*\(32\)", instance[1])
        assert "DECOUPLED_WRITE_OPT_IN" not in instance[1]
        assert re.search(r"\.wb_err_i\s*\(0\)\s*(?://[^\n]*)?\s*$", instance[2])
        assert re.search(r"parameter\s+DECOUPLED_WRITE_OPT_IN\s*=\s*0\b",
                         (ROOT / "internal/axi4lite_to_wishbone.sv").read_text())
        (work / "tb.sv").write_text(BENCH)

        obj, rss = work / "obj", work / "peak-rss-kib.txt"
        command = ["/usr/bin/time", "-f", "%M", "-o", str(rss),
                   verilator, "--binary", "--timing", "--Wno-fatal", "-j", "1",
                   "-DSIMULATION", "--top-module", "tb", "--Mdir", str(obj),
                   str(work / "tb.sv"), str(output / "fixture.sv"), str(core),
                   str(ROOT / "internal/axi4lite_to_wishbone.sv")]
        started = time.monotonic()
        try:
            build = subprocess.run(command, cwd=work, capture_output=True,
                                   text=True, timeout=90)
        except subprocess.TimeoutExpired as error:
            pytest.fail(f"single compile exceeded 90 seconds: {error}; "
                        f"scratch_bytes={_scratch_bytes(work)}")
        rss_text = rss.read_text() if rss.exists() else ""
        rss_match = re.search(r"(?m)^(\d+)\s*$", rss_text)
        metrics = (f"peak_rss_kib={rss_match.group(1) if rss_match else 'unknown'} "
                   f"scratch_bytes={_scratch_bytes(work)}")
        assert build.returncode == 0, (
            f"single generated-wrapper compile failed; {metrics}\n"
            f"{build.stdout}{build.stderr}")
        run = subprocess.run([str(obj / "Vtb")], cwd=work, capture_output=True,
                             text=True, timeout=min(5, max(0.001, 90 - (time.monotonic() - started))))
        assert run.returncode == 0, f"short run failed; {metrics}\n{run.stdout}{run.stderr}"
        assert "GENERATED_LEGACY_BOUNDARY_PASS" in run.stdout, run.stdout
        print(f"{metrics}\n{run.stdout}")
