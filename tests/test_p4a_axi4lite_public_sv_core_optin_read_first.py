"""One bounded executable check of the public generated SV core opt-in route."""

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
from core.make_wrapper import generate_instance


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    "main.py": "2160643b2e105e878f3c70162b3e9f3933e9d4c5c21ef819708909e9c1b32b77",
    "core/make_wrapper.py": "7740a203d23383675c6f0a95dc23d8459394c4d141696890b3833dded1812d6c",
    "core/bus_defines.py": "e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5",
    "templates/wrapper_sv.j2": "4313cbbd271491b618e3a62e37f9976835ed99ea4142c192a2475ea49548f9c3",
    "internal/axi4lite_to_wishbone.sv": "b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a",
}
CHANNELS = (
    "AWADDR", "AWPROT", "AWVALID", "AWREADY", "WDATA", "WSTRB",
    "WVALID", "WREADY", "BRESP", "BVALID", "BREADY", "ARADDR",
    "ARPROT", "ARVALID", "ARREADY", "RDATA", "RRESP", "RVALID",
    "RREADY",
)
ADAPTER_TO_CORE = (
    "AWREADY", "WREADY", "BRESP", "BVALID", "ARREADY",
    "RDATA", "RRESP", "RVALID",
)
DEFAULT_INSTANCE_SHA256 = "90aebd6b7b554f7658e2bd5f37bfa1bb96e24401966d5c4a794f85574ead9cba"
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
  logic aw_done, w_done, ar_done;
  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      cycles <= 0;
      aw_done <= 0;
      w_done <= 0;
      ar_done <= 0;
    end else begin
      cycles <= cycles + 1;
      if (AWVALID && AWREADY) aw_done <= 1;
      if (WVALID && WREADY) w_done <= 1;
      if (ARVALID && ARREADY) ar_done <= 1;
    end
  end
  assign ARADDR = 32'h00002084;
  assign ARPROT = 0;
  assign ARVALID = (cycles >= 1) && !ar_done;
  assign RREADY = cycles >= 19;
  assign AWADDR = 32'h00001040;
  assign AWPROT = 0;
  assign AWVALID = (cycles >= 10) && !aw_done;
  assign WDATA = 32'hA1B2C3D4;
  assign WSTRB = 4'hD;
  assign WVALID = (cycles >= 25) && !w_done;
  assign BREADY = cycles >= 41;
endmodule
"""
BENCH = r"""
module tb;
  logic clk = 0, rst_n = 0;
  logic core_cyc, core_stb, core_we, core_ack = 0;
  logic [3:0] core_sel;
  logic [31:0] core_addr, core_data_out, core_data_in = 32'hD15EA5E5;
  int cycle = 0, aw_count = 0, w_count = 0, ar_count = 0;
  int b_count = 0, r_count = 0, request_count = 0, ack_count = 0;
  int aw_cycle = -1, w_cycle = -1, ar_cycle = -1;
  int write_req_cycle = -1, write_ack_cycle = -1, b_cycle = -1;
  int read_req_cycle = -1, read_ack_cycle = -1, r_cycle = -1;
  int b_held = 0, r_held = 0, b_consumed = -1, r_consumed = -1;
  int ar_wait = 0, aw_wait = 0, w_wait = 0, sink_samples = 0;
  logic wb_prev = 0, ack_issued = 0;
  logic [68:0] held_request;

  processorci_top dut (
    .sys_clk(clk), .rst_n(rst_n), .core_cyc(core_cyc),
    .core_stb(core_stb), .core_we(core_we), .core_sel(core_sel),
    .core_addr(core_addr), .core_data_out(core_data_out),
    .core_data_in(core_data_in), .core_ack(core_ack)
  );

  always @(posedge clk) if (rst_n) begin
    cycle++;
    if (dut.ARVALID && !dut.ARREADY) ar_wait++;
    if (dut.AWVALID && !dut.AWREADY) aw_wait++;
    if (dut.WVALID && !dut.WREADY) w_wait++;
    if (dut.ARVALID && dut.ARREADY) begin
      ar_count++;
      if (ar_count != 1 || aw_count != 0 || w_count != 0 || core_cyc || core_stb)
        $fatal(1, "AR mismatch cycle=%0d ar=%0d aw=%0d w=%0d wb=%0b/%0b", cycle, ar_count, aw_count, w_count, core_cyc, core_stb);
      ar_cycle = cycle;
    end
    if (dut.AWVALID && dut.AWREADY) begin
      aw_count++;
      if (aw_count != 1 || r_consumed < 0 || w_count != 0 || core_cyc || core_stb)
        $fatal(1, "AW mismatch cycle=%0d aw=%0d r_consumed=%0d wb=%0b/%0b", cycle, aw_count, r_consumed, core_cyc, core_stb);
      aw_cycle = cycle;
    end
    if (dut.WVALID && dut.WREADY) begin
      w_count++;
      if (w_count != 1 || aw_count != 1 || core_cyc || core_stb)
        $fatal(1, "W mismatch cycle=%0d aw=%0d w=%0d wb=%0b/%0b", cycle, aw_count, w_count, core_cyc, core_stb);
      w_cycle = cycle;
    end
    if (core_cyc || core_stb) begin
      if (!(core_cyc && core_stb)) $fatal(1, "partial WB request cycle=%0d", cycle);
      if (!wb_prev) begin
        request_count++;
        held_request = {core_addr, core_we, core_data_out, core_sel};
        case (request_count)
          1: begin
            read_req_cycle = cycle;
            if (ar_count != 1 || aw_count != 0 || core_we || core_addr != 32'h00002084)
              $fatal(1, "read WB mismatch cycle=%0d addr=%h we=%b ar=%0d aw=%0d", cycle, core_addr, core_we, ar_count, aw_count);
          end
          2: begin
            write_req_cycle = cycle;
            if (aw_count != 1 || w_count != 1 || r_count != 1 || !core_we ||
                core_addr != 32'h00001040 || core_data_out != 32'hA1B2C3D4 || core_sel != 4'hD)
              $fatal(1, "write WB mismatch cycle=%0d addr=%h we=%b data=%h sel=%h", cycle, core_addr, core_we, core_data_out, core_sel);
          end
          default: $fatal(1, "duplicate WB request cycle=%0d count=%0d", cycle, request_count);
        endcase
      end
      if ({core_addr, core_we, core_data_out, core_sel} !== held_request)
        $fatal(1, "WB fields changed before ACK cycle=%0d request=%0d", cycle, request_count);
    end
    wb_prev = core_cyc && core_stb;
    if (core_ack) begin
      ack_count++;
      if (ack_count != request_count || ack_count > 2 || !core_cyc || !core_stb || sink_samples < 4)
        $fatal(1, "ACK mismatch cycle=%0d ack=%0d request=%0d samples=%0d", cycle, ack_count, request_count, sink_samples);
      if (ack_count == 1) read_ack_cycle = cycle;
      else write_ack_cycle = cycle;
    end
    if (dut.RVALID) begin
      if (ack_count != 1 || dut.RRESP !== 2'b00 || dut.RDATA !== 32'hD15EA5E5 || core_cyc || core_stb)
        $fatal(1, "R response mismatch cycle=%0d data=%h resp=%b", cycle, dut.RDATA, dut.RRESP);
      if (r_cycle < 0) r_cycle = cycle;
      if (!dut.RREADY) r_held++;
      else begin
        r_count++;
        if (r_count != 1 || r_held < 3) $fatal(1, "R hold/consumption mismatch cycle=%0d", cycle);
        r_consumed = cycle;
      end
    end
    if (dut.BVALID) begin
      if (ack_count != 2 || dut.BRESP !== 2'b00 || core_cyc || core_stb)
        $fatal(1, "B response mismatch cycle=%0d", cycle);
      if (b_cycle < 0) b_cycle = cycle;
      if (!dut.BREADY) b_held++;
      else begin
        b_count++;
        if (b_count != 1 || b_held < 3) $fatal(1, "B hold/consumption mismatch cycle=%0d", cycle);
        b_consumed = cycle;
      end
    end
    if (b_consumed >= 0 && cycle == b_consumed + 6) begin
      if (dut.BVALID || dut.RVALID || core_cyc || core_stb || core_ack ||
          aw_count != 1 || w_count != 1 || ar_count != 1 || b_count != 1 || r_count != 1 ||
          request_count != 2 || ack_count != 2 || aw_wait < 3 || b_held < 3 || r_held < 3 ||
          !(ar_cycle < read_req_cycle && read_req_cycle < read_ack_cycle &&
            read_ack_cycle < r_cycle && r_cycle < r_consumed && r_consumed < aw_cycle &&
            aw_cycle < w_cycle && w_cycle < write_req_cycle && write_req_cycle < write_ack_cycle &&
            write_ack_cycle < b_cycle && b_cycle < b_consumed))
        $fatal(1, "final count/order or duplicate mismatch cycle=%0d ar/aw/w/r/b=%0d/%0d/%0d/%0d/%0d wb/ack=%0d/%0d", cycle, ar_count, aw_count, w_count, r_count, b_count, request_count, ack_count);
      $display("PUBLIC_SV_OPTIN_READ_FIRST_PASS ar=%0d read_wb=%0d read_ack=%0d r=%0d r_consume=%0d aw=%0d w=%0d write_wb=%0d write_ack=%0d b=%0d b_consume=%0d held_r=%0d held_b=%0d ar_wait=%0d aw_wait=%0d w_wait=%0d", ar_cycle, read_req_cycle, read_ack_cycle, r_cycle, r_consumed, aw_cycle, w_cycle, write_req_cycle, write_ack_cycle, b_cycle, b_consumed, r_held, b_held, ar_wait, aw_wait, w_wait);
      $finish;
    end
  end

  always @(negedge clk) if (!rst_n) begin
    core_ack = 0;
    sink_samples = 0;
    ack_issued = 0;
  end else if (core_cyc && core_stb) begin
    sink_samples++;
    core_ack = 0;
    if (sink_samples > 4) $fatal(1, "WB request persisted after ACK request=%0d", request_count);
    if (!ack_issued && sink_samples == 4) begin
      core_ack = 1;
      ack_issued = 1;
    end
  end else begin
    if (sink_samples > 0 && sink_samples != 4)
      $fatal(1, "WB request withdrawn before delayed ACK request=%0d samples=%0d", request_count, sink_samples);
    if (ack_issued && request_count == 1) core_data_in = 32'h0;
    core_ack = 0;
    sink_samples = 0;
    ack_issued = 0;
  end

  initial begin
    #2 rst_n = 1;
    repeat (65) begin
      #5 clk = 1;
      #5 clk = 0;
    end
    $fatal(1, "bounded sequence did not complete");
  end
  initial begin #700 $fatal(1, "bounded watchdog"); end
endmodule
"""

def _scratch_bytes(path):
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def test_selected_feedback_bindings():
    mapping = {name: name for name in CHANNELS}
    options = {"instance_name": "Processor", "use_adapter": True}
    baseline = generate_instance(CORE, mapping.copy(), **options)
    assert baseline == generate_instance(CORE, mapping.copy(),
                                         axi4lite_core_feedback=False, **options)
    assert hashlib.sha256(json.dumps(baseline).encode()).hexdigest() == DEFAULT_INSTANCE_SHA256
    instance, assignments, declarations = generate_instance(
        CORE, mapping.copy(), axi4lite_core_feedback=True, **options)
    assert (assignments, declarations) == baseline[1:]
    for port in ADAPTER_TO_CORE:
        assert re.search(rf"\.{port}\s*\({port}\)", instance)


def test_public_generated_sv_core_optin_read_first():
    mem_kib = int(re.search(r"^MemAvailable:\s+(\d+)",
                            Path("/proc/meminfo").read_text(), re.M).group(1))
    assert mem_kib * 1024 >= 12 * 1024**3, "blocked: MemAvailable <12 GiB"
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3, "blocked: /tmp free <4 GiB"
    print(f"launch_mem_available_kib={mem_kib} "
          f"launch_tmp_free_bytes={shutil.disk_usage('/tmp').free}")
    for relative, expected in PINS.items():
        actual = hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()
        assert actual == expected, f"source pin changed: {relative} {actual}"
    print(f"source_pins={json.dumps(PINS, sort_keys=True)}")
    verilator = shutil.which("verilator")
    assert verilator, "blocked: Verilator unavailable"

    with tempfile.TemporaryDirectory(prefix="p4a-public-sv-readfirst-", dir="/tmp") as scratch:
        work = Path(scratch)
        source, config = work / "source", work / "config"
        source.mkdir()
        config.mkdir()
        core = source / "fixture_core.sv"
        core.write_text(CORE)
        (config / "fixture.json").write_text(json.dumps({
            "files": [core.name], "top_module": "fixture_core",
            "interface": {"bus_type": "AXI-Lite", "memory_interface": "Single",
                          "decoupled_write_opt_in": True},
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
        processor = re.search(r"fixture_core\s+Processor\s*\((.*?)\);", wrapper, re.S)
        assert processor, "generated processor instance absent"
        for port, signal in {"clk_i": "clk_core", "rst_ni": "~rst_core"}.items():
            assert re.search(rf"\.{port}\s*\({re.escape(signal)}\)", processor[1])
        for port in ADAPTER_TO_CORE:
            assert re.search(rf"\.{port}\s*\({port}\)", processor[1]), (
                f"generated processor input {port} is not bound to adapter {port}"
            )
        assert wrapper.count("u_AXI4Lite_to_Wishbone (") == 1
        instance = re.search(r"AXI4Lite_to_Wishbone\s*#\((.*?)\)\s*"
                             r"u_AXI4Lite_to_Wishbone\s*\((.*?)\);", wrapper, re.S)
        assert instance, "generated core adapter instance absent"
        assert re.search(r"\.ADDR_WIDTH\s*\(32\)", instance[1])
        assert re.search(r"\.DATA_WIDTH\s*\(32\)", instance[1])
        assert instance[1].count(".DECOUPLED_WRITE_OPT_IN (1)") == 1
        assert wrapper.count(".DECOUPLED_WRITE_OPT_IN (1)") == 1
        assert re.search(r"\.wb_err_i\s*\(0\)\s*(?://[^\n]*)?\s*$", instance[2])
        (work / "tb.sv").write_text(BENCH)

        obj, rss = work / "obj", work / "peak-rss-kib.txt"
        command = ["/usr/bin/time", "-f", "%M", "-o", str(rss),
                   verilator, "--binary", "--timing", "--Wno-fatal", "-j", "1",
                   "-DSIMULATION", "--top-module", "tb", "--Mdir", str(obj),
                   str(work / "tb.sv"), str(output / "fixture.sv"), str(core),
                   str(ROOT / "internal/axi4lite_to_wishbone.sv")]
        print(f"scratch_root={work} compile_argv={json.dumps(command)}")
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
        assert "PUBLIC_SV_OPTIN_READ_FIRST_PASS" in run.stdout, run.stdout
        print(f"run_argv={json.dumps([str(obj / 'Vtb')])} {metrics}\n{run.stdout}")
