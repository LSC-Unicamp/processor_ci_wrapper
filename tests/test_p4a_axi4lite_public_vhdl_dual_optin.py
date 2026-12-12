"""Exact true-only VHDL AXI4-Lite dual adapter selection and feedback guard."""

import hashlib
import json
import re
from pathlib import Path
from unittest import mock

import pytest

import main
from test_p4a_axi4lite_generated_vhdl_core_smoke import CORE, PORTS


DATA_PORTS = tuple('DATA_' + name for name in PORTS)
FEEDBACK = ('AWREADY', 'WREADY', 'BRESP', 'BVALID', 'ARREADY',
            'RDATA', 'RRESP', 'RVALID')
DATA_DECLARATIONS = """
    DATA_AWADDR : out std_logic_vector(31 downto 0);
    DATA_AWPROT : out std_logic_vector(2 downto 0);
    DATA_AWVALID : out std_logic; DATA_AWREADY : in std_logic;
    DATA_WDATA : out std_logic_vector(31 downto 0);
    DATA_WSTRB : out std_logic_vector(3 downto 0);
    DATA_WVALID : out std_logic; DATA_WREADY : in std_logic;
    DATA_BRESP : in std_logic_vector(1 downto 0);
    DATA_BVALID : in std_logic; DATA_BREADY : out std_logic;
    DATA_ARADDR : out std_logic_vector(31 downto 0);
    DATA_ARPROT : out std_logic_vector(2 downto 0);
    DATA_ARVALID : out std_logic; DATA_ARREADY : in std_logic;
    DATA_RDATA : in std_logic_vector(31 downto 0);
    DATA_RRESP : in std_logic_vector(1 downto 0);
    DATA_RVALID : in std_logic; DATA_RREADY : out std_logic
"""
DATA_IDLE = """
  DATA_AWADDR <= (others => '0'); DATA_AWPROT <= (others => '0');
  DATA_AWVALID <= '0'; DATA_WDATA <= (others => '0');
  DATA_WSTRB <= (others => '0'); DATA_WVALID <= '0';
  DATA_BREADY <= '0'; DATA_ARADDR <= (others => '0');
  DATA_ARPROT <= (others => '0'); DATA_ARVALID <= '0'; DATA_RREADY <= '0';
"""
CORE_DUAL = CORE.replace(
    'RREADY : out std_logic\n  );',
    'RREADY : out std_logic;\n' + DATA_DECLARATIONS + '  );', 1,
).replace('end architecture;', DATA_IDLE + 'end architecture;', 1)
assert CORE_DUAL != CORE


def _render(root: Path, interface: dict, *, core: str = CORE_DUAL,
            mapping: dict | None = None) -> bytes:
    source, config, output = (root / name for name in ('source', 'config', 'output'))
    source.mkdir(parents=True)
    config.mkdir()
    selected = source / 'fixture_core.vhd'
    selected.write_text(core)
    (config / 'fixture.json').write_text(json.dumps({
        'files': [selected.name], 'top_module': 'fixture_core',
        'interface': interface,
        'connections': mapping if mapping is not None else {
            port: port for port in PORTS + DATA_PORTS},
    }))
    with mock.patch.object(main, 'process_vhdl', return_value=(
            core, [], [], [str(selected)])), \
            mock.patch.object(main, 'simulate_to_check') as validator:
        main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                           str(output), False, False)
    validator.assert_called_once()
    return (output / 'fixture.vhd').read_bytes()


def test_dual_true_has_two_selected_adapters_and_exact_feedback(tmp_path):
    text = _render(tmp_path, {'bus_type': 'AXI-Lite',
                              'memory_interface': 'Dual',
                              'decoupled_write_opt_in': True}).decode()
    declaration, concurrent = text.split('\nbegin\n', 1)
    assert text.count('DECOUPLED_WRITE_OPT_IN => true') == 2
    assert text.count('u_AXI4Lite_to_Wishbone : entity work.AXI4Lite_to_Wishbone') == 1
    assert text.count('u_data_AXI4Lite_to_Wishbone : entity work.AXI4Lite_to_Wishbone') == 1
    assert 'DATA_ACLK <= clk_core;' in concurrent
    assert 'DATA_ARESETN <= not rst_core;' in concurrent
    assert 'signal DATA_AWADDR' in declaration
    assert 'signal DATA_AWADDR' not in concurrent
    instance = text.split('u_processor :', 1)[1]
    for feedback in FEEDBACK:
        for name in (feedback, 'DATA_' + feedback):
            assert re.search(rf'\b{name}\s*=>\s*{name}\b', instance), name


def test_dual_false_is_byte_identical_to_omitted(tmp_path):
    base = {'bus_type': 'AXI-Lite', 'memory_interface': 'Dual'}
    omitted = _render(tmp_path / 'omitted', base)
    explicit_false = _render(tmp_path / 'false', {
        **base, 'decoupled_write_opt_in': False})
    assert omitted == explicit_false
    assert len(omitted) == 9863
    assert hashlib.sha256(omitted).hexdigest() == '412071cfc09d59e2da4fd39016ad5df10d95ded2c14365c7c9fbe4a18505fbd5'
    assert b'DECOUPLED_WRITE_OPT_IN' not in omitted


@pytest.mark.parametrize('bad,old,new', [
    ('DATA_AWREADY', 'DATA_AWREADY : in std_logic',
     'DATA_AWREADY : out std_logic'),
    ('DATA_BRESP', 'DATA_BRESP : in std_logic_vector(1 downto 0)',
     'DATA_BRESP : in std_logic_vector(2 downto 0)'),
    ('DATA_RDATA', 'DATA_RDATA : in std_logic_vector(31 downto 0)',
     'DATA_RDATA : in std_logic_vector(WIDTH-1 downto 0)'),
    ('AWREADY', 'AWREADY : in std_logic', 'AWREADY : out std_logic'),
    ('DATA_AWADDR', 'DATA_AWADDR : out std_logic_vector(31 downto 0)',
     'DATA_AWADDR : in std_logic_vector(31 downto 0)'),
    ('DATA_WSTRB', 'DATA_WSTRB : out std_logic_vector(3 downto 0)',
     'DATA_WSTRB : out std_logic_vector(7 downto 0)'),
])
def test_dual_wrong_feedback_mode_or_width_fails_closed(tmp_path, bad, old, new):
    assert old in CORE_DUAL
    with pytest.raises(ValueError, match=bad):
        _render(tmp_path, {'bus_type': 'AXI-Lite', 'memory_interface': 'Dual',
                           'decoupled_write_opt_in': True},
                core=CORE_DUAL.replace(old, new, 1))
    assert not (tmp_path / 'output' / 'fixture.vhd').exists()


@pytest.mark.parametrize('change', [
    lambda mapping: mapping.pop('DATA_RVALID'),
    lambda mapping: mapping.__setitem__('DATA_RVALID', 'RVALID'),
    lambda mapping: mapping.__setitem__('AWADDR', 'DATA_RVALID'),
    lambda mapping: mapping.__setitem__('DATA_AWREADY', "'0'"),
    lambda mapping: mapping.__setitem__('DATA_AWADDR', 'AWADDR'),
])
def test_dual_missing_literal_or_cross_role_alias_fails_closed(tmp_path, change):
    mapping = {name: name for name in PORTS + DATA_PORTS}
    change(mapping)
    with pytest.raises(ValueError, match='feedback|ambiguous mapping'):
        _render(tmp_path, {'bus_type': 'AXI-Lite', 'memory_interface': 'Dual',
                           'decoupled_write_opt_in': True}, mapping=mapping)
    assert not (tmp_path / 'output' / 'fixture.vhd').exists()


def test_dual_adapter_clock_and_reset_roles_are_reserved(tmp_path):
    changed = CORE_DUAL.replace(
        'clk_i : in std_logic; rst_ni : in std_logic;',
        'clk_i : in std_logic; rst_ni : in std_logic; DATA_ACLK : out std_logic;', 1)
    assert changed != CORE_DUAL
    with pytest.raises(ValueError, match='reserves DATA_ACLK'):
        _render(tmp_path, {'bus_type': 'AXI-Lite', 'memory_interface': 'Dual',
                           'decoupled_write_opt_in': True}, core=changed)
