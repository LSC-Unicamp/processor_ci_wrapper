"""One bounded generated 32-bit SV AXI4-Lite dual-memory smoke probe."""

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
    "main.py": "baa7133595622f21855c3aa59b5f43801fac74bf134dc11099a8e19529f10c32",
    "core/make_wrapper.py": "c26570612315180c5f3c227f7b796c0c8146738278c1679e9c7b5134e1208be2",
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
CORE = """module fixture_core (
  input logic clk_i, input logic rst_ni,
  output logic [31:0] AWADDR, output logic [2:0] AWPROT,
  output logic AWVALID, input logic AWREADY,
  output logic [31:0] WDATA, output logic [3:0] WSTRB,
  output logic WVALID, input logic WREADY,
  input logic [1:0] BRESP, input logic BVALID, output logic BREADY,
  output logic [31:0] ARADDR, output logic [2:0] ARPROT,
  output logic ARVALID, input logic ARREADY,
  input logic [31:0] RDATA, input logic [1:0] RRESP,
  input logic RVALID, output logic RREADY,
  output logic [31:0] DATA_AWADDR, output logic [2:0] DATA_AWPROT,
  output logic DATA_AWVALID, input logic DATA_AWREADY,
  output logic [31:0] DATA_WDATA, output logic [3:0] DATA_WSTRB,
  output logic DATA_WVALID, input logic DATA_WREADY,
  input logic [1:0] DATA_BRESP, input logic DATA_BVALID,
  output logic DATA_BREADY,
  output logic [31:0] DATA_ARADDR, output logic [2:0] DATA_ARPROT,
  output logic DATA_ARVALID, input logic DATA_ARREADY,
  input logic [31:0] DATA_RDATA, input logic [1:0] DATA_RRESP,
  input logic DATA_RVALID, output logic DATA_RREADY
);
  assign {AWADDR, AWPROT, AWVALID, WDATA, WSTRB, WVALID,
          BREADY, ARADDR, ARPROT, ARVALID, RREADY,
          DATA_AWADDR, DATA_AWPROT, DATA_AWVALID, DATA_WDATA,
          DATA_WSTRB, DATA_WVALID, DATA_BREADY, DATA_ARADDR,
          DATA_ARPROT, DATA_ARVALID, DATA_RREADY} = '0;
endmodule
"""
BENCH = """module tb;
  logic clk = 0;
  logic rst_n = 0;
  logic core_cyc, core_stb, core_we;
  logic [3:0] core_sel;
  logic [31:0] core_addr, core_data_out;
  logic data_mem_cyc, data_mem_stb, data_mem_we;
  logic [3:0] data_mem_sel;
  logic [31:0] data_mem_addr, data_mem_data_out;
  processorci_top dut (
    .sys_clk(clk), .rst_n(rst_n), .core_cyc(core_cyc),
    .core_stb(core_stb), .core_we(core_we), .core_sel(core_sel),
    .core_addr(core_addr), .core_data_out(core_data_out),
    .core_data_in(32'b0), .core_ack(1'b0),
    .data_mem_cyc(data_mem_cyc), .data_mem_stb(data_mem_stb),
    .data_mem_we(data_mem_we), .data_mem_sel(data_mem_sel),
    .data_mem_addr(data_mem_addr), .data_mem_data_out(data_mem_data_out),
    .data_mem_data_in(32'b0), .data_mem_ack(1'b0)
  );
  initial begin
    #2 rst_n = 1;
    #2 clk = 1;
    #2 clk = 0;
    #2;
    if (core_cyc || core_stb || data_mem_cyc || data_mem_stb)
      $fatal(1, "idle processor started a transfer");
    $display("GENERATED_DUAL_SMOKE_PASS");
    $finish;
  end
  initial begin #30 $fatal(1, "watchdog"); end
endmodule
"""


def _scratch_bytes(path):
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def test_generated_sv_dual_memory_smoke():
    mem_kib = int(re.search(r"^MemAvailable:\s+(\d+)",
                            Path("/proc/meminfo").read_text(), re.M).group(1))
    assert mem_kib * 1024 >= 12 * 1024**3, "blocked: MemAvailable <12 GiB"
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3, "blocked: /tmp free <4 GiB"
    for relative, expected in PINS.items():
        actual = hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()
        assert actual == expected, f"source pin changed: {relative} {actual}"
    verilator = shutil.which("verilator")
    assert verilator, "blocked: Verilator unavailable"

    with tempfile.TemporaryDirectory(prefix="p4a-generated-dual-", dir="/tmp") as scratch:
        work = Path(scratch)
        source = work / "source"
        config = work / "config"
        source.mkdir()
        config.mkdir()
        core = source / "fixture_core.sv"
        core.write_text(CORE)
        (config / "fixture.json").write_text(json.dumps({
            "files": [core.name], "top_module": "fixture_core",
            "interface": {"bus_type": "AXI-Lite", "memory_interface": "Dual"},
            "connections": {name: name for name in CHANNELS + tuple(
                "DATA_" + name for name in CHANNELS)},
        }))
        output = work / "output"
        with mock.patch.object(main, "process_verilog",
                               return_value=(CORE, [], [], [str(core)])), \
             mock.patch.object(main, "simulate_to_check") as built_in_validation:
            main.build_wrapper(str(config), "fixture", 10, "unused", str(source),
                               str(output), False, False)
        built_in_validation.assert_called_once()
        assert built_in_validation.call_args.kwargs["second_memory"] is True
        wrapper = (output / "fixture.sv").read_text()
        assert wrapper.count("u_AXI4Lite_to_Wishbone (") == 1
        assert wrapper.count("u_data_AXI4Lite_to_Wishbone (") == 1
        assert "`define ENABLE_SECOND_MEMORY" in wrapper
        instances = {
            match.group(2): (match.group(1), match.group(3))
            for match in re.finditer(
                r"AXI4Lite_to_Wishbone\s*#\((.*?)\)\s*(u_\w+)\s*\((.*?)\);",
                wrapper, re.S)
        }
        assert set(instances) == {"u_AXI4Lite_to_Wishbone",
                                  "u_data_AXI4Lite_to_Wishbone"}
        for name, (parameters, ports) in instances.items():
            assert re.search(r"\.ADDR_WIDTH\s*\(32\)", parameters)
            assert re.search(r"\.DATA_WIDTH\s*\(32\)", parameters)
            assert "DECOUPLED_WRITE_OPT_IN" not in parameters
            assert ".wb_err_i" in ports
        data_ports = instances["u_data_AXI4Lite_to_Wishbone"][1]
        assert re.search(r"\.wb_err_i\s*\(0\)\s*(?://[^\n]*)?\s*$", data_ports)
        adapter = (ROOT / "internal/axi4lite_to_wishbone.sv").read_text()
        assert re.search(r"parameter\s+DECOUPLED_WRITE_OPT_IN\s*=\s*0\b", adapter)
        (work / "tb.sv").write_text(BENCH)

        obj = work / "obj"
        rss = work / "peak-rss-kib.txt"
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
            f"single generated dual-wrapper compile failed; {metrics}\n"
            f"{build.stdout}{build.stderr}")
        run = subprocess.run([str(obj / "Vtb")], cwd=work, capture_output=True,
                             text=True, timeout=min(5, max(0.001, 90 - (time.monotonic() - started))))
        assert run.returncode == 0, f"short run failed; {metrics}\n{run.stdout}{run.stderr}"
        assert "GENERATED_DUAL_SMOKE_PASS" in run.stdout, run.stdout
        print(f"generated dual-wrapper compile and short run passed; {metrics}")
