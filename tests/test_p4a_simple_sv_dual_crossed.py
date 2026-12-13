"""Selected generated simple SV AXI4 Dual crossed core-read/DATA-write case."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

from test_p4a_axi4lite_public_sv_dual_error_opposite import opposite_bench, opposite_core
from test_p4a_simple_sv_dual_public_accepted import ADAPTER, CORE_CHANNELS, render


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    'main.py': '0cdae95ff3c5a39be520548c0d291517bd0ef7b600799d6fe4af1d6ede906653',
    'core/make_wrapper.py': '522c30bad86476fcd88c756b37ee05f692249a0131653ccd2c2955c62137e2ca',
    'core/bus_defines.py': 'e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5',
    'templates/wrapper_sv.j2': 'dcec084933aec5fc3702c62f8e3cc2d21930a48ba5c4404b00bbb1751762a64e',
    'internal/axi4_to_wishbone.sv':
        '2be27a74afcb64d0a150ff35c9b649f64c1219aa7a92dcbbb233d0516779c5e6',
    'tests/test_p4a_simple_sv_dual_public_accepted.py':
        '8d6997308b3abef39acd94ec65a64fa5d212e620f65f89f2f19c8892e48fc9fd',
    'tests/test_p4a_axi4lite_public_sv_dual_error_opposite.py':
        'd23015c406e0ed54b040f9a3df2fc680d9ce69101569340d1ed1d1d56962bae5',
}
RECEIPT_SHA = '7796ae0b937e0ad469bdcec4b83593b45a417b28bce8b6aedbce72223087b11e'
RECEIPT_SOURCE_PINS = {
    'main.py': '36af303f61ff0552a2e0a3c678f8fe9101c278e2a05c8f339afe6834a26d097b',
    'core/make_wrapper.py': 'f90e1973ed4f89c438ae1f7b62ab425fbf8c555afec510c1a8b053dfc91aee5d',
    'core/bus_defines.py': 'e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5',
    'templates/wrapper_sv.j2': 'dcec084933aec5fc3702c62f8e3cc2d21930a48ba5c4404b00bbb1751762a64e',
    'internal/axi4_to_wishbone.sv':
        '2be27a74afcb64d0a150ff35c9b649f64c1219aa7a92dcbbb233d0516779c5e6',
    'tests/test_p4a_simple_sv_dual_public_accepted.py':
        '0f3e4e73bfc8a236e5d00826b98714d3bd1ac8a7d26faf7a8b4fa4f48ea3c124',
    'tests/test_p4a_axi4lite_public_sv_dual_error_opposite.py':
        '139bfec5562db6979af32a167625f4eaa5dc11094bc7db3ff0d468981f50f8d2',
}


def _replace_once(source: str, old: str, new: str) -> str:
    assert source.count(old) == 1, old
    return source.replace(old, new, 1)


def crossed_core() -> str:
    source = opposite_core()
    source = source.replace("2'b10", '0')
    for old, new in (
        ('output logic [2:0] AWPROT,', 'output logic [3:0] AWID,'),
        ('output logic [2:0] ARPROT,', 'output logic [3:0] ARID,'),
        ('input logic [1:0] BRESP,', 'input logic [3:0] BID, input logic [1:0] BRESP,'),
        ('input logic [31:0] RDATA,', 'input logic [3:0] RID, input logic [31:0] RDATA,'),
        ('output logic [2:0] DATA_AWPROT,', 'output logic [3:0] DATA_AWID,'),
        ('output logic [2:0] DATA_ARPROT,', 'output logic [3:0] DATA_ARID,'),
        ('input logic [1:0] DATA_BRESP,',
         'input logic [3:0] DATA_BID, input logic [1:0] DATA_BRESP,'),
        ('input logic [31:0] DATA_RDATA,',
         'input logic [3:0] DATA_RID, input logic [31:0] DATA_RDATA,'),
        ('assign AWPROT = 0;', "assign AWID = 4'h5;"),
        ('assign ARPROT = 0;', "assign ARID = 4'h1;"),
        ('assign DATA_AWPROT = 0;', "assign DATA_AWID = 4'h2;"),
        ('assign DATA_ARPROT = 0;', "assign DATA_ARID = 4'h3;"),
        ("assign DATA_AWADDR = 32'h00001040;", "assign DATA_AWADDR = 32'h00002080;"),
    ):
        source = _replace_once(source, old, new)
    source = source.replace('RRESP != 0', "RID != 4'h1 || RRESP != 0")
    source = source.replace('DATA_BRESP != 0', "DATA_BID != 4'h2 || DATA_BRESP != 0")
    for name in sorted(CORE_CHANNELS, key=len, reverse=True):
        source = re.sub(rf'\bDATA_{name}\b', f'DATA_AXI_{name}', source)
        source = re.sub(rf'\b{name}\b', f'AXI_{name}', source)
    assert 'AWPROT' not in source and 'ARPROT' not in source
    assert source.count("AXI_RID != 4'h1") == 3
    assert source.count("DATA_AXI_BID != 4'h2") == 3
    return source.replace('DUAL_ERROR_OPPOSITE_PROCESSOR_DONE',
                          'SIMPLE_AXI_DUAL_CROSSED_PROCESSOR_DONE')


def crossed_bench() -> str:
    source = opposite_bench()
    source = source.replace(', core_err = 0', '').replace(', data_mem_err = 0', '')
    source = source.replace(', .core_err(core_err)', '')
    source = source.replace(',\n    .data_mem_err(data_mem_err)', '')
    source = source.replace('      core_err <= 0; data_mem_err <= 0;\n', '')
    source = source.replace(' core_err <= 1;', '')
    source = source.replace(' data_mem_err <= 1;', '')
    source = source.replace('    if (rst_n && core_err && !core_ack) $fatal(1, "orphan core error");\n', '')
    source = source.replace('    if (rst_n && data_mem_err && !data_mem_ack) $fatal(1, "orphan data error");\n', '')
    source = _replace_once(source, "data_mem_addr != 32'h1040",
                           "data_mem_addr != 32'h2080")
    source = _replace_once(source,
                           'if (core_requests != 0 || core_we || core_addr',
                           'if (dut.Processor.core_ar != 1 || core_requests != 0 ||\n'
                           '              core_we || core_addr')
    source = _replace_once(source,
                           'if (data_requests != 0 || !data_mem_we || data_mem_addr',
                           'if (dut.Processor.data_aw != 1 || dut.Processor.data_w != 1 ||\n'
                           '              data_requests != 0 || !data_mem_we || data_mem_addr')
    assert 'core_err' not in source and 'data_mem_err' not in source
    return source.replace('DUAL_ERROR_OPPOSITE_SINK_PASS',
                          'SIMPLE_AXI_DUAL_CROSSED_SINK_PASS')


def test_crossed_fixture_and_source_pins(tmp_path: Path):
    for name, digest in PINS.items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest, name
    core_text, bench_text = crossed_core(), crossed_bench()
    assert "assign AXI_ARADDR = 32'h00001040;" in core_text
    assert "assign DATA_AXI_AWADDR = 32'h00002080;" in core_text
    assert "DATA_AXI_BID != 4'h2" in core_text
    assert "AXI_RID != 4'h1" in core_text
    assert "data_mem_data_out != 32'h89ABCDEF || data_mem_sel != 4'h5" in bench_text
    core, wrapper = render(tmp_path / 'selected', True, core_override=core_text)
    assert core.read_text() == core_text
    assert wrapper.read_text().count('.ACCEPTED_HANDSHAKE_OPT_IN (1)') == 2
    assert '.WB_ACK               (core_ack),' not in wrapper.read_text()
    assert '.WB_ACK               (data_mem_ack),' not in wrapper.read_text()


def test_saved_crossed_receipt():
    path = ROOT / 'docs/p4a-simple-sv-dual-crossed-2026-12-13.json'
    assert hashlib.sha256(path.read_bytes()).hexdigest() == RECEIPT_SHA
    record = json.loads(path.read_text())
    assert record['source_pins'] == RECEIPT_SOURCE_PINS
    for name, digest in PINS.items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest, name
    assert record['wrapper_sha256'] == (
        'a94272cb61bbd199800f024c0ed7a1b9640e3ccf8ccc4802404c562ed18c7efd')
    assert [call['returncode'] for call in record['calls']] == [0, 0]
    result = record['calls'][1]['stdout']
    assert result.count('SIMPLE_AXI_DUAL_CROSSED_PROCESSOR_DONE core_ar/r=1/1 data_aw/w/b=1/1/1') == 1
    assert result.count('SIMPLE_AXI_DUAL_CROSSED_SINK_PASS core_read=1/1 data_write=1/1 overlap=1') == 1


def test_crossed_generated_dual_once(tmp_path: Path):
    test_crossed_fixture_and_source_pins(tmp_path / 'preflight')
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    verilator = shutil.which('verilator')
    assert verilator
    core, wrapper = render(tmp_path / 'selected', True, core_override=crossed_core())
    bench = tmp_path / 'tb.sv'
    bench.write_text(crossed_bench())
    obj = tmp_path / 'obj'
    compile_argv = [verilator, '--binary', '--timing', '--Wno-fatal', '-j', '1',
                    '-DSIMULATION', '--top-module', 'tb', '--Mdir', str(obj),
                    str(bench), str(wrapper), str(core), str(ADAPTER)]
    record = {'source_pins': {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                              for name in PINS},
              'core_sha256': hashlib.sha256(core.read_bytes()).hexdigest(),
              'wrapper_sha256': hashlib.sha256(wrapper.read_bytes()).hexdigest(),
              'bench_sha256': hashlib.sha256(bench.read_bytes()).hexdigest(),
              'calls': []}
    for index, argv in enumerate((compile_argv, [str(obj / 'Vtb')])):
        metric = tmp_path / f'time_{index}.txt'
        result = subprocess.run(['/usr/bin/time', '-f', 'elapsed_s=%e peak_rss_kib=%M',
                                 '-o', str(metric), *argv], cwd=tmp_path,
                                capture_output=True, text=True,
                                timeout=120 if index == 0 else 15)
        record['calls'].append({
            'argv': argv, 'returncode': result.returncode,
            'time': metric.read_text().strip() if metric.exists() else '',
            'stdout': result.stdout[-6000:], 'stderr': result.stderr[-4000:],
            'scratch_bytes': sum(p.stat().st_size for p in tmp_path.rglob('*') if p.is_file()),
        })
        (tmp_path / 'receipt.json').write_text(json.dumps(record, indent=2) + '\n')
        assert result.returncode == 0, record
    assert 'SIMPLE_AXI_DUAL_CROSSED_PROCESSOR_DONE core_ar/r=1/1 data_aw/w/b=1/1/1' in result.stdout
    assert 'SIMPLE_AXI_DUAL_CROSSED_SINK_PASS core_read=1/1 data_write=1/1 overlap=1' in result.stdout
