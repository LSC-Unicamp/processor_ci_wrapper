"""Independent Sail test-body flow and all SW effects for saved ACT I-sw."""

import copy
import gzip
import hashlib
import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from scripts.qualification.oracles.act_isw_sail_body import compare_body  # noqa: E402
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
WAIT_RUNS = {
    'fixed1-parity-rearm-drain': '2ccb3f4154334a1fd6cf87412b945f070bf3485af8fd40306263b9feb0530afd',
    'fixed2-parity-rearm-drain-logger': '458d0c6ca81475afa81eb2339ae074ce3418c9b760839a16858b28fd4f1fe88b',
    'fixed5-parity-rearm-drain': '484bb61eecdb1dd04a34996b6e8704c6884c5ce11e282b4632f8160be79d30e5',
    'seeded-baseline-a': 'dbd38778d81c20facf48c627795bcd2addd7fca25f1240db2fbdacecb17516bd',
    'seeded-baseline-b': '3e8deac5b9ecbb7d2b5424be96fb23a042e674158cb5af30d0b4034bbb9b6116',
    'seeded-alternate': '0872c8448e29f1f783dd3eb6f6ccd0ca05930cdd18ace59a35fa0cb6b33084fa',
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


@pytest.mark.parametrize('run,expected_sha', WAIT_RUNS.items())
def test_fixed_and_seeded_wait_runs_keep_the_independent_isw_body(run, expected_sha):
    assert hashlib.sha256(TRACE.read_bytes()).hexdigest() == PINS[TRACE]
    path = ROOT / f'docs/p1c-act-I-sw-00-{run}-2026-12-13.json.gz'
    data = path.read_bytes()
    assert hashlib.sha256(data).hexdigest() == expected_sha
    receipt = json.loads(gzip.decompress(data))
    assert receipt['status'] == 'captured_completion'
    assert receipt['validator_status'] == 'pass'
    assert receipt['wait_schedule']['first_mismatch'] is None
    assert compare_body(receipt, gzip.decompress(TRACE.read_bytes()).decode()) == {
        'body_instructions': 1087, 'body_stores': 97, 'first_mismatch': None}
