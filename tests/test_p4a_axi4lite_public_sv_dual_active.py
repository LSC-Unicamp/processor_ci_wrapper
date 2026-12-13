"""One generated SV dual-memory opt-in transaction per independent adapter."""

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from unittest import mock

import main
from test_p4a_axi4lite_generated_sv_dual_smoke import CHANNELS


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    "main.py": "0cdae95ff3c5a39be520548c0d291517bd0ef7b600799d6fe4af1d6ede906653",
    "core/make_wrapper.py": "522c30bad86476fcd88c756b37ee05f692249a0131653ccd2c2955c62137e2ca",
    "core/bus_defines.py": "e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5",
    "templates/wrapper_sv.j2": "dcec084933aec5fc3702c62f8e3cc2d21930a48ba5c4404b00bbb1751762a64e",
    "internal/axi4lite_to_wishbone.sv": "0299553c5a0c6541094b4519e1a7b06b793638bf9e5af0c03500a74080a07238",
}
PORTS = CHANNELS + tuple("DATA_" + name for name in CHANNELS)

CORE = r"""module fixture_core (
  input logic clk_i, rst_ni,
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
  int core_phase = 0;
  int data_phase = 0;
  int core_aw = 0, core_w = 0, core_b = 0;
  int data_aw = 0, data_w = 0, data_b = 0;
  bit reported = 0;
  assign AWADDR = 32'h00001040;
  assign AWPROT = 0;
  assign AWVALID = (core_phase == 0);
  assign WDATA = 32'h12345678;
  assign WSTRB = 4'hE;
  assign WVALID = (core_phase == 1);
  assign BREADY = (core_phase == 2);
  assign ARADDR = 0;
  assign ARPROT = 0;
  assign ARVALID = 0;
  assign RREADY = 0;
  assign DATA_AWADDR = 32'h00002080;
  assign DATA_AWPROT = 0;
  assign DATA_AWVALID = (data_phase == 0);
  assign DATA_WDATA = 32'h89ABCDEF;
  assign DATA_WSTRB = 4'h5;
  assign DATA_WVALID = (data_phase == 1);
  assign DATA_BREADY = (data_phase == 2);
  assign DATA_ARADDR = 0;
  assign DATA_ARPROT = 0;
  assign DATA_ARVALID = 0;
  assign DATA_RREADY = 0;

  always @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      core_phase <= 0; data_phase <= 0;
      core_aw <= 0; core_w <= 0; core_b <= 0;
      data_aw <= 0; data_w <= 0; data_b <= 0;
      reported <= 0;
    end else begin
      if (AWVALID && AWREADY) begin
        if (core_aw != 0) $fatal(1, "duplicate core AW");
        core_aw <= core_aw + 1;
      end
      if (WVALID && WREADY) begin
        if (core_w != 0) $fatal(1, "duplicate core W");
        core_w <= core_w + 1;
      end
      if (BVALID && BREADY) begin
        if (core_b != 0 || BRESP != 0) $fatal(1, "core B mismatch");
        core_b <= core_b + 1;
      end
      if (DATA_AWVALID && DATA_AWREADY) begin
        if (data_aw != 0) $fatal(1, "duplicate data AW");
        data_aw <= data_aw + 1;
      end
      if (DATA_WVALID && DATA_WREADY) begin
        if (data_w != 0) $fatal(1, "duplicate data W");
        data_w <= data_w + 1;
      end
      if (DATA_BVALID && DATA_BREADY) begin
        if (data_b != 0 || DATA_BRESP != 0) $fatal(1, "data B mismatch");
        data_b <= data_b + 1;
      end
      if (core_phase == 0 && AWREADY) core_phase <= 1;
      else if (core_phase == 1 && WREADY) core_phase <= 2;
      else if (core_phase == 2 && BVALID) core_phase <= 3;
      if (data_phase == 0 && DATA_AWREADY) data_phase <= 1;
      else if (data_phase == 1 && DATA_WREADY) data_phase <= 2;
      else if (data_phase == 2 && DATA_BVALID) data_phase <= 3;
      if (core_phase == 3 && data_phase == 3 && !reported) begin
        if (core_aw != 1 || core_w != 1 || core_b != 1 ||
            data_aw != 1 || data_w != 1 || data_b != 1)
          $fatal(1, "dual AXI handshake totals mismatch");
        $display("DUAL_PROCESSOR_DONE core=1/1/1 data=1/1/1");
        reported <= 1;
      end
    end
  end
endmodule
"""

BENCH = r"""module tb;
  logic clk = 0;
  logic rst_n = 0;
  logic core_cyc, core_stb, core_we, core_ack = 0;
  logic [3:0] core_sel;
  logic [31:0] core_addr, core_data_out;
  logic data_mem_cyc, data_mem_stb, data_mem_we, data_mem_ack = 0;
  logic [3:0] data_mem_sel;
  logic [31:0] data_mem_addr, data_mem_data_out;
  int core_samples = 0, data_samples = 0;
  int core_requests = 0, data_requests = 0;
  int core_acks = 0, data_acks = 0;
  logic [68:0] core_prior, data_prior;
  always #5 clk = ~clk;
  initial begin #12 rst_n = 1; end
  processorci_top dut (
    .sys_clk(clk), .rst_n(rst_n),
    .core_cyc(core_cyc), .core_stb(core_stb), .core_we(core_we),
    .core_sel(core_sel), .core_addr(core_addr),
    .core_data_out(core_data_out), .core_data_in(32'h0), .core_ack(core_ack),
    .data_mem_cyc(data_mem_cyc), .data_mem_stb(data_mem_stb),
    .data_mem_we(data_mem_we), .data_mem_sel(data_mem_sel),
    .data_mem_addr(data_mem_addr), .data_mem_data_out(data_mem_data_out),
    .data_mem_data_in(32'h0), .data_mem_ack(data_mem_ack)
  );
  always @(negedge clk) begin
    if (!rst_n) begin
      core_samples = 0; data_samples = 0;
      core_ack <= 0; data_mem_ack <= 0;
    end else begin
      core_ack <= 0; data_mem_ack <= 0;
      if (core_cyc && core_stb) begin
        if (core_samples == 0) begin
          if (core_requests != 0 || !core_we || core_addr != 32'h1040 ||
              core_data_out != 32'h12345678 || core_sel != 4'hE)
            $fatal(1, "core WB request mismatch");
          core_requests++;
          core_prior = {core_addr, core_we, core_data_out, core_sel};
        end else if ({core_addr, core_we, core_data_out, core_sel} != core_prior)
          $fatal(1, "core WB changed before ACK");
        core_samples++;
        if (core_samples > 2) $fatal(1, "core WB persisted after ACK");
        if (core_samples == 2) core_ack <= 1;
      end else core_samples = 0;
      if (data_mem_cyc && data_mem_stb) begin
        if (data_samples == 0) begin
          if (data_requests != 0 || !data_mem_we || data_mem_addr != 32'h2080 ||
              data_mem_data_out != 32'h89ABCDEF || data_mem_sel != 4'h5)
            $fatal(1, "data WB request mismatch");
          data_requests++;
          data_prior = {data_mem_addr, data_mem_we, data_mem_data_out, data_mem_sel};
        end else if ({data_mem_addr, data_mem_we, data_mem_data_out, data_mem_sel} != data_prior)
          $fatal(1, "data WB changed before ACK");
        data_samples++;
        if (data_samples > 2) $fatal(1, "data WB persisted after ACK");
        if (data_samples == 2) data_mem_ack <= 1;
      end else data_samples = 0;
    end
  end
  always @(posedge clk) begin
    if (rst_n && core_ack) begin
      if (!core_cyc || !core_stb) $fatal(1, "core ACK without request");
      core_acks++;
    end
    if (rst_n && data_mem_ack) begin
      if (!data_mem_cyc || !data_mem_stb) $fatal(1, "data ACK without request");
      data_acks++;
    end
  end
  initial begin
    #250;
    if (core_requests != 1 || data_requests != 1 ||
        core_acks != 1 || data_acks != 1 ||
        core_cyc || core_stb || data_mem_cyc || data_mem_stb)
      $fatal(1, "dual WB request/ACK totals mismatch");
    $display("DUAL_SINK_PASS core=1/1 data=1/1");
    $finish;
  end
endmodule
"""


def test_generated_dual_true_active_once():
    mem = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert mem and int(mem.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    verilator = shutil.which("verilator")
    assert verilator
    for relative, expected in PINS.items():
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected, relative
    with tempfile.TemporaryDirectory(prefix="p4a-sv-dual-active-", dir="/tmp") as scratch:
        work = Path(scratch)
        source, config, output = (work / name for name in ("source", "config", "output"))
        source.mkdir(); config.mkdir()
        core = source / "core.sv"
        core.write_text(CORE)
        (config / "fixture.json").write_text(json.dumps({
            "files": ["core.sv"], "top_module": "fixture_core",
            "interface": {"bus_type": "AXI-Lite", "memory_interface": "Dual",
                          "decoupled_write_opt_in": True},
            "connections": {name: name for name in PORTS},
        }))
        with mock.patch.object(main, "process_verilog", return_value=(
                CORE, [], [], [str(core)])), \
             mock.patch.object(main, "simulate_to_check"):
            main.build_wrapper(str(config), "fixture", 10, "unused", str(source),
                               str(output), False, False)
        wrapper = output / "fixture.sv"
        text = wrapper.read_text()
        assert text.count(".DECOUPLED_WRITE_OPT_IN (1)") == 2
        assert ".ACLK                 (DATA_ACLK)" not in text
        (work / "tb.sv").write_text(BENCH)
        rss = work / "rss-kib.txt"
        obj = work / "obj"
        argv = ["/usr/bin/time", "-f", "%M", "-o", str(rss), verilator,
                "--binary", "--timing", "--Wno-fatal", "-j", "1", "-DSIMULATION",
                "--top-module", "tb", "--Mdir", str(obj), str(work / "tb.sv"),
                str(wrapper), str(core), str(ROOT / "internal/axi4lite_to_wishbone.sv")]
        build = subprocess.run(argv, cwd=work, capture_output=True, text=True, timeout=90)
        metrics = lambda: (f"peak_rss_kib={rss.read_text().strip() if rss.exists() else 'unknown'} "
                           f"scratch_bytes={sum(p.stat().st_size for p in work.rglob('*') if p.is_file())}")
        assert build.returncode == 0, f"build {metrics()}\n{build.stdout}{build.stderr}"
        run = subprocess.run([str(obj / "Vtb")], cwd=work, capture_output=True,
                             text=True, timeout=5)
        assert run.returncode == 0, f"run {metrics()}\n{run.stdout}{run.stderr}"
        assert run.stdout.count("DUAL_PROCESSOR_DONE core=1/1/1 data=1/1/1") == 1, run.stdout
        assert "DUAL_SINK_PASS core=1/1 data=1/1" in run.stdout, run.stdout
        print(f"dual true active pass {metrics()} argv={argv!r}")
