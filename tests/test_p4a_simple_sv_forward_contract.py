"""Pure public-route contract for selected simple SV AXI4 request ports."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from test_p4a_simple_sv_public_accepted import (
    CHANNELS, render as render_single, source_core as single_core,
)
from test_p4a_simple_sv_dual_public_accepted import (
    render as render_dual, source_core as dual_core,
)


BASELINE_SHA = {
    ('single', None): '85708ed65b2ea1e1b39942125d7d08f5501512f49b7bb3990ad0ce9790405d48',
    ('single', False): '85708ed65b2ea1e1b39942125d7d08f5501512f49b7bb3990ad0ce9790405d48',
    # The selected Single wrapper now enables the source-pinned alignment guard.
    ('single', True): '8637de6afdf17bbfc21f9e138caba6a4fa1a7ae52e5a578ad7312aff81fe2dcf',
    ('dual', None): '4e2e57fd58693b146126ddb5897f4bb33834fb0297f6988b2cac759be86fc8b7',
    ('dual', False): '4e2e57fd58693b146126ddb5897f4bb33834fb0297f6988b2cac759be86fc8b7',
    ('dual', True): 'a94272cb61bbd199800f024c0ed7a1b9640e3ccf8ccc4802404c562ed18c7efd',
}
RENDER = {'single': render_single, 'dual': render_dual}
SOURCE = {'single': single_core, 'dual': dual_core}


def _mapping(role: str) -> dict[str, str]:
    prefixes = ('AXI_', 'DATA_AXI_') if role == 'dual' else ('AXI_',)
    return {prefix + name: prefix + name
            for prefix in prefixes for name in CHANNELS}


@pytest.mark.parametrize('role', ('single', 'dual'))
@pytest.mark.parametrize('selection', (None, False, True))
def test_existing_generated_bytes_are_unchanged(tmp_path: Path, role, selection):
    _, wrapper = RENDER[role](tmp_path / role / str(selection), selection)
    assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == BASELINE_SHA[role, selection]


@pytest.mark.parametrize('role,prefix', (
    ('single', 'AXI_'), ('dual', 'AXI_'), ('dual', 'DATA_AXI_'),
))
@pytest.mark.parametrize('change,reason', (
    ('direction', 'one output port'),
    ('width', 'width 4'),
    ('unresolved_width', 'width 4'),
    ('unpacked_width', 'width 4'),
    ('missing', 'one output port'),
    ('duplicate', 'one output port'),
    ('wrong_mapping', 'mapped to itself'),
    ('alias_mapping', 'ambiguous mapping'),
))
def test_forward_port_mutations_fail_before_candidate(
        tmp_path: Path, role: str, prefix: str, change: str, reason: str):
    source = SOURCE[role]()
    mapping = _mapping(role)
    signal = prefix + 'AWID'
    declaration = f'output logic [3:0] {signal}'
    assert source.count(declaration) == 1
    if change == 'direction':
        source = source.replace(declaration, f'input logic [3:0] {signal}', 1)
    elif change == 'width':
        source = source.replace(declaration, f'output logic [2:0] {signal}', 1)
    elif change == 'unresolved_width':
        source = source.replace(declaration, f'output logic [ID_WIDTH-1:0] {signal}', 1)
    elif change == 'unpacked_width':
        source = source.replace(declaration, f'output logic [3:0] {signal} [0:0]', 1)
    elif change == 'missing':
        source = source.replace(declaration + ',', '', 1)
    elif change == 'duplicate':
        source = source.replace(declaration + ',', declaration + ', ' + declaration + ',', 1)
    elif change == 'wrong_mapping':
        mapping[signal] = prefix + 'ARID'
    elif change == 'alias_mapping':
        mapping['extra_alias'] = signal
    root = tmp_path / role / prefix / change
    with pytest.raises(ValueError, match=rf'(?:{reason}|selected-top admission failed|requires exactly [0-9]+ mapped adapter ports)'):
        RENDER[role](root, True, core_override=source, mapping_override=mapping)
    assert not (root / 'output' / 'fixture.sv').exists()


@pytest.mark.parametrize('role,prefix', (
    ('single', 'AXI_'), ('single', 'DATA_AXI_'),
    ('dual', 'AXI_'), ('dual', 'DATA_AXI_'),
))
@pytest.mark.parametrize('name', ('AWLEN', 'AWSIZE', 'AWBURST', 'WLAST',
                                  'WERR', 'AWEXTRA'))
def test_unrepresentable_axi_source_port_fails_closed(
        tmp_path: Path, role: str, prefix: str, name: str):
    source = SOURCE[role]()
    source = source.replace('output logic [31:0] AXI_AWADDR,',
                            f'output logic {prefix}{name}, '
                            'output logic [31:0] AXI_AWADDR,', 1)
    root = tmp_path / role / prefix / name
    with pytest.raises(ValueError, match=r'(?:unsupported by the adapter|selected-top admission failed)'):
        RENDER[role](root, True, core_override=source)
    assert not (root / 'output' / 'fixture.sv').exists()


@pytest.mark.parametrize('role,extra', (
    ('single', 'axi_awlen'),
    ('dual', 'Data_AXI_WLAST'),
))
def test_mixed_case_unrepresentable_prefix_fails_closed(
        tmp_path: Path, role: str, extra: str):
    source = SOURCE[role]().replace(
        'output logic [31:0] AXI_AWADDR,',
        f'output logic {extra}, output logic [31:0] AXI_AWADDR,', 1)
    root = tmp_path / role / extra
    with pytest.raises(ValueError, match='(?:unsupported by the adapter|selected-top admission failed)'):
        RENDER[role](root, True, core_override=source)
    assert not (root / 'output' / 'fixture.sv').exists()
