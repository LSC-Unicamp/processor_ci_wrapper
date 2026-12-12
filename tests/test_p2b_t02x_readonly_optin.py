"""Explicit generated T02x read-only instruction output policy."""

import copy
import hashlib
import json
import re
from pathlib import Path
from unittest import mock

import pytest

import main
from core.hdl_process import process_vhdl
from core.make_wrapper import generate_instance_vhdl


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / 'tests/fixtures/t02x_original_known_bad.json'
SOURCE_ROOT = Path('/home/gabcro/Code/Processor_CI/RV-Bench/cores/T02x')
TOP = SOURCE_ROOT / 'klessydra-t0-2th/STR-Klessydra_top.vhd'
CONFIG_SHA = 'b173d5524e956838690ca75a16f5186d634a98f98bfb09b896db4f1b97478c1d'
TOP_SHA = 'db9d10b8f1a12f98bc56684f76ae0f7c7c1ff6ac5d4e7c40ba9697ea28f11263'
HEADER_SHA = 'df976a89dbe81d1ef3aed9efd1e64430e59bc047c52bf80b084bca50b0a0ef92'
KEY = 't02x_readonly_instruction_opt_in'


def _inputs():
    assert hashlib.sha256(CONFIG.read_bytes()).hexdigest() == CONFIG_SHA
    assert hashlib.sha256(TOP.read_bytes()).hexdigest() == TOP_SHA
    raw = json.loads(CONFIG.read_text())
    header, *_ = process_vhdl('T02x', raw['top_module'], raw['files'],
                              raw['include_dirs'], raw['extra_flags'], SOURCE_ROOT)
    assert hashlib.sha256(header.encode()).hexdigest() == HEADER_SHA
    return raw, header


def _selected(raw):
    result = copy.deepcopy(raw)
    result['interface'][KEY] = True
    result.pop('patch', None)
    result['extra_flags'] = []
    result['simulation_extra_flags'] = []
    return result


def test_pinned_default_false_and_selected_render_policy():
    raw, header = _inputs()
    assert not main._preflight_t02x_readonly_instruction_opt_in(raw, 'T02x', SOURCE_ROOT, False, True)
    false = copy.deepcopy(raw)
    false['interface'][KEY] = False
    assert not main._preflight_t02x_readonly_instruction_opt_in(false, 'T02x', SOURCE_ROOT, False, True)
    selected = _selected(raw)
    assert main._preflight_t02x_readonly_instruction_opt_in(selected, 'T02x', SOURCE_ROOT, False, True)
    baseline = generate_instance_vhdl(header, raw['connections'], second_memory=True)
    explicit_false = generate_instance_vhdl(header, raw['connections'], second_memory=True,
                                            t02x_readonly_instruction_opt_in=False)
    assert baseline == explicit_false
    instance, assignments, *_ = generate_instance_vhdl(
        header, selected['connections'], second_memory=True,
        t02x_readonly_instruction_opt_in=True)
    assert "clock_en_i" in instance
    assert "clock_en_i" in instance.split("=> '1'", 1)[0].splitlines()[-1]
    for line in ("core_we <= '0';", "core_sel <= (others => '1');",
                 "core_data_out <= (others => '0');"):
        assert assignments.splitlines().count(line) == 1
    assert "core_we <= '0';" not in baseline[1]


@pytest.mark.parametrize('mutation,match', [
    (lambda c: c['interface'].__setitem__(KEY, 1), 'JSON Boolean'),
    (lambda c: c['interface'].__setitem__('bus_type', 'Wishbone'), 'Custom Dual'),
    (lambda c: c.__setitem__('top_module', 'other'), 'Custom Dual'),
    (lambda c: c['connections'].__setitem__('core_we', 'we_o'), 'present-null'),
    (lambda c: c['connections'].__setitem__('clock_en_i', "'1'"), 'clock_en_i'),
    (lambda c: c['connections'].__setitem__('fetch_enable_i', "'1'"), 'fetch_enable_i'),
    (lambda c: c['connections'].__setitem__('data_mem_we', 'instr_req_o'), 'roles'),
    (lambda c: c['connections'].__setitem__('instr_gnt_i', "'1'"), 'roles'),
    (lambda c: c['connections'].__setitem__('data_gnt_i', "'1'"), 'roles'),
    (lambda c: c['files'].append('extra.vhd'), 'source inventory'),
])
def test_selected_preflight_rejects_nonexact_metadata(mutation, match):
    raw, _ = _inputs()
    selected = _selected(raw)
    mutation(selected)
    with pytest.raises(ValueError, match=match):
        main._preflight_t02x_readonly_instruction_opt_in(selected, 'T02x', SOURCE_ROOT, False, True)


@pytest.mark.parametrize('processor,force_sv,generated', [
    ('other', False, True), ('T02x', True, True), ('T02x', False, False),
])
def test_selected_preflight_rejects_other_routes(processor, force_sv, generated):
    raw, _ = _inputs()
    with pytest.raises(ValueError, match='generated VHDL T02x Custom Dual'):
        main._preflight_t02x_readonly_instruction_opt_in(
            _selected(raw), processor, SOURCE_ROOT, force_sv, generated)


def test_selected_renderer_rejects_changed_header_and_nulls():
    raw, header = _inputs()
    with pytest.raises(ValueError, match='pinned VHDL entity shape'):
        generate_instance_vhdl(header.replace('clock_en_i', 'clock_en_x', 1),
                               raw['connections'], second_memory=True,
                               t02x_readonly_instruction_opt_in=True)
    changed = dict(raw['connections'], core_sel='instr_req_o')
    with pytest.raises(ValueError, match='present-null'):
        generate_instance_vhdl(header, changed, second_memory=True,
                               t02x_readonly_instruction_opt_in=True)


def test_selected_preflight_rejects_changed_top_source(tmp_path):
    raw, _ = _inputs()
    selected = _selected(raw)
    top = tmp_path / raw['files'][2]
    top.parent.mkdir(parents=True)
    top.write_bytes(TOP.read_bytes() + b'\n')
    with pytest.raises(ValueError, match='pinned T02x source'):
        main._preflight_t02x_readonly_instruction_opt_in(
            selected, 'T02x', tmp_path, False, True)


def test_selected_preflight_rejects_changed_subordinate_source(tmp_path):
    raw, _ = _inputs()
    selected = _selected(raw)
    for relative in raw['files']:
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((SOURCE_ROOT / relative).read_bytes())
    subordinate = tmp_path / raw['files'][3]
    subordinate.write_bytes(subordinate.read_bytes() + b'\n')
    with pytest.raises(ValueError, match='pinned T02x source: .*RTL-Processing_Pipeline'):
        main._preflight_t02x_readonly_instruction_opt_in(
            selected, 'T02x', tmp_path, False, True)


def test_public_generated_route_preserves_default_bytes(tmp_path):
    raw, header = _inputs()

    def render(name, selected):
        root = tmp_path / name
        config, source, output = (root / part for part in ('config', 'source', 'output'))
        config.mkdir(parents=True)
        for relative in raw['files']:
            path = source / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes((SOURCE_ROOT / relative).read_bytes())
        data = _selected(raw)
        if selected is None:
            del data['interface'][KEY]
        else:
            data['interface'][KEY] = selected
        (config / 'T02x.json').write_text(json.dumps(data))
        with mock.patch.object(main, 'process_vhdl', return_value=(
                header, [str(source / p) for p in raw['files']], [],
                [str(source / p) for p in raw['files']])), \
             mock.patch.object(main, 'simulate_to_check') as validation:
            main.build_wrapper(str(config), 'T02x', 10, 'unused', str(source),
                               str(output), False, False)
        validation.assert_called_once()
        return (output / 'T02x.vhd').read_bytes()

    omitted = render('omitted', None)
    explicit_false = render('false', False)
    selected = render('true', True)
    assert omitted == explicit_false
    assert selected != omitted
    for line in (b"core_we <= '0';", b"core_sel <= (others => '1');",
                 b"core_data_out <= (others => '0');"):
        assert selected.count(line) == 1, line
    assert len(re.findall(rb"\bclock_en_i\s*=>\s*'1'", selected)) == 1
    assert len(re.findall(rb"\bfetch_enable_i\s*=>\s*'1'", selected)) == 1
    assert re.search(rb'\bclock_en_i\s*=>\s*clk_core', omitted)
    assert re.search(rb"\bfetch_enable_i\s*=>\s*1'b1", omitted)
    assert selected.count(b"t02x_grant <= '1' when") == 1
    assert selected.count(b"t02x_data_grant <= '1' when") == 1
    assert b"instr_gnt_i         => t02x_grant" in selected
    assert b"data_gnt_i          => t02x_data_grant" in selected
