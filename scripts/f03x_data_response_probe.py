"""Finite pinned F03x custom data response edge probe; one private GHDL build."""
from __future__ import annotations

import hashlib
import io
import json
import re
import subprocess
import tarfile
import tempfile
from pathlib import Path

from f03x_ack_response_probe import CONFIG, OVERLAY, RV, SOURCE, sha, run

ROOT = Path(__file__).resolve().parents[1]
IMAGE = ROOT / 'internal/memory.hex'
REPORT = ROOT / 'docs/f03x-data-response-2026-12-10.json'
EXPECTED = {
    'source_revision': 'c8d82f8b97530aabd5bd11cbb5dc4f0a9dee8a81',
    'config_sha256': '35a38a22094b2b1afae40c0203d4d2bb8cdce721ffe8f63e416e5163f8ec436f',
    'patch_sha256': '4298791209a68b4aa4b2287d4b37c827a44eb690cfcdd4b2d833736c643f52cf',
    'overlay_sha256': 'a7c6dec66126748d8a3a04d40edb3768ff78ac998d38037cd25f9f298a71a575',
    'image_sha256': '5adad510333a71b8b538f440db4f082579a40e8b06e678910994e4571344d5ec',
}

TB = r'''library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.env.all;
entity f03x_data_tb is generic (HOLD_DATA : boolean := false); end;
architecture test of f03x_data_tb is
 signal clk : std_logic := '0'; signal rst_n : std_logic := '0';
 signal cyc, stb, we, ack : std_logic := '0';
 signal sel : std_logic_vector(3 downto 0);
 signal addr, dout : std_logic_vector(31 downto 0);
 signal din : std_logic_vector(31 downto 0) := (others => '0');
 signal dcyc, dstb, dwe, dack : std_logic := '0';
 signal dsel : std_logic_vector(3 downto 0);
 signal daddr, ddout : std_logic_vector(31 downto 0);
 signal ddin : std_logic_vector(31 downto 0) := x"A5A55A5A";
 type image_t is array (0 to 7) of std_logic_vector(31 downto 0);
 constant image : image_t := (x"00500593",x"00000013",x"00000013",x"00000013",
                             x"02B02E23",x"00000013",x"00000013",x"00000013");
begin
 clk <= not clk after 5 ns;
 dut: entity work.processorci_top generic map (PIPELINED_WISHBONE => true)
 port map (sys_clk=>clk,rst_n=>rst_n,core_cyc=>cyc,core_stb=>stb,core_we=>we,
 core_sel=>sel,core_addr=>addr,core_data_out=>dout,core_data_in=>din,core_ack=>ack,
 data_mem_cyc=>dcyc,data_mem_stb=>dstb,data_mem_we=>dwe,data_mem_sel=>dsel,
 data_mem_addr=>daddr,data_mem_data_out=>ddout,data_mem_data_in=>ddin,data_mem_ack=>dack);
 process begin wait for 22 ns; rst_n <= '1'; wait; end process;
 process
   variable last_addr : std_logic_vector(31 downto 0) := (others => 'X');
   variable data_seen : boolean := false;
   variable hold_count : natural := 0;
   variable data_done : boolean := false;
   variable index : integer;
 begin
   loop
     wait until falling_edge(clk);
     ack <= '0'; dack <= '0';
     if rst_n = '1' and cyc = '1' and stb = '1' and addr /= last_addr then
       index := to_integer(unsigned(addr(4 downto 2)));
       if addr(31 downto 5) = (26 downto 0 => '0') and index < 8 then
         din <= image(index); ack <= '1'; last_addr := addr;
       end if;
     end if;
     if rst_n = '1' and dcyc = '1' and dstb = '1' and not data_seen then
       data_seen := true; hold_count := 0;
     end if;
     -- The first request has been granted; the response need not wait for
     -- data_req_o to remain asserted.
     if data_seen and not data_done then
       if HOLD_DATA and hold_count < 5 then
         hold_count := hold_count + 1;
       else
         dack <= '1'; data_done := true;
       end if;
     end if;
   end loop;
 end process;
 process
   variable n : natural := 0;
 begin
   loop
     wait until rising_edge(clk);
     wait for 1 ns;
     if n = 42 then stop; end if;
     n := n + 1;
   end loop;
 end process;
end architecture;'''

PINS = ('data_req_o', 'data_gnt_i', 'data_rvalid_i', 'data_rdata_i')
EXTERNAL = ('dcyc', 'dstb', 'dwe', 'dsel', 'daddr', 'ddout', 'dack', 'ddin', 'cyc', 'stb', 'addr', 'ack')


def parse_vcd(path: Path) -> dict:
    lines = path.read_text().splitlines()
    scale = re.search(r'\$timescale\s+(\d+)\s*(fs|ps|ns|us)\s+\$end', '\n'.join(lines[:3000]))
    if not scale:
        raise RuntimeError('VCD timescale missing')
    unit_fs = int(scale[1]) * {'fs': 1, 'ps': 1000, 'ns': 1000000, 'us': 1000000000}[scale[2]]
    names = {}; stack = []; start = 0
    for i, line in enumerate(lines):
        bits = line.split()
        if not bits: continue
        if bits[0] == '$scope': stack.append(bits[2])
        elif bits[0] == '$upscope': stack.pop()
        elif bits[0] == '$var': names['.'.join([*stack, bits[4].split('[')[0]])] = (bits[3], int(bits[2]))
        elif bits[0] == '$enddefinitions': start = i + 1; break
    chosen = {}
    for name in (*PINS, 'data_we_o', 'data_be_o', 'data_addr_o', 'data_wdata_o', *EXTERNAL):
        found = [(full, code, width) for full, (code, width) in names.items() if full.split('.')[-1] == name]
        if found:
            found.sort(key=lambda x: ('.dut.u_processor.' not in x[0] if name.startswith('data_') else '.dut.' not in x[0], len(x[0])))
            chosen[name] = found[0]
    times = [(n, phase, (4 if phase == 'pre' else 6) + n*10) for n in range(43) for phase in ('pre', 'post')]
    values = {}; samples = []; target = 0
    def snap(n, phase):
        row = {'edge': n, 'phase': phase}
        for name, (_, code, width) in chosen.items():
            raw = values.get(code, 'x'*width)
            row[name] = f'{int(raw,2):0{(width+3)//4}X}' if width > 1 and re.fullmatch('[01]+', raw) else raw.upper()
        samples.append(row)
    for line in lines[start:]:
        if line.startswith('#'):
            now = int(line[1:])
            while target < len(times) and times[target][2]*1000000//unit_fs < now:
                n, phase, _ = times[target]; snap(n, phase); target += 1
        elif line and line[0] in '01xXzZ': values[line[1:]] = line[0].lower()
        elif line.startswith('b'):
            parts = line.split()
            if len(parts) == 2: values[parts[1]] = parts[0][1:].lower()
    while target < len(times):
        n, phase, _ = times[target]; snap(n, phase); target += 1
    return {'timescale': f'{scale[1]} {scale[2]}', 'paths': {k:v[0] for k,v in chosen.items()}, 'samples': samples}


def classify(trace: dict, hold: bool) -> dict:
    paths = trace['paths']; rows = trace['samples']
    if any(p not in paths for p in (*PINS, *EXTERNAL, 'data_we_o', 'data_be_o', 'data_addr_o', 'data_wdata_o')):
        return {'status':'unavailable', 'reason':'required external or real core pin absent', 'missing':[p for p in (*PINS,*EXTERNAL,'data_we_o','data_be_o','data_addr_o','data_wdata_o') if p not in paths]}
    posts = [r for r in rows if r['phase'] == 'post']
    pre = {r['edge']:r for r in rows if r['phase'] == 'pre'}
    stores = [r for r in posts if r['dcyc'] == r['dstb'] == r['dwe'] == '1' and r['daddr'] == '0000003C']
    if not stores: return {'status':'unavailable', 'reason':'first 0x3c data store absent', 'selected_samples':posts[10:20]}
    first = stores[0]['edge']
    grant_edge = first + 1
    ack_edges = [r['edge'] for r in posts if r['edge'] >= first and r['dack'] == '1']
    ack_edge = ack_edges[0] if ack_edges else None
    window = range(first, min(first + 5, 43)) if hold else range(first, first + 1)
    checks = {'store_fields': all(stores[0][k] == v for k,v in {'dsel':'F','ddout':'00000005'}.items()),
              'accepted_grant_edge': grant_edge in pre and pre[grant_edge]['dcyc'] == pre[grant_edge]['dstb'] == pre[grant_edge]['data_req_o'] == pre[grant_edge]['data_gnt_i'] == '1' and all(pre[grant_edge][k] == stores[0][k] for k in ('dwe','dsel','daddr','ddout')),
              'core_store_fields': all(stores[0][k] == v for k,v in {'data_we_o':'1','data_be_o':'F','data_addr_o':'0000003C','data_wdata_o':'00000005'}.items()),
              'request_and_grant': stores[0]['data_req_o'] == stores[0]['data_gnt_i'] == '1',
              'one_external_ack': len(ack_edges) == 1,
              'registered_valid': ack_edge is not None and pre[ack_edge]['data_rvalid_i'] == '0' and posts[ack_edge]['data_rvalid_i'] == '1',
              'registered_data': ack_edge is not None and posts[ack_edge]['data_rdata_i'] == 'A5A55A5A',
              'response_clears': ack_edge is not None and ack_edge+1 < len(posts) and posts[ack_edge+1]['data_rvalid_i'] == '0',
              'distinct_later_fetch': any(r['edge'] > (ack_edge or first) and r['cyc'] == r['stb'] == '1' and r['addr'] == '00000014' for r in posts)}
    if hold:
        checks.update({'hold_no_ack': all(posts[n]['dack'] == '0' for n in window),
                       'hold_no_rvalid': all(posts[n]['data_rvalid_i'] == '0' for n in window),
                       'release_after_five_hold_cycles': ack_edge is not None and ack_edge >= first + 6})
    sample_edges = sorted(set([first-1, first, first+1, first+2, first+3, first+4, first+5, first+6, (ack_edge or first), (ack_edge or first)+1]))
    selected = [r for r in rows if r['edge'] in sample_edges and r['edge'] < 43]
    reason = 'distinct later fetch absent in bounded trace' if not checks['distinct_later_fetch'] else None
    status = 'passed' if all(checks.values()) else ('unavailable' if reason and all(v for k,v in checks.items() if k != 'distinct_later_fetch') else 'failed')
    return {'status':status, 'reason':reason,
            'first_store_edge':first, 'accepted_grant_edge':grant_edge, 'ack_edge':ack_edge, 'checks':checks,
            'selected_samples':selected}


def main() -> None:
    config = json.loads(CONFIG.read_text()); patch = RV / config['patch']
    revision = subprocess.check_output(['git','rev-parse','HEAD'],cwd=SOURCE,text=True).strip()
    pins = {'source_revision':revision,'config_sha256':sha(CONFIG),'patch_sha256':sha(patch),'overlay_sha256':sha(OVERLAY),'image_sha256':sha(IMAGE)}
    if pins != EXPECTED or len(config['files']) != 9:
        raise RuntimeError('frozen pin mismatch; GHDL not run')
    words = [int(x,16) for x in IMAGE.read_text().split()]
    if words[:8] != [0x00500593,0x13,0x13,0x13,0x02b02e23,0x13,0x13,0x13]:
        raise RuntimeError('image words differ from bounded testbench')
    selected = {p:sha(SOURCE/p) for p in config['files']}
    for p, digest in selected.items():
        if hashlib.sha256(subprocess.check_output(['git','show',f'{revision}:{p}'],cwd=SOURCE)).hexdigest() != digest:
            raise RuntimeError(f'source checkout drift: {p}')
    report = {'kind':'f03x-pinned-custom-data-response','status':'unavailable','pins':pins,
              'selected_source_sha256':selected,'reviewed_translation':{'PIPELINED_WISHBONE':True},
              'ghdl_version':subprocess.check_output(['ghdl','--version'],text=True).splitlines()[0],
              'testbench_sha256':hashlib.sha256(TB.encode()).hexdigest(), 'runs':[],
              'limits':'finite external pin response check only; no ISA retirement, generic protocol, physical storage, CFG-02, HDL-3C or M1 closure'}
    with tempfile.TemporaryDirectory(prefix='f03x-data-') as tmp:
        work = Path(tmp); source = work/'source'; source.mkdir()
        archive = subprocess.check_output(['git','archive','--format=tar',revision],cwd=SOURCE)
        with tarfile.open(fileobj=io.BytesIO(archive),mode='r:') as tf: tf.extractall(source,filter='data')
        overlay = work/'F03x.vhd'; overlay.write_bytes(OVERLAY.read_bytes())
        tb = work/'f03x_data_tb.vhd'; tb.write_text(TB)
        report['patch'] = run(['patch','-p1','-i',str(patch)],source,timeout=30)
        if report['patch']['returncode'] != 0: raise RuntimeError('private source patch failed')
        report['private_patched_source_sha256'] = {p:sha(source/p) for p in config['files']}
        flags = ['--std=08','--work=work','--workdir='+str(work),'-P'+str(work),'-frelaxed','-Wno-hide','-fsynopsys']
        report['compile'] = run(['ghdl','-i',*flags,*[str(source/p) for p in config['files']],str(overlay),str(tb)],work,timeout=120)
        if report['compile']['returncode'] == 0:
            report['elaborate'] = run(['ghdl','-m',*flags,'f03x_data_tb'],work,timeout=120)
        if report.get('elaborate',{}).get('returncode') == 0:
            for hold in (False,True):
                vcd = work/('hold.vcd' if hold else 'single.vcd')
                call = run(['ghdl','-r',*flags,'f03x_data_tb','-gHOLD_DATA='+str(hold).lower(),'--vcd='+str(vcd),'--stop-time=450ns'],work,timeout=120)
                result = {'scenario':'held_low_then_release' if hold else 'single_ack', 'command':call,
                          'pins':pins, 'private_patched_source_sha256':report['private_patched_source_sha256'],
                          'vcd_sha256':sha(vcd) if vcd.exists() else None}
                if vcd.exists() and call['returncode'] == 0:
                    trace = parse_vcd(vcd); result['vcd_paths'] = trace['paths']; result['edge_result'] = classify(trace,hold)
                    result['vcd_timescale'] = trace['timescale']
                else: result['edge_result'] = {'status':'unavailable','reason':'runtime or VCD unavailable'}
                report['runs'].append(result)
    if len(report['runs']) == 2:
        statuses = [r['edge_result']['status'] for r in report['runs']]
        report['status'] = 'passed' if statuses == ['passed','passed'] else 'failed' if 'failed' in statuses else 'unavailable'
    REPORT.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'report':str(REPORT),'status':report['status'],'run_statuses':[r['edge_result']['status'] for r in report['runs']]}))

if __name__ == '__main__': main()
