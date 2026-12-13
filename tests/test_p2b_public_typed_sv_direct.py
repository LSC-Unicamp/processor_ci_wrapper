"""One public typed SV direct generation path with an independent lint oracle."""

import hashlib
import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

import main
from core.interface_plan import (
    ConnectionPlan, DirectBinding, InterfaceSpec, PortSpec, validate_direct_plan,
)


_PAIRS = (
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

_SOURCE = """`timescale 1ns / 1ps
module tiny_wb_cpu (
    input logic clk_i,
    input logic rst_i,
    output logic cyc_o,
    output logic stb_o,
    output logic we_o,
    output logic [3:0] sel_o,
    output logic [31:0] addr_o,
    output logic [31:0] wdata_o,
    input logic ack_i,
    input logic [31:0] rdata_i
);
    assign cyc_o = clk_i & ~rst_i & ~ack_i;
    assign stb_o = cyc_o;
    assign we_o = 1'b0;
    assign sel_o = 4'hf;
    assign addr_o = rdata_i;
    assign wdata_o = rdata_i;
endmodule
"""


def _inputs(tmp_path):
    source_root = tmp_path / 'source'
    source_root.mkdir()
    source = source_root / 'cpu.sv'
    source.write_text(_SOURCE)
    config_root = tmp_path / 'config'
    config_root.mkdir()
    (config_root / 'tiny.json').write_text(json.dumps({
        'files': ['cpu.sv'], 'top_module': 'tiny_wb_cpu',
        'interface': {'bus_type': 'Wishbone', 'memory_interface': 'Single'},
    }))
    wrapper = InterfaceSpec('interface-spec/v1', 'wishbone-classic', tuple(
        PortSpec(signal, direction, width, role)
        for signal, _, direction, width, role in _PAIRS
    ))
    plan = ConnectionPlan('connection-plan/v1', tuple(
        DirectBinding(signal, port) for signal, port, _, _, _ in _PAIRS
    ))
    selection = main.TypedSVDirectSelection(
        roles={port: role for _, port, _, _, role in _PAIRS},
        wrapper_spec=wrapper, plan=plan,
        expected_source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
    )
    return config_root, source_root, selection


def _build(tmp_path, config_root, source_root, selection):
    main.build_wrapper(
        config=str(config_root), processor='tiny', context=10, model='unused',
        processor_path=str(source_root), output=str(tmp_path / 'output'),
        convert=False, format=False, typed_sv_direct=selection,
    )


@pytest.mark.skipif(shutil.which('verilator') is None, reason='Verilator unavailable')
def test_public_typed_direct_observes_renders_lints_and_promotes(tmp_path):
    config_root, source_root, selection = _inputs(tmp_path)
    _build(tmp_path, config_root, source_root, selection)
    candidate = tmp_path / 'output' / 'tiny.sv'
    text = candidate.read_text()
    assert '.clk_i (clk_core)' in text
    assert '.addr_o (core_addr)' in text
    assert '.ack_i (core_ack)' in text
    assert 'module processorci_top' in text


def test_public_typed_direct_rejects_bad_pin_and_ambiguous_plan(tmp_path):
    config_root, source_root, selection = _inputs(tmp_path)
    output = tmp_path / 'output'
    output.mkdir()
    known_good = output / 'tiny.sv'
    known_good.write_text('known good\n')
    with pytest.raises(ValueError, match='SHA-256 pin mismatch'):
        _build(tmp_path, config_root, source_root,
               replace(selection, expected_source_sha256='0' * 64))
    assert known_good.read_text() == 'known good\n'

    config_file = config_root / 'tiny.json'
    original = config_file.read_text()
    config_file.write_text(original.replace('"files":', '"files": ["cpu.sv"], "files":', 1))
    with pytest.raises(ValueError, match='duplicate config key'):
        _build(tmp_path, config_root, source_root, selection)
    assert known_good.read_text() == 'known good\n'
    config_file.write_text(original)

    duplicate = replace(selection.plan, bindings=(
        *selection.plan.bindings, selection.plan.bindings[0],
    ))
    issues = validate_direct_plan(
        InterfaceSpec('interface-spec/v1', 'wishbone-classic', tuple(
            PortSpec(port, direction, width, role)
            for _, port, direction, width, role in _PAIRS
        )), selection.wrapper_spec, duplicate,
    )
    assert {'duplicate_core_port', 'duplicate_wrapper_signal'} <= {
        issue.code for issue in issues
    }
    with pytest.raises(ValueError, match='duplicate_core_port|duplicate_wrapper_signal'):
        _build(tmp_path, config_root, source_root,
               replace(selection, plan=duplicate))
    assert known_good.read_text() == 'known good\n'


def test_public_typed_direct_rejects_conflicting_route_before_config(tmp_path):
    _, source_root, selection = _inputs(tmp_path)
    with pytest.raises(ValueError, match='conflicts'):
        main.build_wrapper(
            config=str(tmp_path / 'missing'), processor='tiny', context=10,
            model='unused', processor_path=str(source_root),
            output=str(tmp_path / 'output'), convert=False, format=False,
            strict_mapping=True, typed_sv_direct=selection,
        )
    assert not (tmp_path / 'output').exists()
