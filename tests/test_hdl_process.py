from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.hdl_process import _ghdl_work_library, validate_wrapper_simulation


class GhdlWorkLibraryTests(unittest.TestCase):
    def test_normalizes_processor_name(self) -> None:
        self.assertEqual(_ghdl_work_library("Rudi-RV32I"), "Rudi_RV32I")

    def test_prefixes_identifier_starting_with_digit(self) -> None:
        self.assertEqual(_ghdl_work_library("32-bit-core"), "processor_32_bit_core")

    def test_explicit_work_library_is_normalized(self) -> None:
        self.assertEqual(_ghdl_work_library("ignored", "my-work"), "my_work")


class SignatureMemoryTests(unittest.TestCase):
    def test_missing_explicit_memory_file_is_a_setup_failure(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            wrapper = root / "wrapper.sv"
            wrapper.write_text("module processorci_top; endmodule\n")
            result = validate_wrapper_simulation(
                "fixture", [], [], wrapper_path=wrapper, build_dir=root / "build",
                memory_file=root / "missing.hex",
            )
            self.assertEqual(result["status"], "missing_memory_file")
            self.assertIn("missing.hex", result["reason"])

    def test_vhdl_rejects_unsupported_data_width_before_build(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            wrapper = root / "wrapper.vhd"
            wrapper.write_text("entity processorci_top is end entity;\n")
            for second_memory in (False, True):
                with self.subTest(second_memory=second_memory):
                    build = root / f"build-{second_memory}"
                    with mock.patch("core.hdl_process._run_capture") as run:
                        with self.assertRaisesRegex(
                            ValueError, "VHDL validation supports only data_memory_width=32"
                        ):
                            validate_wrapper_simulation(
                                "fixture", [], [], wrapper_path=wrapper,
                                build_dir=build, is_vhdl=True,
                                second_memory=second_memory,
                                data_memory_width=64,
                            )
                    run.assert_not_called()
                    self.assertFalse(build.exists())


# Frozen built-in Verilator control segments captured from the historical
# compatibility command. These literals pin the command contract; they are not
# derived from any implementation helper.
COMPATIBILITY_BUILTIN_SEGMENT = [
    'verilator', '--cc', '--exe', '--build', '--trace', '--no-assert',
    '--timing', '--bbox-unsup', '-Wno-fatal',
    '-DSIMULATION', '-DSYNTHESIS', '-DSYNTH', '-DEN_EXCEPT', '-DEN_RVZICSR',
    '-Wall',
    '-Wno-PROCASSWIRE', '-Wno-UNOPTFLAT', '-Wno-IMPLICIT', '-Wno-TIMESCALEMOD',
    '-Wno-UNUSED', '-Wno-EOFNEWLINE', '-Wno-DECLFILENAME', '-Wno-DEFOVERRIDE',
    '-Wno-PINCONNECTEMPTY', '-Wno-PINMISSING', '-Wno-WIDTHEXPAND',
    '-Wno-IMPLICITSTATIC', '-Wno-MODDUP', '-Wno-style', '-Wno-BLKANDNBLK',
    '-Wno-SYMRSVDWORD', '-Wno-STMTDLY', '-Wno-SELRANGE',
    '--top-module', 'verification_top', '--quiet', '--Mdir', 'build',
]

STRICT_BUILTIN_SEGMENT = [
    'verilator', '--cc', '--exe', '--build', '--trace', '--timing',
    '-DSIMULATION', '-Wall',
    '--top-module', 'verification_top', '--quiet', '--Mdir', 'build',
]

STRICT_OMITTED_CONTROLS = [
    '--no-assert',
    '--bbox-unsup',
    '-Wno-fatal',
    '-DSYNTHESIS',
    '-DSYNTH',
    '-DEN_EXCEPT',
    '-DEN_RVZICSR',
]


class SimulationModeCommandCaptureTests(unittest.TestCase):
    """Command-construction tests: _run_capture is mocked to a compile
    failure so the actual verilator argv is inspected without running any
    simulator. These tests make no claim about real-core compilation."""

    def _setup(self, root: Path) -> dict:
        wrapper = root / "wrapper.sv"
        wrapper.write_text("module processorci_top; endmodule\n")
        source = root / "core_source.sv"
        source.write_text("module core_source; endmodule\n")
        memory = root / "memory.hex"
        memory.write_text("@00\n3c000005\n")
        return {
            "wrapper": wrapper,
            "source": source,
            "memory": memory,
            "build": root / "build",
        }

    def _capture(self, paths: dict, **overrides):
        """Run validate_wrapper_simulation with a failing mocked _run_capture
        and return (result, mock). The mocked compile failure keeps the
        structured compile_error path so result['command'] is the exact
        verilator argv."""
        failure = subprocess.CompletedProcess(
            ["verilator"], 1, "", "simulated compile failure"
        )
        kwargs = dict(
            files_list=[str(paths["source"])],
            include_flags=["-Iprobe-inc"],
            wrapper_path=paths["wrapper"],
            build_dir=paths["build"],
            memory_file=paths["memory"],
        )
        kwargs.update(overrides)
        with mock.patch(
            "core.hdl_process._run_capture", return_value=failure
        ) as run:
            result = validate_wrapper_simulation("probe", **kwargs)
        return result, run

    def test_compatibility_default_keeps_frozen_command_segment(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = self._setup(root)

            result, run = self._capture(paths)
            cmd = run.call_args.args[0]
            self.assertEqual(run.call_count, 1)

            # Exact list comparison for the default compatibility command.
            self.assertEqual(cmd[: len(COMPATIBILITY_BUILTIN_SEGMENT)],
                             COMPATIBILITY_BUILTIN_SEGMENT)
            # Key existing controls are retained.
            for control in ("--no-assert", "--bbox-unsup", "-Wno-fatal",
                            "-DSIMULATION", "-DSYNTHESIS", "-DSYNTH",
                            "-DEN_EXCEPT", "-DEN_RVZICSR", "-Wall",
                            "-Wno-UNOPTFLAT", "-Wno-style"):
                self.assertIn(control, cmd)

            # Scaffold, caller flags, sources and includes stay after the
            # built-in segment, and the command is returned verbatim.
            tail = cmd[len(COMPATIBILITY_BUILTIN_SEGMENT):]
            self.assertTrue(tail[0].endswith("soc_main.cpp"))
            self.assertIn("-Iprobe-inc", tail)
            self.assertIn(str(paths["source"]), tail)
            self.assertTrue(tail[-2:] == ["-CFLAGS", "-std=c++17"])
            self.assertEqual(result["status"], "compile_error")
            self.assertEqual(result["command"], cmd)

            # Explicit 'compatibility' behaves identically to the default.
            explicit, _ = self._capture(paths, simulation_mode="compatibility")
            self.assertEqual(explicit["command"], result["command"])

    def test_compatibility_build_path_and_source_order(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = self._setup(root)
            result, run = self._capture(paths)
            cmd = run.call_args.args[0]

            # Per-test build path is the capture cwd; --Mdir stays relative.
            self.assertEqual(Path(run.call_args.args[1]).resolve(),
                             paths["build"].resolve())
            self.assertEqual(cmd[cmd.index("--Mdir") + 1], "build")
            self.assertTrue(paths["build"].is_dir())

            # Source ordering: files_list first, then rendered harness top,
            # wrapper, rendered memory, bus adapters, then include flags.
            from core import INTERNAL_DIR
            order = [
                str(paths["source"]),
                str(paths["build"] / "verification_top.sv"),
                str(paths["wrapper"]),
                str(paths["build"] / "memory.sv"),
                f"{INTERNAL_DIR}/axi4_to_wishbone.sv",
                f"{INTERNAL_DIR}/axi4lite_to_wishbone.sv",
                f"{INTERNAL_DIR}/ahblite_to_wishbone.sv",
                "-Iprobe-inc",
                f"-I{paths['wrapper'].parent}",
            ]
            indices = [cmd.index(item) for item in order]
            self.assertEqual(indices, sorted(indices))
            self.assertEqual(cmd[cmd.index("-CFLAGS") - 1],
                             f"-I{paths['wrapper'].parent}")
            self.assertEqual(result["command"], cmd)

    def test_strict_omits_unreviewed_builtin_controls(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = self._setup(root)
            result, run = self._capture(paths, simulation_mode="strict")
            cmd = run.call_args.args[0]
            self.assertEqual(run.call_count, 1)

            # Exact strict built-in segment: scaffold plus only -DSIMULATION
            # and -Wall of the built-in defines/warning controls.
            self.assertEqual(cmd[: len(STRICT_BUILTIN_SEGMENT)],
                             STRICT_BUILTIN_SEGMENT)
            for control in STRICT_OMITTED_CONTROLS:
                self.assertNotIn(control, cmd)
            self.assertFalse(
                [flag for flag in cmd if flag.startswith("-Wno-")],
                f"strict command still carries -Wno-* flags: {cmd}",
            )
            self.assertIn("-DSIMULATION", cmd)
            self.assertIn("-Wall", cmd)

            # Failure remains a structured compile_error with the exact
            # command, not a false validation pass.
            self.assertEqual(result["status"], "compile_error")
            self.assertEqual(result["stage"], "compile")
            self.assertEqual(result["reason"], "simulated compile failure")
            self.assertEqual(result["command"], cmd)
            self.assertNotEqual(result["status"], "pass")

    def test_strict_appends_caller_extra_flags_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = self._setup(root)
            # Allowed caller flags still append. --lint-only filtering is
            # pre-existing behavior and stays.
            result, run = self._capture(
                paths,
                simulation_mode="strict",
                extra_flags=["--lint-only", "-DUSER_OPTION=1",
                             "+define+SYNTHESIS_EXTRA=1", "-Wno-UNUSED"],
                strict_warning_waivers={"-Wno-UNUSED": "reviewed fixture unused signal"},
                strict_define_reviews={
                    "-DUSER_OPTION=1": "selected fixture option has no assertion effect",
                    "+define+SYNTHESIS_EXTRA=1": "selected fixture ignores this distinct name",
                },
            )
            cmd = run.call_args.args[0]

            self.assertNotIn("--lint-only", cmd)
            self.assertEqual(cmd.count("-DUSER_OPTION=1"), 1)
            self.assertNotIn("-Wno-fatal", cmd)
            self.assertIn("+define+SYNTHESIS_EXTRA=1", cmd)
            self.assertIn("-Wno-UNUSED", cmd)
            # Caller flags append after the strict built-in segment, before
            # soc_main.cpp and the sources.
            segment_end = cmd.index("--Mdir") + 1
            extra_start = cmd.index("-DUSER_OPTION=1")
            self.assertEqual(extra_start, segment_end + 1)
            self.assertEqual(result["command"], cmd)

    def test_strict_warning_waivers_need_exact_per_run_reasons(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = self._setup(root)
            for source in ("extra_flags", "include_flags"):
                for waivers in (None, {"-Wno-UNUSED": "different warning"},
                                {"-Wno-WIDTH": " "}):
                    with self.subTest(source=source, waivers=waivers):
                        build = root / f"unreviewed-{source}-{len(str(waivers))}"
                        with self.assertRaises(ValueError):
                            self._capture(
                                {**paths, "build": build}, simulation_mode="strict",
                                strict_warning_waivers=waivers,
                                **{source: ["-Wno-WIDTH"]},
                            )
                        self.assertFalse(build.exists())

            with self.assertRaisesRegex(ValueError, "unused"):
                self._capture(
                    {**paths, "build": root / "unused"}, simulation_mode="strict",
                    strict_warning_waivers={"-Wno-UNUSED": "not selected"},
                )
            self.assertFalse((root / "unused").exists())

            strict, run = self._capture(paths, simulation_mode="strict")
            self.assertEqual(strict["status"], "compile_error")
            self.assertNotIn("-Wno-", " ".join(run.call_args.args[0]))

            compat, run = self._capture(paths, extra_flags=["-Wno-WIDTH"])
            self.assertEqual(compat["status"], "compile_error")
            self.assertIn("-Wno-WIDTH", run.call_args.args[0])

    def test_strict_rejects_historical_caller_defines_before_build(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = self._setup(root)
            failure = subprocess.CompletedProcess(
                ["verilator"], 1, "", "simulated compile failure"
            )
            kept_build = root / "kept-build"
            kept_build.mkdir()
            marker = kept_build / "marker"
            marker.write_text("keep")
            for name in ("SYNTHESIS", "SYNTH", "EN_EXCEPT", "EN_RVZICSR"):
                for token in (
                    f"-D{name}", f"-D{name}=1",
                    f"+define+{name}", f"+define+{name}=1",
                    f"+define+USER_OPTION=1+{name}=1",
                ):
                    for source in ("extra_flags", "include_flags"):
                        with self.subTest(name=name, token=token, source=source):
                            build = root / "fresh-build"
                            include = ["-Iprobe-inc"]
                            extra = None
                            if source == "extra_flags":
                                extra = [token]
                            else:
                                include.append(token)
                            with mock.patch(
                                "core.hdl_process._run_capture", return_value=failure
                            ) as run:
                                with self.assertRaises(ValueError) as ctx:
                                    validate_wrapper_simulation(
                                        "probe", [str(paths["source"])], include,
                                        extra_flags=extra, wrapper_path=paths["wrapper"],
                                        build_dir=build, memory_file=paths["memory"],
                                        simulation_mode="strict",
                                    )
                            run.assert_not_called()
                            self.assertFalse(build.exists())
                            message = str(ctx.exception)
                            self.assertIn(source, message)
                            self.assertIn(token, message)
                            self.assertIn(name, message)
                            with mock.patch("core.hdl_process._run_capture") as run:
                                with self.assertRaises(ValueError):
                                    validate_wrapper_simulation(
                                        "probe", [str(paths["source"])], include,
                                        extra_flags=extra,
                                        wrapper_path=paths["wrapper"],
                                        build_dir=kept_build,
                                        memory_file=paths["memory"],
                                        simulation_mode="strict",
                                    )
                            run.assert_not_called()
                            self.assertEqual(marker.read_text(), "keep")

    def test_historical_defines_still_append_in_compatibility(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            paths = self._setup(Path(directory))
            for token in ("-DSYNTHESIS=1", "+define+SYNTH=1",
                          "+define+USER_OPTION=1+EN_EXCEPT=1"):
                for source in ("extra_flags", "include_flags"):
                    with self.subTest(token=token, source=source):
                        result, run = self._capture(paths, **{source: [token]})
                        cmd = run.call_args.args[0]
                        self.assertEqual(result["status"], "compile_error")
                        self.assertEqual(result["command"], cmd)
                        self.assertIn(token, cmd)

    def test_strict_allows_unrelated_and_case_distinct_defines(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            paths = self._setup(Path(directory))
            for token in (
                "-DSYNTHESIS_EXTRA=1", "-DSYNTH_extra", "-Dsynthesis",
                "+define+EN_EXCEPT_EXTRA=1", "+define+en_rvzicsr=1",
                "+define+USER_OPTION=1+SYNTHESIS_EXTRA=1",
            ):
                for source in ("extra_flags", "include_flags"):
                    with self.subTest(token=token, source=source):
                        result, run = self._capture(
                            paths, simulation_mode="strict",
                            strict_define_reviews={token: "reviewed test-only distinct macro"},
                            **{source: [token]}
                        )
                        cmd = run.call_args.args[0]
                        self.assertEqual(result["status"], "compile_error")
                        self.assertEqual(result["command"], cmd)
                        self.assertIn(token, cmd)

    def test_strict_requires_exact_review_for_caller_defines(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            paths = self._setup(Path(directory))
            for source in ('extra_flags', 'include_flags'):
                with self.subTest(source=source):
                    build = Path(directory) / f'unreviewed-{source}'
                    selected = {'include_flags': ['-DUNREVIEWED=1'] if source == 'include_flags' else [],
                                'extra_flags': ['-DUNREVIEWED=1'] if source == 'extra_flags' else []}
                    with mock.patch('core.hdl_process._run_capture') as run:
                        with self.assertRaisesRegex(ValueError, 'strict caller defines'):
                            validate_wrapper_simulation(
                                'probe', [str(paths['source'])],
                                **selected,
                                wrapper_path=paths['wrapper'], build_dir=build,
                                memory_file=paths['memory'], simulation_mode='strict',
                            )
                    run.assert_not_called()
                    self.assertFalse(build.exists())
            for reviews in ({'-DOTHER=1': 'unused'},
                            {'-DUSER=1': ' '},
                            {'-DUSER=1': 'reviewed', '-DBAD NAME': 'bad'}):
                with self.subTest(reviews=reviews):
                    with mock.patch('core.hdl_process._run_capture') as run:
                        with self.assertRaises(ValueError):
                            validate_wrapper_simulation(
                                'probe', [str(paths['source'])], [],
                                extra_flags=['-DUSER=1'], wrapper_path=paths['wrapper'],
                                build_dir=Path(directory) / 'bad-reviews',
                                memory_file=paths['memory'], simulation_mode='strict',
                                strict_define_reviews=reviews,
                            )
                    run.assert_not_called()

    def test_strict_second_memory_define_still_appends(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = self._setup(root)
            paths['wrapper'].write_text(
                'module processorci_top(\n'
                '  output logic [7:0] data_mem_sel,\n'
                '  output logic [63:0] data_mem_data_out,\n'
                '  input logic [63:0] data_mem_data_in\n'
                '); endmodule\n')
            result, run = self._capture(
                paths, simulation_mode="strict", second_memory=True,
                data_memory_width=64,
            )
            cmd = run.call_args.args[0]

            # The second-memory harness define selects actual harness
            # topology, so it appends in strict mode as well, after the
            # CFLAGS tail.
            self.assertIn("-DENABLE_SECOND_MEMORY", cmd)
            self.assertIn("-DRVBENCH_DATA_MEM_WIDTH=64", cmd)
            self.assertGreater(cmd.index("-DENABLE_SECOND_MEMORY"),
                               cmd.index("-std=c++17"))
            self.assertEqual(result["status"], "compile_error")
            self.assertEqual(result["command"], cmd)

    def test_strict_rejects_forbidden_caller_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = self._setup(root)
            failure = subprocess.CompletedProcess(
                ["verilator"], 1, "", "simulated compile failure"
            )

            def run_strict(build_dir, token, source):
                include = ["-Iprobe-inc"]
                extra = None
                if source == "extra_flags":
                    extra = [token]
                else:
                    include = ["-Iprobe-inc", token]
                with mock.patch(
                    "core.hdl_process._run_capture", return_value=failure
                ) as run:
                    with self.assertRaises(ValueError) as ctx:
                        validate_wrapper_simulation(
                            "probe",
                            files_list=[str(paths["source"])],
                            include_flags=include,
                            extra_flags=extra,
                            wrapper_path=paths["wrapper"],
                            build_dir=build_dir,
                            memory_file=paths["memory"],
                            simulation_mode="strict",
                        )
                return run, str(ctx.exception)

            # Each forbidden token in either caller list raises before
            # _run_capture, creates no fresh build path, and leaves an
            # existing build/build marker untouched.
            for token in ("--no-assert", "--no-assert-case",
                          "--bbox-unsup", "-Wno-fatal", "--no-stop-fail"):
                for source in ("extra_flags", "include_flags"):
                    label = f"{source}-{token.strip('-')}"

                    fresh_build = root / f"fresh-{label}"
                    run, message = run_strict(fresh_build, token, source)
                    run.assert_not_called()
                    self.assertFalse(fresh_build.exists())
                    self.assertIn("strict", message)
                    self.assertIn(token, message)
                    self.assertIn(source, message)

                    kept_build = root / f"kept-{label}"
                    (kept_build / "build").mkdir(parents=True)
                    marker = kept_build / "build" / "marker"
                    marker.write_text("keep")
                    run, _ = run_strict(kept_build, token, source)
                    run.assert_not_called()
                    self.assertTrue(marker.exists())

            # Compatibility passthrough is unchanged: the caller's
            # --no-assert still appends after the built-in segment (which
            # carries its own copy, hence the count of two).
            compat_result, compat_run = self._capture(
                paths, extra_flags=["--no-assert"]
            )
            compat_cmd = compat_run.call_args.args[0]
            self.assertEqual(compat_result["status"], "compile_error")
            self.assertEqual(compat_cmd.count("--no-assert"), 2)
            self.assertEqual(
                compat_cmd[compat_cmd.index("--Mdir") + 2], "--no-assert"
            )

            # Both newly forbidden tokens still pass through either caller
            # list in compatibility mode, at their original argv positions.
            for token in ("--bbox-unsup", "-Wno-fatal", "--no-stop-fail"):
                for source in ("extra_flags", "include_flags"):
                    flags = {source: [token]}
                    compat_result, compat_run = self._capture(paths, **flags)
                    compat_cmd = compat_run.call_args.args[0]
                    self.assertEqual(compat_result["status"], "compile_error")
                    self.assertEqual(compat_result["command"], compat_cmd)
                    if source == "extra_flags":
                        self.assertEqual(
                            compat_cmd[compat_cmd.index("--Mdir") + 2], token
                        )
                    else:
                        self.assertEqual(
                            compat_cmd[compat_cmd.index("-CFLAGS") - 2], token
                        )

            # Strict still appends one benign user define unchanged.
            strict_result, strict_run = self._capture(
                paths, simulation_mode="strict", extra_flags=["-DUSER_OPTION=1"],
                strict_define_reviews={"-DUSER_OPTION=1": "reviewed test-only option"},
            )
            strict_cmd = strict_run.call_args.args[0]
            self.assertEqual(strict_result["status"], "compile_error")
            self.assertIn("-DUSER_OPTION=1", strict_cmd)
            self.assertNotIn("--no-assert", strict_cmd)

    def test_strict_rejects_caller_response_files_before_build(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = self._setup(root)
            response_file = root / "disable-assertions.f"
            response_file.write_text("--no-assert\n")
            failure = subprocess.CompletedProcess(
                ["verilator"], 1, "", "simulated compile failure"
            )
            for switch in ("-f", "-F"):
                for source in ("extra_flags", "include_flags"):
                    with self.subTest(switch=switch, source=source):
                        flags = [switch, str(response_file)]
                        include = ["-Iprobe-inc"]
                        extra = None
                        if source == "extra_flags":
                            extra = flags
                        else:
                            include.extend(flags)
                        build = root / f"strict-{source}-{switch[1]}"
                        with mock.patch(
                            "core.hdl_process._run_capture", return_value=failure
                        ) as run:
                            with self.assertRaises(ValueError) as ctx:
                                validate_wrapper_simulation(
                                    "probe", files_list=[str(paths["source"])],
                                    include_flags=include, extra_flags=extra,
                                    wrapper_path=paths["wrapper"], build_dir=build,
                                    memory_file=paths["memory"], simulation_mode="strict",
                                )
                        run.assert_not_called()
                        self.assertFalse(build.exists())
                        self.assertIn(source, str(ctx.exception))
                        self.assertIn(switch, str(ctx.exception))

                        compat_result, compat_run = self._capture(
                            paths, **{source: flags}
                        )
                        command = compat_run.call_args.args[0]
                        self.assertEqual(compat_result["status"], "compile_error")
                        self.assertEqual(command[command.index(switch) + 1],
                                         str(response_file))

    def test_strict_rejects_standalone_define_switch_before_build(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = self._setup(root)
            flags = ["-D", "SYNTHESIS=1"]
            for source in ("extra_flags", "include_flags"):
                with self.subTest(source=source):
                    build = root / f"strict-{source}"
                    include = ["-Iprobe-inc"]
                    extra = None
                    if source == "extra_flags":
                        extra = flags
                    else:
                        include.extend(flags)
                    with mock.patch("core.hdl_process._run_capture") as run:
                        with self.assertRaises(ValueError) as ctx:
                            validate_wrapper_simulation(
                                "probe", [str(paths["source"])], include,
                                extra_flags=extra, wrapper_path=paths["wrapper"],
                                build_dir=build, memory_file=paths["memory"],
                                simulation_mode="strict",
                            )
                    run.assert_not_called()
                    self.assertFalse(build.exists())
                    self.assertIn(source, str(ctx.exception))
                    self.assertIn("'-D'", str(ctx.exception))

                    result, run = self._capture(paths, **{source: flags})
                    command = run.call_args.args[0]
                    self.assertEqual(result["status"], "compile_error")
                    self.assertEqual(command[command.index("-D") + 1],
                                     "SYNTHESIS=1")

    def test_invalid_simulation_mode_fails_before_build_directory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = self._setup(root)

            # A fresh build directory must not be created for an invalid mode.
            fresh_build = root / "fresh-build"
            with self.assertRaises(ValueError):
                self._capture(
                    {**paths, "build": fresh_build},
                    simulation_mode="bogus",
                )
            self.assertFalse(fresh_build.exists())

            # An existing build directory must not be created/deleted or have
            # its generated build subdirectory removed either.
            kept_build = root / "kept-build"
            (kept_build / "build").mkdir(parents=True)
            marker = kept_build / "build" / "marker"
            marker.write_text("keep")
            with self.assertRaises(ValueError):
                self._capture(
                    {**paths, "build": kept_build},
                    simulation_mode="Strict",
                )
            self.assertTrue(marker.exists())

            # VHDL strict is a narrow VHDL-2008 default-library profile.
            # The existing helper supplies an include flag; this must fail
            # before creating a build directory or invoking GHDL.
            vhdl_build = root / "vhdl-build"
            with self.assertRaisesRegex(ValueError, "does not accept caller tool flags"):
                self._capture(
                    {**paths, "build": vhdl_build},
                    simulation_mode="strict", is_vhdl=True,
                )
            self.assertFalse(vhdl_build.exists())

    def test_strict_vhdl_profile_forwards_only_reviewed_ghdl_options(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = self._setup(root)
            paths["wrapper"] = root / "wrapper.vhd"
            paths["wrapper"].write_text("entity processorci_top is end entity;\n")
            paths["source"] = root / "source.vhd"
            paths["source"].write_text("entity source is end entity;\n")
            selected = {**paths, "build": root / "strict-vhdl-build"}
            result, run = self._capture(
                selected, is_vhdl=True, simulation_mode="strict",
                include_flags=[],
            )
            self.assertEqual(result["status"], "compile_error")
            self.assertEqual(run.call_args.args[0][:3], ["ghdl", "-i", "--std=08"])

            rejected = (
                {"extra_flags": ["--assert-level=none"]},
                {"include_flags": ["-Iunreviewed"]},
                {"vhdl_standard": "93c"},
                {"vhdl_work_library": "custom"},
                {"vhdl_source_libraries": ["custom"]},
                {"vhdl_generics": {"DISABLE_ASSERT": True}},
                {"t02x_bundled_sink_contract": True},
            )
            for index, controls in enumerate(rejected):
                with self.subTest(controls=controls):
                    build = root / f"rejected-{index}"
                    with self.assertRaises(ValueError):
                        self._capture(
                            {**paths, "build": build}, is_vhdl=True,
                            simulation_mode="strict",
                            **{"include_flags": [], **controls},
                        )
                    self.assertFalse(build.exists())


if __name__ == "__main__":
    unittest.main()
