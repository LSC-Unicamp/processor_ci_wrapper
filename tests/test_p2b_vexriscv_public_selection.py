"""Pure public selection and compatibility checks for pinned Vex simulation."""

import json
from pathlib import Path
from unittest import mock

import pytest

import main
from core import vexriscv_dual_admission as pin


SELECTED = main.VexRiscvDualSimulationSelection(
    'SIMULATION', 'error-free-sink-v1',
    'core_sink_quiesced_i', 'data_mem_sink_quiesced_i')


def _invoke(output: Path, selection=SELECTED, *, config: Path = pin._CONFIG.parent,
            processor: str = 'VexRiscv', source: Path = pin._CHECKOUT, **flags):
    main.build_wrapper(str(config), processor, 10, 'unused', str(source),
                       str(output), False, False,
                       vexriscv_dual_simulation=selection, **flags)


def test_selected_pinned_route_emits_complete_simulation_candidate(tmp_path):
    output = tmp_path / 'new-parent' / 'output'
    with mock.patch.object(main, 'process_verilog', side_effect=AssertionError('legacy source')), \
         mock.patch.object(main, 'extract_interface_and_memory_ports',
                           side_effect=AssertionError('model')), \
         mock.patch.object(main, 'run_isolated_script', side_effect=AssertionError('SBT')):
        _invoke(output)
    text = (output / 'VexRiscv.sv').read_text()
    assert text.count('VexRiscv Processor (') == 1
    assert text.count('vexriscv_wb_word30_endpoint #(') == 2
    assert '.sink_quiesced_i(core_sink_quiesced_i)' in text
    assert '.sink_quiesced_i(data_mem_sink_quiesced_i)' in text
    assert text.count(".wb_err_i(1'b0)") == 2


def test_selection_rejects_before_staging_and_preserves_known_good(tmp_path):
    output = tmp_path / 'new-parent' / 'output'
    output.mkdir(parents=True)
    known = output / 'VexRiscv.sv'
    known.write_bytes(b'known-good')
    cases = (
        (main.VexRiscvDualSimulationSelection('SYNTHESIS', 'error-free-sink-v1',
                                              'core_sink_quiesced_i',
                                              'data_mem_sink_quiesced_i'), {}),
        (main.VexRiscvDualSimulationSelection('SIMULATION', 'unknown',
                                              'core_sink_quiesced_i',
                                              'data_mem_sink_quiesced_i'), {}),
        (main.VexRiscvDualSimulationSelection('SIMULATION', 'error-free-sink-v1',
                                              '', 'data_mem_sink_quiesced_i'), {}),
        (main.VexRiscvDualSimulationSelection('SIMULATION', 'error-free-sink-v1',
                                              'core_sink_quiesced_i', ''), {}),
        (SELECTED, {'processor': 'other'}),
        (SELECTED, {'source': tmp_path}),
        (SELECTED, {'format': True}),
    )
    for selected, overrides in cases:
        with pytest.raises(ValueError):
            main.build_wrapper(
                str(pin._CONFIG.parent), overrides.get('processor', 'VexRiscv'),
                10, 'unused', str(overrides.get('source', pin._CHECKOUT)),
                str(output), False, overrides.get('format', False),
                vexriscv_dual_simulation=selected)
        assert known.read_bytes() == b'known-good'
        assert tuple(path.name for path in output.iterdir()) == ('VexRiscv.sv',)


def test_omitted_selection_keeps_legacy_route(tmp_path):
    config = tmp_path / 'config'
    source = tmp_path / 'source'
    output = tmp_path / 'output'
    config.mkdir()
    source.mkdir()
    (source / 'core.sv').write_text('module core(input logic clk); endmodule\n')
    (config / 'fixture.json').write_text(json.dumps({
        'files': ['core.sv'], 'top_module': 'core',
        'interface': {'bus_type': 'Wishbone', 'memory_interface': 'Single'},
        'connections': {},
    }))
    def legacy_render(**kwargs):
        target = Path(kwargs['output']) / 'fixture.sv'
        target.write_bytes(b'legacy-rendered-bytes')
    with mock.patch.object(main, '_build_wrapper', side_effect=legacy_render) as legacy:
        main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                           str(output), False, False)
    legacy.assert_called_once()
    assert (output / 'fixture.sv').read_bytes() == b'legacy-rendered-bytes'
