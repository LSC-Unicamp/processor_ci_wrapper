"""Pinned generated SV Dual validator with bundled delayed cancellation sink."""

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import pytest

import main
from core import hdl_process
from test_p4a_axi4lite_public_sv_dual_active import CORE, PORTS


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    'main.py': '65bdd7304600bafa41e1ca9c92de5aab83fd3d546fac4dfb90cbc272cc944c58',
    'core/hdl_process.py': 'b2fb1c8590b8269c84bbe366ccbce6aac965ac29250dd77888937fe9eee10c39',
    'internal/memory.sv': 'eb742c59324e1ac6435ce8bc1cea5055eb83f79a443f65b7293c5fd82bc2ad4a',
    'internal/verification_top.sv': '3b86c2f115d5dfde03dd95c5989a10554881880dcd501fa625810c685eb389bb',
    'internal/soc_main.cpp': '335099464f72ea92b2e11945ae734e45fc5ec2bb0e5fb681dd15643b88cdc03d',
    'internal/axi4lite_to_wishbone.sv': '0299553c5a0c6541094b4519e1a7b06b793638bf9e5af0c03500a74080a07238',
    'tests/test_p4a_axi4lite_public_sv_dual_active.py':
        'bbcb672170c11af1e975270146ab12f62256db16ed5fd891ff28ed6429924908',
}


def fixture_core() -> str:
    result = CORE
    for old, new in (
        ("assign AWADDR = 32'h00001040;", "assign AWADDR = 32'h00000040;"),
        ("assign DATA_AWADDR = 32'h00002080;", "assign DATA_AWADDR = 32'h0000003C;"),
        ("assign DATA_WDATA = 32'h89ABCDEF;", "assign DATA_WDATA = 32'h00000005;"),
        ("assign DATA_WSTRB = 4'h5;", "assign DATA_WSTRB = 4'hF;"),
    ):
        assert result.count(old) == 1, old
        result = result.replace(old, new, 1)
    return result


def generated_wrapper(root: Path) -> tuple[Path, Path]:
    source, config, output = (root / name for name in ('source', 'config', 'output'))
    source.mkdir(parents=True); config.mkdir()
    core = source / 'core.sv'
    core.write_text(fixture_core())
    (config / 'fixture.json').write_text(json.dumps({
        'files': ['core.sv'], 'top_module': 'fixture_core',
        'interface': {'bus_type': 'AXI-Lite', 'memory_interface': 'Dual',
                      'decoupled_write_opt_in': True},
        'connections': {name: name for name in PORTS},
    }))
    with mock.patch.object(main, 'process_verilog', return_value=(
            core.read_text(), [], [], [str(core)])), \
            mock.patch.object(main, 'simulate_to_check') as validator:
        main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                           str(output), False, False)
    validator.assert_called_once()
    assert validator.call_args.kwargs['sv_dual_bundled_sink_contract'] is True
    return core, output / 'fixture.sv'
