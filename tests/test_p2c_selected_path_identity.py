"""A selected RTL symlink must keep its target through public promotion."""

import json
import sys
from pathlib import Path
from unittest import mock

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main  # noqa: E402


@pytest.mark.parametrize('swap', (False, True))
def test_selected_rtl_symlink_target_swap_keeps_known_good(tmp_path, swap):
    config, source, output = (tmp_path / name for name in ('config', 'source', 'output'))
    for directory in (config, source, output):
        directory.mkdir()
    (config / 'chip.json').write_text(json.dumps({
        'files': ['chip.sv'], 'top_module': 'chip',
        'interface': {'bus_type': 'Wishbone', 'memory_interface': 'Single'},
        'connections': {},
    }))
    original = source / 'original.sv'
    replacement = source / 'replacement.sv'
    original.write_bytes(b'module chip; wire original; endmodule\n')
    replacement.write_bytes(b'module chip; wire replacement; endmodule\n')
    selected = source / 'chip.sv'
    selected.symlink_to('original.sv')
    known_good = output / 'chip.sv'
    known_good.write_bytes(b'known-good\n')

    def render(**kwargs):
        if swap:
            selected.unlink()
            selected.symlink_to('replacement.sv')
        Path(kwargs['output'], 'chip.sv').write_bytes(selected.read_bytes())

    with mock.patch.object(main, '_build_wrapper', side_effect=render):
        if swap:
            with pytest.raises(RuntimeError, match='Selected input path identity changed'):
                main.build_wrapper(str(config), 'chip', 0, 'unused', str(source),
                                   str(output), False, False)
        else:
            main.build_wrapper(str(config), 'chip', 0, 'unused', str(source),
                               str(output), False, False)
    assert known_good.read_bytes() == (b'known-good\n' if swap else original.read_bytes())
    assert original.read_bytes() == b'module chip; wire original; endmodule\n'
