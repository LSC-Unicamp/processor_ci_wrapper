"""Public-route proof that unlisted in-tree header drift blocks promotion."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import main  # noqa: E402
from core import source_tree_integrity as tree  # noqa: E402


class SourceTreeIntegrityTest(unittest.TestCase):
    def fixture(self, directory):
        root = Path(directory)
        config = root / "config"
        source = root / "source"
        output = root / "output"
        config.mkdir()
        source.mkdir()
        output.mkdir()
        (source / "top.sv").write_text('`include "width.vh"\nmodule chip; endmodule\n')
        headers = source / "headers"
        headers.mkdir()
        (headers / "width.vh").write_text('`include "nested.vh"\n')
        nested = headers / "nested.vh"
        nested.write_text('`define WIDTH 1\n')
        (config / "chip.json").write_text(json.dumps({
            "top_module": "chip", "files": ["top.sv"],
            "include_dirs": ["headers"],
        }))
        destination = output / "chip.sv"
        destination.write_bytes(b"known-good")
        return config, source, output, nested, destination

    def build(self, config, source, output, *, enabled, mutate):
        def render(**kwargs):
            (Path(kwargs["output"]) / "chip.sv").write_bytes(b"validated-candidate")
            if mutate:
                (source / "headers/nested.vh").write_text('`define WIDTH 2\n')
        with mock.patch.object(main, "_build_wrapper", side_effect=render):
            main.build_wrapper(str(config), "chip", 0, "unused", str(source),
                               str(output), False, False,
                               source_tree_integrity=enabled)

    def test_unlisted_nested_header_mutation_preserves_known_good(self):
        with tempfile.TemporaryDirectory() as directory:
            config, source, output, _, destination = self.fixture(directory)
            with self.assertRaisesRegex(RuntimeError, "Source-tree integrity changed"):
                self.build(config, source, output, enabled=True, mutate=True)
            self.assertEqual(destination.read_bytes(), b"known-good")

    def test_unchanged_control_promotes_exact_candidate(self):
        with tempfile.TemporaryDirectory() as directory:
            config, source, output, _, destination = self.fixture(directory)
            self.build(config, source, output, enabled=True, mutate=False)
            self.assertEqual(destination.read_bytes(), b"validated-candidate")

    def test_sealed_candidate_drift_preserves_known_good(self):
        with tempfile.TemporaryDirectory() as directory:
            config, source, output, _, destination = self.fixture(directory)
            checks = 0
            original = main.assert_source_tree

            def mutate_during_last_source_check(root, expected):
                nonlocal checks
                checks += 1
                if checks == 3:
                    staged = list(Path(directory).glob('.wrapper-candidate-*/chip.sv'))
                    self.assertEqual(staged, [])
                    sealed = list(Path(directory).glob('.wrapper-promotion-*/chip.sv'))
                    self.assertEqual(len(sealed), 1)
                    sealed[0].write_bytes(b"changed after sealing")
                return original(root, expected)

            with mock.patch.object(main, "assert_source_tree",
                                   side_effect=mutate_during_last_source_check):
                with self.assertRaisesRegex(RuntimeError,
                                            "candidate changed before sealed promotion"):
                    self.build(config, source, output, enabled=True, mutate=False)
            self.assertEqual(checks, 3)
            self.assertEqual(destination.read_bytes(), b"known-good")
            self.assertEqual(list(Path(directory).glob('.wrapper-promotion-*')), [])

    def test_omitted_mode_retains_legacy_behavior(self):
        with tempfile.TemporaryDirectory() as directory:
            config, source, output, nested, destination = self.fixture(directory)
            self.build(config, source, output, enabled=False, mutate=True)
            self.assertEqual(nested.read_text(), '`define WIDTH 2\n')
            self.assertEqual(destination.read_bytes(), b"validated-candidate")

    def test_symlink_and_caps_fail_before_render(self):
        with tempfile.TemporaryDirectory() as directory:
            config, source, output, _, destination = self.fixture(directory)
            (source / "linked.vh").symlink_to(source / "headers/nested.vh")
            with mock.patch.object(main, "_build_wrapper") as render:
                with self.assertRaisesRegex(RuntimeError, "rejects symlink"):
                    main.build_wrapper(str(config), "chip", 0, "unused", str(source),
                                       str(output), False, False,
                                       source_tree_integrity=True)
                render.assert_not_called()
            self.assertEqual(destination.read_bytes(), b"known-good")
            (source / "linked.vh").unlink()
            (source / ".git").symlink_to(source / "headers")
            with self.assertRaisesRegex(RuntimeError, "rejects symlink"):
                tree.snapshot_source_tree(source)
            (source / ".git").unlink()
            with mock.patch.object(tree, "MAX_BYTES", 1):
                with self.assertRaisesRegex(RuntimeError, "byte cap exceeded"):
                    tree.snapshot_source_tree(source)
            with mock.patch.object(tree, "MAX_FILES", 1):
                with self.assertRaisesRegex(RuntimeError, "file-count cap exceeded"):
                    tree.snapshot_source_tree(source)

    def test_unsupported_routes_reject(self):
        with tempfile.TemporaryDirectory() as directory:
            config, source, output, _, destination = self.fixture(directory)
            with self.assertRaisesRegex(ValueError, "supports only unprepared generated SV"):
                main.build_wrapper(str(config), "chip", 0, "unused", str(source),
                                   str(output), False, False, override_hdl_type=True,
                                   source_tree_integrity=True)
            self.assertEqual(destination.read_bytes(), b"known-good")
            with self.assertRaisesRegex(ValueError, "output outside selected source root"):
                main.build_wrapper(str(config), "chip", 0, "unused", str(source),
                                   str(source / "generated"), False, False,
                                   source_tree_integrity=True)

    def test_cli_forwards_only_explicit_opt_in(self):
        for selected in (False, True):
            with self.subTest(selected=selected):
                argv = ["main.py", "-p", "chip", "-P", "/tmp/source"]
                if selected:
                    argv.append("--source-tree-integrity")
                with mock.patch.object(sys, "argv", argv), \
                     mock.patch.object(main, "build_wrapper") as build:
                    main.main()
                self.assertEqual(build.call_args.kwargs["source_tree_integrity"], selected)


if __name__ == "__main__":
    unittest.main()
