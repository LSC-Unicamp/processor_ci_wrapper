"""Opt-in two-job repeat for one public typed SV direct profile."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from dataclasses import replace
from unittest import mock

import pytest

import main
from core import hdl_process
from core.contract_json import contract_to_json
from core.interface_plan import ConnectionPlan, DirectBinding, InterfaceSpec, PortSpec


SOURCE = b'''`timescale 1ns / 1ps
module tiny_wb_cpu (
    input logic clk_i, input logic rst_i,
    output logic cyc_o, output logic stb_o, output logic we_o,
    output logic [3:0] sel_o,
    output logic [31:0] addr_o, output logic [31:0] wdata_o,
    input logic ack_i, input logic [31:0] rdata_i
);
    logic [1:0] state;
    always_ff @(posedge clk_i or posedge rst_i) begin
        if (rst_i) state <= 0;
        else if (state == 0) state <= 1;
        else if (state == 1 && ack_i) state <= 2;
    end
    assign cyc_o = state == 1;
    assign stb_o = cyc_o;
    assign we_o = cyc_o;
    assign sel_o = 4'hf;
    assign addr_o = 32'h3c;
    assign wdata_o = 32'h5;
endmodule
'''
CONFIG = b'{"files": ["cpu.sv"], "top_module": "tiny_wb_cpu", "interface": {"bus_type": "Wishbone", "memory_interface": "Single"}}'
PAIRS = (
    ('clk_core', 'clk_i', 'input', 1, 'clock'),
    ('rst_core', 'rst_i', 'input', 1, 'reset'),
    ('core_cyc', 'cyc_o', 'output', 1, 'unified'),
    ('core_stb', 'stb_o', 'output', 1, 'unified'),
    ('core_we', 'we_o', 'output', 1, 'unified'),
    ('core_sel', 'sel_o', 'output', 4, 'unified'),
    ('core_addr', 'addr_o', 'output', 32, 'unified'),
    ('core_data_out', 'wdata_o', 'output', 32, 'unified'),
    ('core_ack', 'ack_i', 'input', 1, 'unified'),
    ('core_data_in', 'rdata_i', 'input', 32, 'unified'),
)
SOURCE_SHA = '7a16706579f75ac319a5d1ba7b3549df5e175293007ad0840e103e28dc5de4fc'
CONFIG_SHA = 'e8751bbeff86d6e5e1de43787f674105933402f0cd101f6d2af57444e4957d25'
PLAN_SHA = 'c630b8e34adc78f1b34b5f1b8c17b93384a2836ea56404062f24d71cdf1cbc9a'
WRAPPER_SHA = '4a2f115a3d1fec05c370c1de4926d1d287238907b719b2e71744ef95e8e72043'
BAD_SOURCE = SOURCE.replace(b"32'h5;", b"32'h6;")
BAD_SOURCE_SHA = '1223870d83155e1a37971fd0e15c9c4438f47bbb445225d3b13f03846bef7c87'
VERILATOR_VERSION = 'Verilator 5.054 2026-11-01 rev v5.054'


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def selection() -> main.TypedSVDirectSelection:
    wrapper = InterfaceSpec('interface-spec/v1', 'wishbone-classic', tuple(
        PortSpec(signal, direction, width, role)
        for signal, _, direction, width, role in PAIRS
    ))
    plan = ConnectionPlan('connection-plan/v1', tuple(
        DirectBinding(signal, port) for signal, port, _, _, _ in PAIRS
    ))
    assert digest(contract_to_json(plan)) == PLAN_SHA
    return main.TypedSVDirectSelection(
        roles={port: role for _, port, _, _, role in PAIRS},
        wrapper_spec=wrapper, plan=plan, expected_source_sha256=SOURCE_SHA,
    )


def preflight() -> None:
    available = re.search(r'^MemAvailable:\s+(\d+)',
                          Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) >= 12 * 1024 * 1024
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    assert subprocess.check_output(['verilator', '--version'], text=True).strip() == VERILATOR_VERSION
    assert digest(SOURCE) == SOURCE_SHA
    assert digest(CONFIG) == CONFIG_SHA


def normalized(value: str, root: Path) -> str:
    value = value.replace(str(root), '{JOB}')
    value = re.sub(r'\.wrapper-typed-sv-[^/]+', '.wrapper-typed-sv-{ID}', value)
    value = re.sub(r'verilator-port-evidence-[^/]+', 'verilator-port-evidence-{ID}', value)
    return value


def run_once(root: Path) -> dict:
    preflight()
    root.mkdir()
    config, source, output, build = (root / name for name in
                                     ('config', 'source', 'output', 'build'))
    for directory in (config, source, output, build):
        directory.mkdir()
    (config / 'tiny.json').write_bytes(CONFIG)
    selected = source / 'cpu.sv'
    selected.write_bytes(SOURCE)
    picked = selection()
    commands = []
    original_run = subprocess.run

    def capture(argv, *args, **kwargs):
        result = original_run(argv, *args, **kwargs)
        commands.append({
            'argv': list(map(str, argv)),
            'normalized_argv': [normalized(str(arg), root) for arg in argv],
            'cwd': str(kwargs.get('cwd') or Path.cwd()),
            'normalized_cwd': normalized(str(kwargs.get('cwd') or Path.cwd()), root),
            'returncode': result.returncode,
        })
        return result

    started = time.monotonic()
    with mock.patch.object(subprocess, 'run', side_effect=capture):
        main.build_wrapper(str(config), 'tiny', 0, 'unused', str(source),
                           str(output), False, False, typed_sv_direct=picked)
        candidate = output / 'tiny.sv'
        assert digest(candidate.read_bytes()) == WRAPPER_SHA
        result = hdl_process.validate_wrapper_simulation(
            'tiny', [str(selected)], [], wrapper_path=candidate,
            build_dir=build, timeout=120,
        )
    assert result['status'] == 'pass', (result['status'], result['reason'])
    assert result['stage'] == 'runtime' and result['signature_found'] is True
    assert result['smoke_only'] is True
    assert digest(selected.read_bytes()) == SOURCE_SHA
    assert digest((config / 'tiny.json').read_bytes()) == CONFIG_SHA
    assert digest(candidate.read_bytes()) == WRAPPER_SHA
    assert all(command['returncode'] == 0 for command in commands)
    return {
        'source_sha256': SOURCE_SHA, 'config_sha256': CONFIG_SHA,
        'plan_sha256': PLAN_SHA, 'wrapper_sha256': WRAPPER_SHA,
        'elapsed_seconds': round(time.monotonic() - started, 3),
        'scratch_bytes': sum(path.stat().st_size for path in root.rglob('*') if path.is_file()),
        'validator': {key: result[key] for key in
                      ('status', 'stage', 'signature_found', 'smoke_only', 'reason')},
        'commands': commands,
    }


@pytest.mark.skipif(os.environ.get('P2C_TYPED_DIRECT_REPEAT') != '1',
                    reason='opt-in two-job Verilator generation and validator repeat')
def test_two_pinned_public_typed_direct_jobs(tmp_path):
    jobs = []
    report = {'wrapper_base': 'a4e2542', 'jobs': jobs}
    try:
        for index in range(2):
            jobs.append(run_once(tmp_path / f'job{index + 1}'))
    finally:
        path = os.environ.get('P2C_TYPED_DIRECT_REPEAT_REPORT')
        if path:
            Path(path).write_text(json.dumps(report, indent=2) + '\n')
    assert jobs[0]['wrapper_sha256'] == jobs[1]['wrapper_sha256'] == WRAPPER_SHA
    assert jobs[0]['source_sha256'] == jobs[1]['source_sha256'] == SOURCE_SHA
    assert jobs[0]['config_sha256'] == jobs[1]['config_sha256'] == CONFIG_SHA
    assert jobs[0]['plan_sha256'] == jobs[1]['plan_sha256'] == PLAN_SHA
    assert [[{key: call[key] for key in ('normalized_argv', 'normalized_cwd', 'returncode')}
             for call in job['commands']] for job in jobs[:1]] == [
        [{key: call[key] for key in ('normalized_argv', 'normalized_cwd', 'returncode')}
         for call in jobs[1]['commands']]]


@pytest.mark.skipif(os.environ.get('P2C_TYPED_STAGED_VALIDATION') != '1',
                    reason='opt-in positive and failing staged validator jobs')
def test_staged_validation_gates_promotion(tmp_path):
    records = []
    report = {'wrapper_base': '73017d1', 'jobs': records}
    known_good = None
    try:
        for label, contents, expected_source_sha in (
                ('positive', SOURCE, SOURCE_SHA),
                ('signature_failure', BAD_SOURCE, BAD_SOURCE_SHA)):
            preflight()
            root = tmp_path / label
            config, source, output = (root / name for name in ('config', 'source', 'output'))
            for directory in (config, source, output):
                directory.mkdir(parents=True, exist_ok=True)
            (config / 'tiny.json').write_bytes(CONFIG)
            selected = source / 'cpu.sv'
            selected.write_bytes(contents)
            assert digest(contents) == expected_source_sha
            output_file = output / 'tiny.sv'
            prior = b'previous selected wrapper\n' if known_good is None else known_good + b'\n// reviewed prior\n'
            output_file.write_bytes(prior)
            picked = replace(selection(), expected_source_sha256=expected_source_sha)
            commands = []
            verdicts = []
            original_run = subprocess.run
            original_validate = main.validate_wrapper_simulation

            def capture(argv, *args, **kwargs):
                result = original_run(argv, *args, **kwargs)
                scratch_after_call = sum(
                    path.stat().st_size for path in root.rglob('*') if path.is_file()
                )
                commands.append({
                    'argv': list(map(str, argv)),
                    'normalized_argv': [normalized(str(arg), root) for arg in argv],
                    'cwd': str(kwargs.get('cwd') or Path.cwd()),
                    'normalized_cwd': normalized(str(kwargs.get('cwd') or Path.cwd()), root),
                    'returncode': result.returncode,
                    'scratch_bytes_after_call': scratch_after_call,
                })
                return result

            def observe_validate(*args, **kwargs):
                verdict = original_validate(*args, **kwargs)
                verdicts.append({key: verdict[key] for key in
                                 ('status', 'stage', 'signature_found', 'smoke_only', 'reason')})
                return verdict

            started = time.monotonic()
            with mock.patch.object(subprocess, 'run', side_effect=capture), \
                 mock.patch.object(main, 'validate_wrapper_simulation', side_effect=observe_validate):
                if label == 'positive':
                    main.build_wrapper(str(config), 'tiny', 0, 'unused', str(source),
                                       str(output), False, False, typed_sv_direct=picked,
                                       typed_sv_direct_validate=True)
                else:
                    with pytest.raises(RuntimeError, match='typed_sv_direct staged validation failed'):
                        main.build_wrapper(str(config), 'tiny', 0, 'unused', str(source),
                                           str(output), False, False, typed_sv_direct=picked,
                                           typed_sv_direct_validate=True)
            if label == 'positive':
                assert verdicts[0]['status'] == 'pass'
                assert digest(output_file.read_bytes()) == WRAPPER_SHA
                known_good = output_file.read_bytes()
            else:
                assert verdicts[0]['status'] != 'pass'
                assert output_file.read_bytes() == prior
            assert digest(selected.read_bytes()) == expected_source_sha
            assert digest((config / 'tiny.json').read_bytes()) == CONFIG_SHA
            records.append({
                'label': label, 'source_sha256': expected_source_sha,
                'config_sha256': CONFIG_SHA, 'plan_sha256': PLAN_SHA,
                'prior_sha256': digest(prior), 'output_sha256': digest(output_file.read_bytes()),
                'elapsed_seconds': round(time.monotonic() - started, 3),
                'retained_scratch_bytes': sum(
                    path.stat().st_size for path in root.rglob('*') if path.is_file()
                ),
                'sampled_peak_scratch_bytes': max(
                    call['scratch_bytes_after_call'] for call in commands
                ),
                'validator': verdicts[0], 'commands': commands,
            })
    finally:
        path = os.environ.get('P2C_TYPED_STAGED_VALIDATION_REPORT')
        if path:
            Path(path).write_text(json.dumps(report, indent=2) + '\n')
    assert len(records) == 2
