from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.order_files import _order_sv_files, _order_vhdl_files
import main  # noqa: E402


def _write(repo_root: Path, name: str, content: str) -> None:
    (repo_root / name).write_text(content, encoding='utf-8')


def _rel(repo_root: Path, name: str) -> str:
    return str(Path(name))


class SvOrderingTests(unittest.TestCase):
    """SystemVerilog source-order dependency gate."""

    def test_preserves_caller_order_when_no_dependencies(self) -> None:
        """Unrelated files keep the caller (configured) order."""
        with tempfile.TemporaryDirectory(prefix='sv-unrelated-') as root:
            repo_root = Path(root)
            _write(repo_root, 'top.sv', 'module top; endmodule\n')
            _write(repo_root, 'util.sv', 'module util; endmodule\n')
            _write(repo_root, 'misc.sv', 'module misc; endmodule\n')

            files = ['top.sv', 'util.sv', 'misc.sv']
            self.assertEqual(_order_sv_files(files, repo_root=repo_root), files)

    def test_preserves_caller_order_without_repo_root(self) -> None:
        """No repo_root means files cannot be read: input order is preserved."""
        files = ['z.sv', 'a.sv', 'm.sv']
        self.assertEqual(_order_sv_files(files, repo_root=None), files)

    def test_reorders_on_package_import(self) -> None:
        """A file importing a declared package comes after the package file."""
        with tempfile.TemporaryDirectory(prefix='sv-pkg-') as root:
            repo_root = Path(root)
            _write(
                repo_root,
                'types_pkg.sv',
                'package types_pkg; typedef logic [7:0] byte_t; endpackage\n',
            )
            _write(
                repo_root,
                'user.sv',
                'import types_pkg::*; module user; byte_t b; endmodule\n',
            )
            _write(repo_root, 'other.sv', 'module other; endmodule\n')

            # Caller order puts the consumer first; dependency must flip it.
            files = ['user.sv', 'types_pkg.sv', 'other.sv']
            ordered = _order_sv_files(files, repo_root=repo_root)
            self.assertEqual(ordered, ['types_pkg.sv', 'user.sv', 'other.sv'])

    def test_reorders_on_module_instantiation(self) -> None:
        """A file instantiating a declared module comes after that module."""
        with tempfile.TemporaryDirectory(prefix='sv-inst-') as root:
            repo_root = Path(root)
            _write(
                repo_root,
                'sub.sv',
                'module sub; endmodule\n',
            )
            _write(
                repo_root,
                'top.sv',
                'module top;\n  sub u_sub();\nendmodule\n',
            )
            _write(repo_root, 'misc.sv', 'module misc; endmodule\n')

            files = ['top.sv', 'sub.sv', 'misc.sv']
            ordered = _order_sv_files(files, repo_root=repo_root)
            self.assertEqual(ordered, ['sub.sv', 'top.sv', 'misc.sv'])

    def test_stable_order_for_incomparable_files(self) -> None:
        """Incomparable files keep input order; only the dependent pair moves."""
        with tempfile.TemporaryDirectory(prefix='sv-stable-') as root:
            repo_root = Path(root)
            _write(repo_root, 'leaf.sv', 'module leaf; endmodule\n')
            _write(
                repo_root,
                'root.sv',
                'module root;\n  leaf u_leaf();\nendmodule\n',
            )
            _write(repo_root, 'alpha.sv', 'module alpha; endmodule\n')
            _write(repo_root, 'beta.sv', 'module beta; endmodule\n')

            files = ['root.sv', 'leaf.sv', 'alpha.sv', 'beta.sv']
            ordered = _order_sv_files(files, repo_root=repo_root)
            # leaf -> root edge; alpha and beta are incomparable and keep input
            # order relative to each other and to the unconstrained files.
            self.assertEqual(ordered, ['leaf.sv', 'root.sv', 'alpha.sv', 'beta.sv'])

    def test_import_list_and_namespace_reference_count(self) -> None:
        """import list and pkg::item references are concrete edges too."""
        with tempfile.TemporaryDirectory(prefix='sv-import-') as root:
            repo_root = Path(root)
            _write(
                repo_root,
                'cfg_pkg.sv',
                'package cfg_pkg; localparam int W = 8; endpackage\n',
            )
            _write(
                repo_root,
                'consumer.sv',
                'import cfg_pkg::W; module c; logic [cfg_pkg::W-1:0] w; endmodule\n',
            )

            files = ['consumer.sv', 'cfg_pkg.sv']
            ordered = _order_sv_files(files, repo_root=repo_root)
            self.assertEqual(ordered, ['cfg_pkg.sv', 'consumer.sv'])

    def test_order_reflected_in_simulation_files_args(self) -> None:
        """The actual ordered file args reach simulate_to_check downstream."""
        with tempfile.TemporaryDirectory(prefix='sv-downstream-') as root:
            root = Path(root)
            config_dir = root / 'config'
            processor_path = root / 'proc'
            processor_path.mkdir()
            config_dir.mkdir(parents=True, exist_ok=True)
            (config_dir / 'core.json').write_text(
                '{"files": ["top.sv", "sub.sv"], "top_module": "top"}',
                encoding='utf-8',
            )

            _write(
                processor_path,
                'sub.sv',
                'module sub; endmodule\n',
            )
            _write(
                processor_path,
                'top.sv',
                'module top;\n  sub u_sub();\nendmodule\n',
            )

            simulate_mock = mock.MagicMock(return_value=None)

            with mock.patch.object(main, 'detect_hdl_type', return_value='verilog'), \
                    mock.patch.object(main, 'run_config_pre_script'), \
                    mock.patch.object(
                        main,
                        'process_verilog',
                        return_value=(
                            'header',
                            [],
                            ['-Iinc'],
                            [str(processor_path / 'sub.sv'), str(processor_path / 'top.sv')],
                        ),
                    ), \
                    mock.patch.object(
                        main,
                        'extract_interface_and_memory_ports',
                        return_value=(True, {'bus_type': 'Wishbone', 'memory_interface': 'Single'}),
                    ), \
                    mock.patch.object(
                        main,
                        'connect_interfaces',
                        return_value={'core': 'conn'},
                    ), \
                    mock.patch.object(
                        main,
                        'generate_instance',
                        return_value=('instance', 'assign_list', 'create_signals'),
                    ), \
                    mock.patch.object(main, 'generate_wrapper'), \
                    mock.patch.object(main, 'simulate_to_check', simulate_mock):
                main._build_wrapper(
                    config=str(config_dir),
                    processor='core',
                    context=10,
                    model='qwen3:14b',
                    processor_path=str(processor_path),
                    output='outputs',
                    convert=False,
                    format=False,
                )

            self.assertTrue(simulate_mock.called)
            simulation_files = simulate_mock.call_args.args[1]
            # sub.sv must be compiled before top.sv; paths are absolute.
            self.assertEqual(
                simulation_files,
                [
                    str(processor_path / 'sub.sv'),
                    str(processor_path / 'top.sv'),
                ],
            )


class VhdlOrderingTests(unittest.TestCase):
    """VHDL source-order dependency gate."""

    def test_preserves_caller_order_when_no_dependencies(self) -> None:
        """Unrelated VHDL files keep the caller (configured) order."""
        with tempfile.TemporaryDirectory(prefix='vhdl-unrelated-') as root:
            repo_root = Path(root)
            _write(
                repo_root,
                'top.vhd',
                'library ieee;\nuse ieee.std_logic_1164.all;\nentity top is end top;\n',
            )
            _write(
                repo_root,
                'util.vhd',
                'library ieee;\nuse ieee.std_logic_1164.all;\nentity util is end util;\n',
            )

            files = ['top.vhd', 'util.vhd']
            self.assertEqual(_order_vhdl_files(files, repo_root=repo_root), files)

    def test_preserves_caller_order_without_repo_root(self) -> None:
        """No repo_root means files cannot be read: input order is preserved."""
        files = ['z.vhd', 'a.vhd', 'm.vhd']
        self.assertEqual(_order_vhdl_files(files, repo_root=None), files)

    def test_reorders_on_package_use(self) -> None:
        """A file using a declared package comes after the package file."""
        with tempfile.TemporaryDirectory(prefix='vhdl-pkg-') as root:
            repo_root = Path(root)
            _write(
                repo_root,
                'types_pkg.vhd',
                'library ieee;\nuse ieee.std_logic_1164.all;\npackage types_pkg is\nend types_pkg;\n',
            )
            _write(
                repo_root,
                'user.vhd',
                'library ieee;\nuse ieee.std_logic_1164.all;\nuse work.types_pkg.all;\nentity user is end user;\n',
            )
            _write(
                repo_root,
                'other.vhd',
                'library ieee;\nuse ieee.std_logic_1164.all;\nentity other is end other;\n',
            )

            files = ['user.vhd', 'types_pkg.vhd', 'other.vhd']
            ordered = _order_vhdl_files(files, repo_root=repo_root)
            self.assertEqual(ordered, ['types_pkg.vhd', 'user.vhd', 'other.vhd'])

    def test_reorders_on_entity_instantiation(self) -> None:
        """A file instantiating a declared entity comes after that entity."""
        with tempfile.TemporaryDirectory(prefix='vhdl-inst-') as root:
            repo_root = Path(root)
            _write(
                repo_root,
                'sub.vhd',
                'library ieee;\nuse ieee.std_logic_1164.all;\nentity sub is end sub;\n',
            )
            _write(
                repo_root,
                'top.vhd',
                'library ieee;\nuse ieee.std_logic_1164.all;\nentity top is\nbegin\n  u_sub : entity work.sub;\nend top;\n',
            )
            _write(
                repo_root,
                'misc.vhd',
                'library ieee;\nuse ieee.std_logic_1164.all;\nentity misc is end misc;\n',
            )

            files = ['top.vhd', 'sub.vhd', 'misc.vhd']
            ordered = _order_vhdl_files(files, repo_root=repo_root)
            self.assertEqual(ordered, ['sub.vhd', 'top.vhd', 'misc.vhd'])

    def test_stable_order_for_incomparable_files(self) -> None:
        """Incomparable files keep input order; only the dependent pair moves."""
        with tempfile.TemporaryDirectory(prefix='vhdl-stable-') as root:
            repo_root = Path(root)
            _write(
                repo_root,
                'leaf.vhd',
                'library ieee;\nuse ieee.std_logic_1164.all;\nentity leaf is end leaf;\n',
            )
            _write(
                repo_root,
                'root.vhd',
                'library ieee;\nuse ieee.std_logic_1164.all;\nentity root is\nbegin\n  u_leaf : entity work.leaf;\nend root;\n',
            )
            _write(
                repo_root,
                'alpha.vhd',
                'library ieee;\nuse ieee.std_logic_1164.all;\nentity alpha is end alpha;\n',
            )
            _write(
                repo_root,
                'beta.vhd',
                'library ieee;\nuse ieee.std_logic_1164.all;\nentity beta is end beta;\n',
            )

            files = ['root.vhd', 'leaf.vhd', 'alpha.vhd', 'beta.vhd']
            ordered = _order_vhdl_files(files, repo_root=repo_root)
            self.assertEqual(ordered, ['leaf.vhd', 'root.vhd', 'alpha.vhd', 'beta.vhd'])

    def test_order_reflected_in_simulation_files_args(self) -> None:
        """The actual ordered file args reach simulate_to_check downstream."""
        with tempfile.TemporaryDirectory(prefix='vhdl-downstream-') as root:
            root = Path(root)
            config_dir = root / 'config'
            processor_path = root / 'proc'
            processor_path.mkdir()
            config_dir.mkdir(parents=True, exist_ok=True)
            (config_dir / 'core.json').write_text(
                '{"files": ["top.vhd", "sub.vhd"], "top_module": "top"}',
                encoding='utf-8',
            )

            _write(
                processor_path,
                'sub.vhd',
                'library ieee;\nuse ieee.std_logic_1164.all;\nentity sub is end sub;\n',
            )
            _write(
                processor_path,
                'top.vhd',
                'library ieee;\nuse ieee.std_logic_1164.all;\nentity top is\nbegin\n  u_sub : entity work.sub;\nend top;\n',
            )

            simulate_mock = mock.MagicMock(return_value=None)

            with mock.patch.object(main, 'detect_hdl_type', return_value='vhdl'), \
                    mock.patch.object(main, 'run_config_pre_script'), \
                    mock.patch.object(
                        main,
                        'process_vhdl',
                        return_value=(
                            'header',
                            [],
                            ['-Iinc'],
                            [str(processor_path / 'top.vhd'), str(processor_path / 'sub.vhd')],
                        ),
                    ), \
                    mock.patch.object(
                        main,
                        'extract_interface_and_memory_ports',
                        return_value=(True, {'bus_type': 'Wishbone', 'memory_interface': 'Single'}),
                    ), \
                    mock.patch.object(
                        main,
                        'connect_interfaces',
                        return_value={'core': 'conn'},
                    ), \
                    mock.patch.object(
                        main,
                        'generate_instance_vhdl',
                        return_value=('instance', 'assign_list', 'create_signals', [], []),
                    ), \
                    mock.patch.object(main, 'generate_wrapper'), \
                    mock.patch.object(main, 'simulate_to_check', simulate_mock):
                main._build_wrapper(
                    config=str(config_dir),
                    processor='core',
                    context=10,
                    model='qwen3:14b',
                    processor_path=str(processor_path),
                    output='outputs',
                    convert=False,
                    format=False,
                )

            self.assertTrue(simulate_mock.called)
            simulation_files = simulate_mock.call_args.args[1]
            # sub.vhd must be compiled before top.vhd; paths are absolute.
            self.assertEqual(
                simulation_files,
                [
                    str(processor_path / 'sub.vhd'),
                    str(processor_path / 'top.vhd'),
                ],
            )


if __name__ == '__main__':
    unittest.main()
