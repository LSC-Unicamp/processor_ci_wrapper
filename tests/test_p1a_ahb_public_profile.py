"""Finite public AHB NONSEQ SINGLE selection and compatibility controls."""
import json
from pathlib import Path
from unittest import mock
import pytest
import main

PROFILE = 'ahb32-nonseq-single-okay-v1'
PORTS = ('HADDR', 'HTRANS', 'HWRITE', 'HSIZE', 'HBURST', 'HPROT',
         'HMASTLOCK', 'HWDATA', 'HRDATA', 'HREADY', 'HRESP')
SV_CORE = '''module fixture_core (
 input logic clk_i, rst_ni,
 output logic [31:0] HADDR, output logic [1:0] HTRANS,
 output logic HWRITE, output logic [2:0] HSIZE, HBURST,
 output logic [3:0] HPROT, output logic HMASTLOCK,
 output logic [31:0] HWDATA, input logic [31:0] HRDATA,
 input logic HREADY, input logic [1:0] HRESP
);
 assign HADDR = 32'h1040; assign HTRANS = rst_ni ? 2'b10 : 2'b00;
 assign HWRITE = 0; assign HSIZE = 3'b010; assign HBURST = 0;
 assign HPROT = 0; assign HMASTLOCK = 0; assign HWDATA = 0;
endmodule
'''
VHDL_CORE = '''library ieee;
use ieee.std_logic_1164.all;
entity fixture_core is
 port (clk_i, rst_ni : in std_logic;
 HADDR : out std_logic_vector(31 downto 0);
 HTRANS : out std_logic_vector(1 downto 0);
 HWRITE : out std_logic;
 HSIZE, HBURST : out std_logic_vector(2 downto 0);
 HPROT : out std_logic_vector(3 downto 0);
 HMASTLOCK : out std_logic;
 HWDATA : out std_logic_vector(31 downto 0);
 HRDATA : in std_logic_vector(31 downto 0);
 HREADY : in std_logic;
 HRESP : in std_logic_vector(1 downto 0));
end entity;
architecture rtl of fixture_core is begin
 HADDR <= x"00001040"; HTRANS <= "10" when rst_ni = '1' else "00";
 HWRITE <= '0'; HSIZE <= "010"; HBURST <= "000";
 HPROT <= "0000"; HMASTLOCK <= '0'; HWDATA <= (others => '0');
end architecture;
'''

def render(root: Path, *, vhdl: bool, selected: bool = True,
           core_text: str | None = None, mapping: dict | None = None):
    source, config, output = (root / name for name in ('source', 'config', 'output'))
    source.mkdir(parents=True); config.mkdir()
    text = core_text if core_text is not None else (VHDL_CORE if vhdl else SV_CORE)
    core = source / ('core.vhd' if vhdl else 'core.sv'); core.write_text(text)
    interface = {'bus_type': 'AHB', 'memory_interface': 'Single'}
    if selected:
        interface.update(ahb_single_opt_in=True, ahb_capability_profile=PROFILE)
    cfg = config / 'fixture.json'
    cfg.write_text(json.dumps({'files': [core.name], 'top_module': 'fixture_core',
                               'interface': interface,
                               'connections': (mapping if mapping is not None else
                                               {name: name for name in PORTS})}))
    processor = 'process_vhdl' if vhdl else 'process_verilog'
    with mock.patch.object(main, processor, return_value=(text, [], [], [str(core)])), \
         mock.patch.object(main, 'simulate_to_check') as validator:
        main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                           str(output), False, False)
    validator.assert_called_once()
    return core, cfg, output / ('fixture.vhd' if vhdl else 'fixture.sv')

@pytest.mark.parametrize('vhdl', [False, True])
def test_selected_ahb_profile_forwards_runtime_guard(tmp_path, vhdl):
    _, _, wrapper = render(tmp_path, vhdl=vhdl)
    text = wrapper.read_text()
    assert text.count('HOLD_SINGLE_REQUEST') == 1
    assert text.count('REQUIRE_VALID_HTRANS') == 1
    assert text.count('SINGLE_ONLY_RUNTIME_GUARD') == 1
    assert ('true' if vhdl else "1'b1") in text
    if vhdl:
        declaration, concurrent = text.split('\nbegin\n', 1)
        assert 'signal HADDR' in declaration
        assert 'signal HADDR' not in concurrent

@pytest.mark.parametrize('vhdl', [False, True])
def test_omitted_profile_preserves_legacy_output(tmp_path, vhdl):
    _, _, wrapper = render(tmp_path, vhdl=vhdl, selected=False)
    assert 'HOLD_SINGLE_REQUEST' not in wrapper.read_text()
    assert 'SINGLE_ONLY_RUNTIME_GUARD' not in wrapper.read_text()


@pytest.mark.parametrize('vhdl', [False, True])
def test_selected_ahb_binding_rejects_width_alias_clock_and_extra_endpoint(tmp_path, vhdl):
    source = VHDL_CORE if vhdl else SV_CORE
    write_data = source.replace(
        'HWDATA : out std_logic_vector(31 downto 0)' if vhdl else
        'output logic [31:0] HWDATA',
        'HWDATA : out std_logic_vector(15 downto 0)' if vhdl else
        'output logic [15:0] HWDATA', 1)
    assert write_data != source
    clock = source.replace(
        'clk_i, rst_ni : in std_logic' if vhdl else 'input logic clk_i, rst_ni',
        ('clk_i : in std_logic_vector(1 downto 0); rst_ni : in std_logic'
         if vhdl else 'input logic [1:0] clk_i, input logic rst_ni'), 1)
    assert clock != source
    extra = source.replace(
        'HRESP : in std_logic_vector(1 downto 0));' if vhdl else
        'input logic HREADY, input logic [1:0] HRESP',
        ('HRESP : in std_logic_vector(1 downto 0); debug : out std_logic);'
         if vhdl else 'input logic HREADY, input logic [1:0] HRESP, output logic debug'), 1)
    assert extra != source
    for label, changed, reason in (
            ('width', write_data,
             'AHB Single selected-top admission failed: Selected AHB protocol is unsupported: '
             'ahblite-master32 port direction or width differs from the selected profile'),
            ('clock', clock,
             'AHB Single selected-top admission failed: Selected AHB top port names, '
             'directions or widths differ'),
            ('extra', extra,
             'AHB Single selected-top admission failed: Selected AHB top requires exactly '
             '13 observed CPU ports')):
        with pytest.raises(ValueError, match=reason):
            render(tmp_path / label, vhdl=vhdl, core_text=changed)
    alias = {name: name for name in PORTS}
    alias['debug'] = 'HWDATA'
    with pytest.raises(ValueError, match='ambiguous mapping for HWDATA'):
        render(tmp_path / 'alias', vhdl=vhdl, mapping=alias)
    _, _, selected = render(tmp_path / 'selected', vhdl=vhdl)
    assert selected.is_file()
    _, _, legacy = render(tmp_path / 'legacy', vhdl=vhdl, selected=False,
                          core_text=write_data)
    assert legacy.is_file()

@pytest.mark.parametrize('change', [
    {'bus_type': 'AXI'}, {'memory_interface': 'Dual'},
    {'ahb_capability_profile': 'wrong'}, {'burst': 'INCR4'},
])
def test_invalid_ahb_profile_fails_pre_staging(tmp_path, change):
    selected = {'bus_type': 'AHB', 'memory_interface': 'Single',
                'ahb_single_opt_in': True, 'ahb_capability_profile': PROFILE}
    selected.update(change)
    config = tmp_path / 'config'; config.mkdir()
    source = tmp_path / 'source'; source.mkdir()
    (source / 'core.sv').write_text(SV_CORE)
    (config / 'fixture.json').write_text(json.dumps({
        'files': ['core.sv'], 'top_module': 'fixture_core',
        'interface': selected, 'connections': {name: name for name in PORTS},
    }))
    with pytest.raises(ValueError, match='ahb_single_opt_in|ahb_capability_profile'):
        main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                           str(tmp_path / 'output'), False, False)
    assert not (tmp_path / 'output' / 'fixture.sv').exists()
