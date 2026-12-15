"""Focused public-path checks for disposable source preparation."""

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main  # noqa: E402


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class SourcePreparationIsolationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='wrapper-isolation-', dir='/var/tmp')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config_dir = self.root / 'config'
        self.source_dir = self.root / 'source'
        self.output_dir = self.root / 'output'
        for path in (self.config_dir, self.source_dir, self.output_dir):
            path.mkdir()
        (self.source_dir / 'first.sv').write_text('module first; endmodule\n')
        (self.source_dir / 'second.sv').write_text('module second; endmodule\n')
        self.wrapper = self.output_dir / 'chip.sv'
        self.wrapper.write_text('known good\n')

    def config(self, script='', patch=''):
        path = self.config_dir / 'chip.json'
        path.write_text(json.dumps({
            'files': ['second.sv', 'first.sv'], 'top_module': 'chip',
            'pre_script': script,
            'patch': patch,
            'interface': {'bus_type': 'Wishbone', 'memory_interface': 'Single'},
            'connections': {'stub': 'stub'},
        }))
        return path

    def run_public(self):
        main.build_wrapper(str(self.config_dir), 'chip', 10, 'unused',
                           str(self.source_dir), str(self.output_dir), False, False)

    def test_failing_script_rewrites_only_disposable_source(self):
        config = self.config("printf 'changed\\n' > second.sv; exit 7")
        paths = [config, self.source_dir / 'second.sv', self.wrapper]
        before = [digest(path) for path in paths]
        with self.assertRaisesRegex(RuntimeError, 'pre-script failed with status 7'):
            self.run_public()
        self.assertEqual([digest(path) for path in paths], before)
        self.assertEqual(list(self.output_dir.iterdir()), [self.wrapper])

    def test_absolute_host_write_is_rejected(self):
        sentinel = self.root / 'host-sentinel'
        sentinel.write_text('untouched\n')
        config = self.config(f"printf 'breach' > '{sentinel}'")
        before = [digest(path) for path in (config, sentinel, self.wrapper)]
        with self.assertRaisesRegex(RuntimeError, 'pre-script failed'):
            self.run_public()
        self.assertEqual([digest(path) for path in (config, sentinel, self.wrapper)], before)

    def test_unavailable_and_failed_backend_reject_before_script(self):
        marker = self.root / 'marker'
        self.config(f"printf 'executed' > '{marker}'")
        with mock.patch('core.preparation_isolation.shutil.which', return_value=None):
            with self.assertRaisesRegex(RuntimeError, 'Unsupported preparation.*backend is unavailable'):
                self.run_public()
        self.assertFalse(marker.exists())
        with mock.patch('core.preparation_isolation.shutil.which', return_value='/missing/bwrap'):
            with self.assertRaisesRegex(RuntimeError, 'Unsupported preparation.*isolation unavailable'):
                self.run_public()
        self.assertFalse(marker.exists())
        with mock.patch('core.preparation_isolation.subprocess.run', return_value=
                        subprocess.CompletedProcess([], 1, '', 'bwrap failed')) as launch:
            with self.assertRaisesRegex(RuntimeError, 'Unsupported preparation.*isolation failed'):
                self.run_public()
        self.assertEqual(launch.call_count, 1)
        self.assertFalse(marker.exists())

    def test_no_preparation_uses_canonical_source_and_authored_order(self):
        config = self.config()
        source_hashes = [digest(path) for path in (
            config, self.source_dir / 'second.sv', self.source_dir / 'first.sv',
        )]
        validated = []

        def process(_processor, _top, files, _includes, _flags, source_root, **_kwargs):
            self.assertEqual(Path(source_root), self.source_dir)
            self.assertEqual(files, ['second.sv', 'first.sv'])
            return 'module chip; endmodule', [], [], [
                str(self.source_dir / name) for name in ('first.sv', 'second.sv')
            ]

        def render(_processor, _instance, _bus, _memory, output, *_args, **_kwargs):
            (Path(output) / 'chip.sv').write_text('validated canonical-source candidate\n')

        def validate(_processor, files, _flags, _output, **_kwargs):
            validated.append([Path(path) for path in files])

        with mock.patch.object(main.shutil, 'copytree', side_effect=AssertionError('unexpected source copy')), \
             mock.patch.object(main, 'process_verilog', side_effect=process), \
             mock.patch.object(main, '_order_sv_files', side_effect=lambda files, repo_root=None: files), \
             mock.patch.object(main, 'generate_instance', return_value=('instance', '', '')), \
             mock.patch.object(main, 'generate_wrapper', side_effect=render), \
             mock.patch.object(main, 'simulate_to_check', side_effect=validate):
            self.run_public()
        self.assertEqual(validated, [[self.source_dir / 'second.sv', self.source_dir / 'first.sv']])
        self.assertEqual(self.wrapper.read_text(), 'validated canonical-source candidate\n')
        self.assertEqual([digest(path) for path in (
            config, self.source_dir / 'second.sv', self.source_dir / 'first.sv',
        )], source_hashes)

    def test_success_promotes_validated_wrapper_in_source_order(self):
        subprocess.run(['git', 'init', '-q', str(self.source_dir)], check=True)
        comments = self.root / 'comments'
        comments.mkdir()
        patch = comments / 'source.patch'
        patch.write_text(
            'diff --git a/first.sv b/first.sv\n'
            '--- a/first.sv\n+++ b/first.sv\n'
            '@@ -1 +1 @@\n-module first; endmodule\n+module first; wire patched; endmodule\n'
        )
        config = self.config("printf 'module second; wire prepared; endmodule\\n' > second.sv", 'source.patch')
        inputs = (config, patch, self.source_dir / 'first.sv', self.source_dir / 'second.sv')
        before = [digest(path) for path in inputs]
        seen = []

        def process(_processor, _top, files, _includes, _flags, source_root, **_kwargs):
            self.assertEqual(files, ['second.sv', 'first.sv'])
            self.assertIn('prepared', (Path(source_root) / 'second.sv').read_text())
            self.assertIn('patched', (Path(source_root) / 'first.sv').read_text())
            return 'module chip; endmodule', [], [], [
                str(Path(source_root) / name) for name in ('first.sv', 'second.sv')
            ]

        def render(_processor, _instance, _bus, _memory, output, *_args, **_kwargs):
            (Path(output) / 'chip.sv').write_text('validated candidate\n')

        def validate(_processor, files, _flags, output, **_kwargs):
            seen.append([Path(path).name for path in files])
            self.assertEqual((Path(output) / 'chip.sv').read_text(), 'validated candidate\n')

        with mock.patch.object(main, 'process_verilog', side_effect=process), \
             mock.patch.object(main, '_order_sv_files', side_effect=lambda files, repo_root=None: files), \
             mock.patch.object(main, 'generate_instance', return_value=('instance', '', '')), \
             mock.patch.object(main, 'generate_wrapper', side_effect=render), \
             mock.patch.object(main, 'simulate_to_check', side_effect=validate):
            self.run_public()
        self.assertEqual(seen, [['second.sv', 'first.sv']])
        self.assertEqual(self.wrapper.read_text(), 'validated candidate\n')
        self.assertEqual([digest(path) for path in inputs], before)


if __name__ == '__main__':
    unittest.main()
