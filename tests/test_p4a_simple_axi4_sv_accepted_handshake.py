"""Default legacy ordering and bounded accepted-handshake simple AXI4 option."""

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / 'internal/axi4_to_wishbone.sv'
EXPECTED_SHA = '38a177241810e0a5bf231b3128834aff6315f396408e19fd1c350730c431255d'

BENCH = r"""
module case_legacy(output bit done);
  logic clk=0, rst_n=0, awvalid=0, wvalid=0;
  logic awready, wready, bvalid, arready, rvalid;
  logic [3:0] bid, rid, wb_sel;
  logic [1:0] bresp, rresp;
  logic [31:0] rdata, wb_addr, wb_wdata;
  logic wb_cyc, wb_stb, wb_we;
  int aw_count=0, w_count=0, requests=0;
  axi4_to_wishbone_simple dut (
    .clk(clk), .rst_n(rst_n), .AXI_AWID(4'h5), .AXI_AWADDR(32'h1000),
    .AXI_AWVALID(awvalid), .AXI_AWREADY(awready),
    .AXI_WDATA(32'hA1B2C3D4), .AXI_WSTRB(4'hD),
    .AXI_WVALID(wvalid), .AXI_WREADY(wready),
    .AXI_BID(bid), .AXI_BRESP(bresp), .AXI_BVALID(bvalid), .AXI_BREADY(1'b0),
    .AXI_ARID(4'h0), .AXI_ARADDR(32'h0), .AXI_ARVALID(1'b0), .AXI_ARREADY(arready),
    .AXI_RID(rid), .AXI_RDATA(rdata), .AXI_RRESP(rresp),
    .AXI_RVALID(rvalid), .AXI_RREADY(1'b0),
    .WB_CYC(wb_cyc), .WB_STB(wb_stb), .WB_WE(wb_we),
    .WB_ADDR(wb_addr), .WB_WDATA(wb_wdata), .WB_SEL(wb_sel),
    .WB_RDATA(32'h0), .WB_ACK(1'b0)
  );
  always @(posedge clk) if (rst_n) begin
    if (awvalid && awready) aw_count++;
    if (wvalid && wready) w_count++;
  end
  always @(negedge clk) if (rst_n && wb_cyc && wb_stb && requests==0) begin
    if (aw_count!=0 || w_count!=0 || !wb_we || wb_addr!=32'h1000 ||
        wb_wdata!=32'hA1B2C3D4 || wb_sel!=4'hD)
      $fatal(1,"legacy first request was not the pinned early write");
    requests++;
  end
  task automatic tick;
    #5 clk=1; #1; #4 clk=0; #1;
  endtask
  initial begin
    tick(); rst_n=1; awvalid=1; wvalid=1;
    tick();
    if (requests!=1 || aw_count!=0 || w_count!=0)
      $fatal(1,"legacy early-request count mismatch");
    $display("LEGACY_EARLY requests=1 aw=0 w=0");
    done=1;
  end
endmodule

module case_selected(output bit done);
  logic clk=0, rst_n=0, awvalid=0, wvalid=0, arvalid=0;
  logic bready=0, rready=0, wb_ack=0;
  logic awready, wready, bvalid, arready, rvalid;
  logic [3:0] bid, rid, wb_sel;
  logic [1:0] bresp, rresp;
  logic [31:0] rdata, wb_addr, wb_wdata, wb_rdata=0;
  logic wb_cyc, wb_stb, wb_we;
  int aw_count=0, w_count=0, ar_count=0, b_count=0, r_count=0;
  int requests=0, acks=0, samples=0;
  logic [68:0] held_request;
  axi4_to_wishbone_simple #(.ACCEPTED_HANDSHAKE_OPT_IN(1'b1)) dut (
    .clk(clk), .rst_n(rst_n), .AXI_AWID(4'h5), .AXI_AWADDR(32'h1000),
    .AXI_AWVALID(awvalid), .AXI_AWREADY(awready),
    .AXI_WDATA(32'hA1B2C3D4), .AXI_WSTRB(4'hD),
    .AXI_WVALID(wvalid), .AXI_WREADY(wready),
    .AXI_BID(bid), .AXI_BRESP(bresp), .AXI_BVALID(bvalid), .AXI_BREADY(bready),
    .AXI_ARID(4'h3), .AXI_ARADDR(32'h2000),
    .AXI_ARVALID(arvalid), .AXI_ARREADY(arready),
    .AXI_RID(rid), .AXI_RDATA(rdata), .AXI_RRESP(rresp),
    .AXI_RVALID(rvalid), .AXI_RREADY(rready),
    .WB_CYC(wb_cyc), .WB_STB(wb_stb), .WB_WE(wb_we),
    .WB_ADDR(wb_addr), .WB_WDATA(wb_wdata), .WB_SEL(wb_sel),
    .WB_RDATA(wb_rdata), .WB_ACK(wb_ack)
  );
  always @(posedge clk) if (rst_n) begin
    if (awvalid && awready) aw_count++;
    if (wvalid && wready) w_count++;
    if (arvalid && arready) ar_count++;
    if (bvalid && bready) b_count++;
    if (rvalid && rready) r_count++;
    if (wb_ack) begin
      if (!(wb_cyc && wb_stb)) $fatal(1,"ACK without request");
      acks++;
    end
  end
  always @(negedge clk) begin
    if (!rst_n) begin samples=0; wb_ack=0; end
    else if (wb_cyc && wb_stb) begin
      if (samples==0) begin
        held_request={wb_addr,wb_we,wb_wdata,wb_sel};
        if (requests==0) begin
          if (aw_count!=1 || w_count!=1 || ar_count!=0 || !wb_we ||
              wb_addr!=32'h1000 || wb_wdata!=32'hA1B2C3D4 || wb_sel!=4'hD)
            $fatal(1,"write launched before accepted AW/W or wrong fields");
        end else if (requests==1) begin
          if (ar_count!=1 || wb_we || wb_addr!=32'h2000)
            $fatal(1,"read launched before accepted AR or wrong fields");
        end else $fatal(1,"duplicate WB request");
        requests++;
      end else if ({wb_addr,wb_we,wb_wdata,wb_sel} !== held_request)
        $fatal(1,"WB request changed before ACK");
      samples++;
      if (samples>2) $fatal(1,"WB request persisted after ACK");
      if (samples==2) begin
        if (!wb_we) wb_rdata=32'hC0FFEE12;
        wb_ack=1;
      end
    end else begin
      if (samples>0 && samples!=2) $fatal(1,"request withdrawn before ACK");
      samples=0; wb_ack=0;
    end
  end
  task automatic tick;
    #5 clk=1; #1; #4 clk=0; #1;
  endtask
  initial begin
    tick(); rst_n=1;
    if ($test$plusargs("w_first")) begin
      wvalid=1; tick();
      if (aw_count!=0 || w_count!=1 || requests!=0 || wb_cyc)
        $fatal(1,"W-only phase launched WB");
      wvalid=0; awvalid=1; tick();
      if (aw_count!=1 || w_count!=1 || requests!=1 || !wb_cyc)
        $fatal(1,"W-first AW acceptance did not launch one WB write");
      awvalid=0;
    end else begin
      awvalid=1; tick();
      if (aw_count!=1 || w_count!=0 || requests!=0 || wb_cyc)
        $fatal(1,"AW-only phase launched WB");
      awvalid=0; wvalid=1; tick();
      if (aw_count!=1 || w_count!=1 || requests!=1 || !wb_cyc)
        $fatal(1,"separate W acceptance did not launch one WB write");
      wvalid=0;
    end
    tick();
    if (acks!=0 || bvalid) $fatal(1,"B response before delayed ACK");
    tick();
    if (acks!=1 || !bvalid || bid!=4'h5 || bresp!=0)
      $fatal(1,"write ACK/response mismatch");
    tick();
    if (!bvalid || b_count!=0) $fatal(1,"BVALID not held");
    bready=1; tick(); bready=0;
    if (b_count!=1 || bvalid) $fatal(1,"B response not consumed once");
    arvalid=1; tick(); arvalid=0;
    if (ar_count!=1 || requests!=2 || !wb_cyc)
      $fatal(1,"AR acceptance did not launch one read");
    tick();
    if (acks!=1 || rvalid) $fatal(1,"R response before delayed ACK");
    tick();
    if (acks!=2 || !rvalid || rid!=4'h3 || rdata!=32'hC0FFEE12)
      $fatal(1,"read ACK/response mismatch");
    tick();
    if (!rvalid || r_count!=0 || rdata!=32'hC0FFEE12)
      $fatal(1,"RVALID/data not held");
    rready=1; tick();
    if (r_count!=1 || rvalid || requests!=2 || acks!=2 ||
        aw_count!=1 || w_count!=1 || ar_count!=1 || b_count!=1)
      $fatal(1,"selected final counts mismatch");
    $display("SELECTED_ACCEPTED aw=1 w=1 ar=1 wb=2 ack=2 b=1 r=1");
    done=1;
  end
endmodule

module tb;
  bit old_done, selected_done;
  case_legacy old_case(.done(old_done));
  case_selected selected_case(.done(selected_done));
  initial begin
    #200 $fatal(1,"bounded watchdog");
  end
  initial begin
    wait(old_done && selected_done);
    $display("SV_SIMPLE_AXI_ACCEPTED_HANDSHAKE_PASS");
    $finish;
  end
endmodule
"""


def probe_simple_sv_axi4_accepted_handshake_once(tmp_path: Path):
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == EXPECTED_SHA
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    verilator = shutil.which('verilator')
    assert verilator
    bench = tmp_path / 'tb.sv'
    bench.write_text(BENCH)
    obj = tmp_path / 'obj'
    command = [verilator, '--binary', '--timing', '-j', '1', '--top-module', 'tb',
               '--Wno-fatal', '--Mdir', str(obj), str(bench), str(ADAPTER)]
    metric = tmp_path / 'compile.time'
    build = subprocess.run(['/usr/bin/time', '-f', 'elapsed_s=%e peak_rss_kib=%M',
                            '-o', str(metric), *command], cwd=tmp_path,
                           capture_output=True, text=True, timeout=120)
    record = {'source_sha256': EXPECTED_SHA, 'argv': command,
              'build_returncode': build.returncode,
              'build_time': metric.read_text().strip() if metric.exists() else '',
              'build_stderr_tail': build.stderr[-2000:]}
    (tmp_path / 'receipt.json').write_text(json.dumps(record, indent=2) + '\n')
    assert build.returncode == 0, record
    for option in ((), ('+w_first',)):
        argv = [str(obj / 'Vtb'), *option]
        run = subprocess.run(argv, cwd=tmp_path,
                             capture_output=True, text=True, timeout=10)
        record.setdefault('runs', []).append({'argv': argv, 'returncode': run.returncode,
                                               'stdout': run.stdout, 'stderr': run.stderr})
        (tmp_path / 'receipt.json').write_text(json.dumps(record, indent=2) + '\n')
        assert run.returncode == 0, record
        assert 'LEGACY_EARLY requests=1 aw=0 w=0' in run.stdout
        assert 'SELECTED_ACCEPTED aw=1 w=1 ar=1 wb=2 ack=2 b=1 r=1' in run.stdout
        assert 'SV_SIMPLE_AXI_ACCEPTED_HANDSHAKE_PASS' in run.stdout
    record['scratch_bytes'] = sum(p.stat().st_size for p in tmp_path.rglob('*') if p.is_file())
    (tmp_path / 'receipt.json').write_text(json.dumps(record, indent=2) + '\n')
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == EXPECTED_SHA
