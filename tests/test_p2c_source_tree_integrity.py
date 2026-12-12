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

    def test_validation_reads_private_copy_and_original_mutation_blocks_promotion(self):
        for mutate in (False, True):
            with self.subTest(mutate=mutate), tempfile.TemporaryDirectory() as directory:
                config, source, output, nested, destination = self.fixture(directory)
                config_path = config / "chip.json"
                data = json.loads(config_path.read_text())
                data["interface"] = {"bus_type": "Wishbone", "memory_interface": "Single"}
                data["connections"] = {}
                config_path.write_text(json.dumps(data))
                private_roots = []

                def process(_processor, _top, files, include_dirs, _flags,
                            processor_path, **_kwargs):
                    private = Path(processor_path)
                    private_roots.append(private)
                    self.assertNotEqual(private, source)
                    self.assertEqual(files, ["top.sv"])
                    self.assertEqual(include_dirs, ["headers"])
                    copied = private / "headers/nested.vh"
                    self.assertEqual(copied.read_bytes(), b'`define WIDTH 1\n')
                    return ((private / "top.sv").read_text(), [],
                            [f'-I{private / "headers"}'], [str(private / "top.sv")])

                def render(_processor, _instance, _bus, _second_memory, output,
                           _assign_list, _create_signals, **_kwargs):
                    (Path(output) / "chip.sv").write_bytes(b'`define WIDTH 1\n')

                def validate(_processor, files, include_flags, _output, **_kwargs):
                    private = private_roots[0]
                    self.assertEqual(files, [str(private / "top.sv")])
                    self.assertEqual(include_flags, [f'-I{private / "headers"}'])
                    copied = private / "headers/nested.vh"
                    self.assertEqual(copied.read_bytes(), b'`define WIDTH 1\n')
                    if mutate:
                        nested.write_bytes(b'`define WIDTH 2\n')
                        self.assertEqual(copied.read_bytes(), b'`define WIDTH 1\n')

                with mock.patch.object(main, "process_verilog", side_effect=process), \
                     mock.patch.object(main, "generate_instance", return_value=(
                         "Processor u_processor ();", "", "")), \
                     mock.patch.object(main, "generate_wrapper", side_effect=render), \
                     mock.patch.object(main, "simulate_to_check", side_effect=validate):
                    def run():
                        main.build_wrapper(str(config), "chip", 0, "unused",
                                           str(source), str(output), False, False,
                                           source_tree_integrity=True)
                    if mutate:
                        with self.assertRaisesRegex(RuntimeError,
                                                    "Source-tree integrity changed"):
                            run()
                    else:
                        run()
                self.assertEqual(len(private_roots), 1)
                self.assertFalse(private_roots[0].exists())
                self.assertEqual(destination.read_bytes(),
                                 b"known-good" if mutate else b'`define WIDTH 1\n')

    def test_sealed_candidate_drift_preserves_known_good(self):
        with tempfile.TemporaryDirectory() as directory:
            config, source, output, _, destination = self.fixture(directory)
            checks = 0
            changed = False
            original = main.assert_source_tree

            def mutate_during_last_source_check(root, expected):
                nonlocal checks, changed
                checks += 1
                sealed = list(Path(directory).glob('.wrapper-promotion-*/chip.sv'))
                if sealed and not changed:
                    staged = list(Path(directory).glob('.wrapper-candidate-*/chip.sv'))
                    self.assertEqual(staged, [])
                    self.assertEqual(len(sealed), 1)
                    sealed[0].write_bytes(b"changed after sealing")
                    changed = True
                return original(root, expected)

            with mock.patch.object(main, "assert_source_tree",
                                   side_effect=mutate_during_last_source_check):
                with self.assertRaisesRegex(RuntimeError,
                                            "candidate changed before sealed promotion"):
                    self.build(config, source, output, enabled=True, mutate=False)
            self.assertTrue(changed)
            self.assertGreaterEqual(checks, 3)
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

    def test_out_of_tree_selection_rejects_before_private_copy(self):
        for field, value in (("files", ["../elsewhere.sv"]),
                             ("include_dirs", ["../elsewhere"]),
                             ("extra_flags", ["-I/elsewhere"])):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as directory:
                config, source, output, _, destination = self.fixture(directory)
                config_path = config / "chip.json"
                data = json.loads(config_path.read_text())
                data[field] = value
                config_path.write_text(json.dumps(data))
                with mock.patch.object(main, "_build_wrapper") as render:
                    with self.assertRaisesRegex(RuntimeError, "Source-tree integrity"):
                        main.build_wrapper(str(config), "chip", 0, "unused",
                                           str(source), str(output), False, False,
                                           source_tree_integrity=True)
                    render.assert_not_called()
                self.assertEqual(destination.read_bytes(), b"known-good")

    def test_nonliteral_or_unresolved_includes_reject_before_preprocessing(self):
        cases = (
            ('absolute', '`include "/tmp/external.vh"\nmodule chip; endmodule\n'),
            ('parent', '`include "../external.vh"\nmodule chip; endmodule\n'),
            ('macro', '`define HEADER "width.vh"\n`include `HEADER\nmodule chip; endmodule\n'),
            ('angle', '`include <width.vh>\nmodule chip; endmodule\n'),
            ('missing', '`include "missing.vh"\nmodule chip; endmodule\n'),
        )
        for label, text in cases:
            with self.subTest(label=label), tempfile.TemporaryDirectory() as directory:
                config, source, output, _, destination = self.fixture(directory)
                (source / "top.sv").write_text(text)
                with mock.patch.object(main, "_build_wrapper") as render:
                    with self.assertRaisesRegex(RuntimeError,
                                                "Source-tree integrity rejects .*include"):
                        main.build_wrapper(str(config), "chip", 0, "unused",
                                           str(source), str(output), False, False,
                                           source_tree_integrity=True)
                    render.assert_not_called()
                self.assertEqual(destination.read_bytes(), b"known-good")

    def test_literal_include_guard_is_opt_in(self):
        with tempfile.TemporaryDirectory() as directory:
            config, source, output, _, destination = self.fixture(directory)
            (source / "top.sv").write_text('`include "../external.vh"\nmodule chip; endmodule\n')
            self.build(config, source, output, enabled=False, mutate=False)
            self.assertEqual(destination.read_bytes(), b"validated-candidate")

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
