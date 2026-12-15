from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402


def write_config(config_dir: Path, processor: str, data: dict) -> Path:
    """Write an authored input config and return its path."""
    config_dir.mkdir(parents=True, exist_ok=True)
    config_path = config_dir / f'{processor}.json'
    config_path.write_text(json.dumps(data), encoding='utf-8')
    return config_path


def build_wrapper_call(
    config_dir: Path,
    processor: str,
    processor_path: Path,
    discovered_files: list[str],
    config_files: list[str] | None = None,
    simulate_side_effect: Exception | None = None,
) -> tuple[mock.MagicMock, bytes, bytes]:
    """Run ``_build_wrapper`` with the HDL pipeline mocked.

    The authored config is written once, its contents captured before and
    after the build, and an internal assertion guarantees the build never
    mutates or writes it. Returns ``(simulate_mock, before, after)``.
    """
    config_files = config_files or []
    config_data = {
        'files': config_files,
        'top_module': 'top',
    }
    config_path = write_config(config_dir, processor, config_data)
    before = config_path.read_bytes()

    abs_discovered = [str(processor_path / f) for f in discovered_files]

    simulate_mock = mock.MagicMock(return_value=None)
    if simulate_side_effect is not None:
        simulate_mock = mock.MagicMock(side_effect=simulate_side_effect)

    with mock.patch.object(main, 'detect_hdl_type', return_value='verilog'), \
            mock.patch.object(main, 'run_config_pre_script'), \
            mock.patch.object(
                main,
                'process_verilog',
                return_value=('header', [], ['-Iinc'], abs_discovered),
            ), \
            mock.patch.object(
                main,
                '_order_sv_files',
                side_effect=lambda files, repo_root=None: list(files),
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
        try:
            main._build_wrapper(
                config=str(config_dir),
                processor=processor,
                context=10,
                model='qwen3:14b',
                processor_path=str(processor_path),
                output='outputs',
                convert=False,
                format=False,
            )
        finally:
            after = config_path.read_bytes()
            assert before == after, 'authored input config was mutated or written'

    return simulate_mock, before, config_path.read_bytes()


class StableDedupeOrderTests(unittest.TestCase):
    """Merging discovered and configured files keeps first-occurrence order."""

    def test_authored_order_wins_then_discovered_appended(self) -> None:
        with tempfile.TemporaryDirectory(prefix='order-test-') as root:
            root = Path(root)
            config_dir = root / 'config'
            processor_path = root / 'proc'
            processor_path.mkdir()

            # Discovered by the HDL pass.
            discovered = ['z.sv', 'a.sv', 'm.sv']
            # Configured files: 'a.sv' is a duplicate of a discovered file,
            # 'n.sv' is new and must be appended after the authored list.
            config_files = ['a.sv', 'n.sv']

            simulate_mock, before, after = build_wrapper_call(
                config_dir,
                'core',
                processor_path,
                discovered,
                config_files,
            )
            self.assertEqual(before, after)

            self.assertTrue(simulate_mock.called)
            simulation_files = simulate_mock.call_args.args[1]
            # Authored order wins: a.sv, n.sv. Newly discovered dependencies
            # (z.sv, m.sv) append in first-seen order.
            expected = [
                os.path.join(str(processor_path), name)
                for name in ['a.sv', 'n.sv', 'z.sv', 'm.sv']
            ]
            self.assertEqual(simulation_files, expected)

    def test_authored_order_wins_when_discovered_order_differs(self) -> None:
        """Authored selected RTL order comes first; discovered dependencies
        append in first-seen order with stable dedupe."""
        with tempfile.TemporaryDirectory(prefix='order-authored-wins-') as root:
            root = Path(root)
            config_dir = root / 'config'
            processor_path = root / 'proc'
            processor_path.mkdir()

            # Authored config order differs from the discovered order.
            discovered = ['z.sv', 'a.sv', 'm.sv']
            config_files = ['m.sv', 'a.sv']

            simulate_mock, before, after = build_wrapper_call(
                config_dir,
                'core',
                processor_path,
                discovered,
                config_files,
            )
            self.assertEqual(before, after)

            simulation_files = simulate_mock.call_args.args[1]
            # Authored order wins: m.sv, a.sv. Discovered z.sv is new and is
            # appended in its first-seen order.
            expected = [
                os.path.join(str(processor_path), name)
                for name in ['m.sv', 'a.sv', 'z.sv']
            ]
            self.assertEqual(simulation_files, expected)

    def test_discovered_extra_appended_in_first_seen_order(self) -> None:
        """Discovered extras with no configured overlap append in first-seen
        order after the exact configured-order list (exact simulated argv)."""
        with tempfile.TemporaryDirectory(prefix='order-extra-') as root:
            root = Path(root)
            config_dir = root / 'config'
            processor_path = root / 'proc'
            processor_path.mkdir()

            # Configured order anchors the result; discovered files are all new
            # extras and must be appended in first-seen order.
            discovered = ['p.sv', 'q.sv', 'r.sv']
            config_files = ['top.sv', 'ctrl.sv']

            simulate_mock, before, after = build_wrapper_call(
                config_dir,
                'core',
                processor_path,
                discovered,
                config_files,
            )
            self.assertEqual(before, after)

            self.assertTrue(simulate_mock.called)
            simulation_files = simulate_mock.call_args.args[1]
            # Exact simulated argv: configured order first, then discovered
            # extras in first-seen order.
            expected = [
                os.path.join(str(processor_path), name)
                for name in ['top.sv', 'ctrl.sv', 'p.sv', 'q.sv', 'r.sv']
            ]
            self.assertEqual(simulation_files, expected)

    def test_configured_only_duplicates_add_nothing(self) -> None:
        with tempfile.TemporaryDirectory(prefix='order-test-') as root:
            root = Path(root)
            config_dir = root / 'config'
            processor_path = root / 'proc'
            processor_path.mkdir()

            discovered = ['a.sv', 'b.sv']
            config_files = ['b.sv', 'a.sv']  # all duplicates, in different order

            simulate_mock, before, after = build_wrapper_call(
                config_dir,
                'core',
                processor_path,
                discovered,
                config_files,
            )
            self.assertEqual(before, after)

            simulation_files = simulate_mock.call_args.args[1]
            # Authored order wins; all configured files are duplicates of
            # nothing new, so the result is exactly the authored order.
            expected = [
                os.path.join(str(processor_path), name)
                for name in ['b.sv', 'a.sv']
            ]
            self.assertEqual(simulation_files, expected)

    def test_empty_discovered_keeps_configured_order(self) -> None:
        with tempfile.TemporaryDirectory(prefix='order-test-') as root:
            root = Path(root)
            config_dir = root / 'config'
            processor_path = root / 'proc'
            processor_path.mkdir()

            discovered = []
            config_files = ['x.sv', 'y.sv', 'z.sv']

            simulate_mock, before, after = build_wrapper_call(
                config_dir,
                'core',
                processor_path,
                discovered,
                config_files,
            )
            self.assertEqual(before, after)

            simulation_files = simulate_mock.call_args.args[1]
            expected = [
                os.path.join(str(processor_path), name)
                for name in ['x.sv', 'y.sv', 'z.sv']
            ]
            self.assertEqual(simulation_files, expected)


class InputImmutabilityTests(unittest.TestCase):
    """The authored input config must not be written on success or failure."""

    def test_config_not_written_on_successful_build(self) -> None:
        with tempfile.TemporaryDirectory(prefix='immutable-success-') as root:
            root = Path(root)
            config_dir = root / 'config'
            processor_path = root / 'proc'
            processor_path.mkdir()

            config_files = ['a.sv']
            _simulate_mock, before, after = build_wrapper_call(
                config_dir,
                'core',
                processor_path,
                discovered_files=['a.sv'],
                config_files=config_files,
            )
            self.assertEqual(before, after)
            self.assertEqual(
                after,
                json.dumps({'files': config_files, 'top_module': 'top'}).encode(),
            )

    def test_config_not_written_on_failed_build(self) -> None:
        with tempfile.TemporaryDirectory(prefix='immutable-failure-') as root:
            root = Path(root)
            config_dir = root / 'config'
            processor_path = root / 'proc'
            processor_path.mkdir()

            config_files = ['a.sv']
            with self.assertRaises(RuntimeError):
                build_wrapper_call(
                    config_dir,
                    'core',
                    processor_path,
                    discovered_files=['a.sv'],
                    config_files=config_files,
                    simulate_side_effect=RuntimeError('sim boom'),
                )
            # The config was captured inside build_wrapper_call's finally; re-read
            # the authored file to confirm it is still intact on disk.
            self.assertEqual(
                (config_dir / 'core.json').read_bytes(),
                json.dumps({'files': config_files, 'top_module': 'top'}).encode(),
            )


if __name__ == '__main__':
    unittest.main()
