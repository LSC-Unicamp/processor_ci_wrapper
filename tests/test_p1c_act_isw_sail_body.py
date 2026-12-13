"""Independent Sail test-body flow and all SW effects for saved ACT I-sw."""

import copy
import gzip
import hashlib
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from p1c_act_isw_sail_body import compare_body  # noqa: E402
from test_p1c_act_isw_case_oracle import inputs, run  # noqa: E402


TRACE = ROOT / 'docs/p1c-act-I-sw-sail-body-trace-2026-12-13.gz'
REFERENCE = Path('/home/gabcro/Code/Processor_CI/processor_ci_tests/build/act4-cv32e40s')
ELF = REFERENCE / 'upstream_work/processorci-cv32e40s-rv32imc/elfs/rv32i/I/I-sw-00.elf'
CONFIG = REFERENCE / 'dut_config/sail.json'
SAIL = Path('/home/gabcro/.local/processorci-sail-0.13.1/bin/sail_riscv_sim')
PINS = {
    TRACE: '09ae32255a8d50adcd7d4d12cacc69b91c8327bd78e81a0058b162b1d718f606',
    ELF: '78173623bd377eee28f28ac3652b66f87003d8949e3356d1231f89644142420c',
    CONFIG: 'd71237d9e72e2d56b2bf15c3e7a636d2a7b83a1b73260176b638b687e86a61d0',
    SAIL: 'b83c230eb252d31648dd805be2fc5e1ab5951c57992d7df30818b0cd8a6c6f05',
}


def test_isw_body_matches_independent_sail_flow_and_all_97_stores():
    for path, expected in PINS.items():
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected
    raw = gzip.decompress(TRACE.read_bytes())
    assert hashlib.sha256(raw).hexdigest() == (
        'ecd07488a26457aaa77509394c2613906ddd1be5073e120de22f7789a72bf752')
    trace = raw.decode()
    pinned = inputs()
    assert run(pinned)['status'] == 'directed_saved'
    receipt = json.loads(gzip.decompress(pinned[5]))
    assert compare_body(receipt, trace) == {
        'body_instructions': 1087, 'body_stores': 97, 'first_mismatch': None}

    wrong_path = copy.deepcopy(receipt)
    first = next(i for i, row in enumerate(wrong_path['retired'])
                 if row['pc'] == '00000090')
    wrong_path['retired'][first + 1]['pc'] = '00000098'
    assert compare_body(wrong_path, trace)['first_mismatch']['kind'] == 'body_pc_or_trap'

    wrong_store = copy.deepcopy(receipt)
    order = wrong_store['retired'][first]['order']
    next(row for row in wrong_store['retired_mem_writes']
         if row['order'] == order)['value'] = '85091f06'
    assert compare_body(wrong_store, trace)['first_mismatch']['kind'] == 'body_store'

    missing_step = copy.deepcopy(receipt)
    del missing_step['retired'][first + 1]
    assert compare_body(missing_step, trace)['first_mismatch']['kind'] == 'body_length'
