"""Bounded P1-D case isolation against the existing signature validator."""

import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core.per_test_validation import TestCase, run_per_test_validation
from core.hdl_process import _result


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
MEMORY = ROOT / "internal" / "memory.hex"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class PerTestValidationTests(unittest.TestCase):
    def test_opt_in_versioned_batch_report_preserves_per_case_evidence(self):
        with tempfile.TemporaryDirectory(prefix='wrapper-per-test-report-') as temp:
            root = Path(temp)
            wrapper = root / 'wrapper.sv'
            source = root / 'core.sv'
            image = root / 'image.hex'
            wrapper.write_text('module processorci_top; endmodule\n')
            source.write_text('module core; endmodule\n')
            image.write_bytes(b'00000013\n')
            results = (
                _result('p', str(wrapper), None, 'pass', 'runtime', 'signature only',
                        smoke_only=True, signature_found=True),
                _result('p', str(wrapper), None, 'compile_error', 'compile', 'bad source',
                        signature_found=False, command=['verilator', '--build']),
            )
            report_path = root / 'batch.json'
            with mock.patch('core.per_test_validation.validate_wrapper_simulation',
                            side_effect=results) as validator:
                run_per_test_validation(
                    (TestCase('smoke', image, 10, 20), TestCase('broken', image, 30, 40)),
                    cpu_name='p', files_list=[str(source)], include_flags=[],
                    wrapper_path=wrapper, build_dir=root / 'builds',
                    report_path=report_path)
            self.assertEqual(validator.call_count, 2)
            report = json.loads(report_path.read_text())
            self.assertEqual(report['schema_version'], 'per-test-validation/v1')
            self.assertEqual(report['selected_source_sha256'][str(wrapper)], digest(wrapper))
            self.assertEqual(report['selected_source_sha256'][str(source)], digest(source))
            self.assertEqual([row['test_id'] for row in report['cases']], ['smoke', 'broken'])
            self.assertEqual([row['report']['status_level'] for row in report['cases']],
                             ['smoke', 'failed'])
            self.assertEqual(report['cases'][1]['report']['command'], ['verilator', '--build'])
            self.assertEqual(report['first_failure']['test_id'], 'broken')
            self.assertEqual(report['cases'][0]['instruction_sha256'], digest(image))
            with self.assertRaisesRegex(ValueError, 'refusing to replace'):
                run_per_test_validation(
                    (TestCase('again', image, 10, 20),), cpu_name='p',
                    files_list=[str(source)], include_flags=[], wrapper_path=wrapper,
                    build_dir=root / 'another', report_path=report_path)
            self.assertFalse((root / 'another').exists())

            def change_source(**kwargs):
                wrapper.write_text('module processorci_top; wire changed; endmodule\n')
                return results[0]

            with mock.patch('core.per_test_validation.validate_wrapper_simulation',
                            side_effect=change_source):
                run_per_test_validation(
                    (TestCase('drift', image, 10, 20),), cpu_name='p',
                    files_list=[str(source)], include_flags=[], wrapper_path=wrapper,
                    build_dir=root / 'drift-build', report_path=root / 'drift.json')
            drift = json.loads((root / 'drift.json').read_text())
            self.assertEqual(drift['first_failure']['stage'], 'source_recheck')

    @unittest.skipUnless(shutil.which("verilator"), "Verilator unavailable")
    def test_real_signature_smoke_and_missing_are_isolated(self):
        good_wrapper = FIXTURES / "known_good" / "processorci_top.sv"
        bad_wrapper = FIXTURES / "known_failing_signature" / "processorci_top.sv"
        source = MEMORY.read_bytes()
        with tempfile.TemporaryDirectory(prefix="wrapper-per-test-") as temp:
            root = Path(temp)
            good_image = root / "good.hex"
            bad_image = root / "bad.hex"
            good_image.write_bytes(source)
            # A separate valid image, with a different unused trailing word.
            bad_image.write_bytes(source[:-8] + b"00000017")
            self.assertNotEqual(good_image.read_bytes(), bad_image.read_bytes())
            before = {path: digest(path) for path in
                      (good_wrapper, bad_wrapper, MEMORY, good_image, bad_image)}
            sources = []
            includes = []
            cases = (
                TestCase("good", good_image, 40, 120),
                TestCase("bad", bad_image, 40, 120),
            )
            # One invocation per wrapper: each invocation has one real build.
            good = run_per_test_validation(
                cases[:1], cpu_name="synthetic", files_list=sources,
                include_flags=includes, wrapper_path=good_wrapper,
                build_dir=root / "builds",
            )["good"]
            bad = run_per_test_validation(
                cases[1:], cpu_name="synthetic", files_list=sources,
                include_flags=includes, wrapper_path=bad_wrapper,
                build_dir=root / "builds",
            )["bad"]
            self.assertEqual((good["status"], good["stage"]), ("pass", "runtime"), good)
            self.assertTrue(good["smoke_only"])
            self.assertTrue(good["signature_found"])
            self.assertEqual(good["directed_validation"]["status"], "unknown")
            self.assertEqual((bad["status"], bad["stage"]),
                             ("signature_missing", "signature"), bad)
            self.assertFalse(bad["smoke_only"])
            self.assertFalse(bad["signature_found"])
            self.assertEqual(bad["directed_validation"]["status"], "unknown")
            self.assertTrue((root / "builds" / "good" / "build").is_dir())
            self.assertTrue((root / "builds" / "bad" / "build").is_dir())
            self.assertIn(str(root / "builds" / "good" / "instruction.hex"),
                          (root / "builds" / "good" / "verification_top.sv").read_text())
            self.assertIn(str(root / "builds" / "bad" / "instruction.hex"),
                          (root / "builds" / "bad" / "verification_top.sv").read_text())
            self.assertEqual((root / "builds" / "good" / "instruction.hex").read_bytes(), source)
            self.assertEqual((root / "builds" / "bad" / "instruction.hex").read_bytes(),
                             bad_image.read_bytes())
            self.assertEqual(sources, [])
            self.assertEqual(includes, [])
            self.assertEqual({path: digest(path) for path in before}, before)

    def test_entire_batch_preflight_prevents_any_build(self):
        with tempfile.TemporaryDirectory(prefix="wrapper-per-test-preflight-") as temp:
            root = Path(temp)
            image = root / "image.hex"
            image.write_bytes(MEMORY.read_bytes())
            valid = TestCase("valid", image, 10, 10)
            invalid = (
                TestCase("../escape", image, 10, 10),
                TestCase("valid", image, 10, 10),
                TestCase("missing", root / "absent.hex", 10, 10),
                TestCase("cycles", image, 0, 10),
                TestCase("timeout", image, 10, True),
            )
            with mock.patch("core.per_test_validation.validate_wrapper_simulation") as validator:
                for bad in invalid:
                    with self.subTest(bad=bad):
                        with self.assertRaises(ValueError):
                            run_per_test_validation(
                                (valid, bad), cpu_name="synthetic", files_list=[],
                                include_flags=[], wrapper_path="wrapper.sv",
                                build_dir=root / "builds",
                            )
                validator.assert_not_called()
            self.assertFalse((root / "builds").exists())

    def test_later_data_image_backend_mismatch_stops_whole_batch(self):
        with tempfile.TemporaryDirectory(prefix="wrapper-per-test-data-preflight-") as temp:
            root = Path(temp)
            image = root / "image.hex"
            image.write_bytes(MEMORY.read_bytes())
            cases = (
                TestCase("first", image, 10, 10),
                TestCase("second", image, 10, 10, data_memory_file=image),
            )
            with mock.patch("core.per_test_validation.validate_wrapper_simulation") as validator:
                for second_memory, is_vhdl in ((False, False), (False, True)):
                    with self.subTest(second_memory=second_memory, is_vhdl=is_vhdl):
                        build_root = root / f"builds-{second_memory}-{is_vhdl}"
                        with self.assertRaisesRegex(ValueError, "data_memory_file requires"):
                            run_per_test_validation(
                                cases, cpu_name="synthetic", files_list=[],
                                include_flags=[], wrapper_path="wrapper.sv",
                                build_dir=build_root, second_memory=second_memory,
                                is_vhdl=is_vhdl,
                            )
                        validator.assert_not_called()
                        self.assertFalse(build_root.exists())

    def test_explicit_vhdl_split_image_forwards_per_case(self):
        with tempfile.TemporaryDirectory(prefix="wrapper-per-test-vhdl-data-") as temp:
            root = Path(temp)
            instruction = root / "instruction.hex"
            data = root / "data.hex"
            instruction.write_bytes(MEMORY.read_bytes())
            data.write_bytes(MEMORY.read_bytes())
            cases = (TestCase("split", instruction, 10, 10, data_memory_file=data),)
            with mock.patch("core.per_test_validation.validate_wrapper_simulation",
                            return_value={"status": "pass"}) as validator:
                results = run_per_test_validation(
                    cases, cpu_name="synthetic", files_list=[], include_flags=[],
                    wrapper_path="wrapper.vhd", build_dir=root / "builds",
                    second_memory=True, is_vhdl=True,
                )
            self.assertEqual(results["split"]["status"], "pass")
            staged_instruction = root / "builds" / "split" / "instruction.hex"
            staged_data = root / "builds" / "split" / "data.hex"
            self.assertEqual(validator.call_args.kwargs["memory_file"], staged_instruction)
            self.assertEqual(validator.call_args.kwargs["data_memory_file"], staged_data)
            self.assertEqual(staged_instruction.read_bytes(), instruction.read_bytes())
            self.assertEqual(staged_data.read_bytes(), data.read_bytes())

    def test_result_is_preserved_per_id_and_caller_lists_are_untouched(self):
        with tempfile.TemporaryDirectory(prefix="wrapper-per-test-mock-") as temp:
            root = Path(temp)
            image = root / "image.hex"
            image.write_bytes(MEMORY.read_bytes())
            sources = ["source_a.sv"]
            includes = ["-Iinclude"]
            extra = ["-DTEST"]
            originals = [
                {"status": "pass", "smoke_only": True,
                 "directed_validation": {"status": "unknown"}},
                {"status": "directed_failed", "smoke_only": False,
                 "directed_validation": {"status": "failed"}},
            ]
            observed = []

            def fake_validate(**kwargs):
                observed.append(kwargs)
                kwargs["files_list"].append("validator-added.sv")
                kwargs["include_flags"].append("-Ivalidator")
                return originals[len(observed) - 1]

            with mock.patch("core.per_test_validation.validate_wrapper_simulation",
                            side_effect=fake_validate) as validator:
                result = run_per_test_validation(
                    (TestCase("one", image, 10, 20),
                     TestCase("two", image, 20, 30)), cpu_name="synthetic",
                    files_list=sources, include_flags=includes, extra_flags=extra,
                    wrapper_path="wrapper.sv", build_dir=root / "builds",
                )
            self.assertIs(result["one"], originals[0])
            self.assertIs(result["two"], originals[1])
            self.assertEqual(sources, ["source_a.sv"])
            self.assertEqual(includes, ["-Iinclude"])
            self.assertEqual(extra, ["-DTEST"])
            self.assertEqual(validator.call_count, 2)
            self.assertEqual([call["build_dir"] for call in observed],
                             [root / "builds" / "one", root / "builds" / "two"])
            self.assertEqual([call["simulation_cycles"] for call in observed], [10, 20])
            self.assertEqual([call["timeout"] for call in observed], [20, 30])
            self.assertEqual([call["memory_file"] for call in observed],
                             [root / "builds" / "one" / "instruction.hex",
                              root / "builds" / "two" / "instruction.hex"])
            self.assertTrue(all(call["memory_file"].read_bytes() == image.read_bytes()
                                for call in observed))

    def test_reviewed_strict_waiver_forwards_per_case_without_caller_mutation(self):
        with tempfile.TemporaryDirectory(prefix="wrapper-per-test-waivers-") as temp:
            root = Path(temp)
            image = root / "image.hex"
            image.write_bytes(b"00000013\n")
            reviews = {"-Wno-UNUSED": "selected fixture signal"}
            with mock.patch("core.per_test_validation.validate_wrapper_simulation",
                            return_value={"status": "pass"}) as validator:
                run_per_test_validation(
                    (TestCase("one", image, 10, 20), TestCase("two", image, 10, 20)),
                    cpu_name="synthetic", files_list=[], include_flags=[],
                    extra_flags=["-Wno-UNUSED"], wrapper_path="wrapper.sv",
                    build_dir=root / "builds", simulation_mode="strict",
                    strict_warning_waivers=reviews,
                )
            self.assertEqual(validator.call_count, 2)
            for call in validator.call_args_list:
                self.assertEqual(call.kwargs["strict_warning_waivers"], reviews)
                self.assertIsNot(call.kwargs["strict_warning_waivers"], reviews)
            self.assertEqual(reviews, {"-Wno-UNUSED": "selected fixture signal"})

    def test_strict_define_review_preflights_and_forwards_per_case(self):
        with tempfile.TemporaryDirectory(prefix='wrapper-per-test-defines-') as temp:
            root = Path(temp)
            image = root / 'image.hex'
            image.write_bytes(b'00000013\n')
            kwargs = dict(cpu_name='synthetic', files_list=[], include_flags=[],
                          extra_flags=['-DSELECTED=1'], wrapper_path='wrapper.sv',
                          build_dir=root / 'builds', simulation_mode='strict')
            with mock.patch('core.per_test_validation.validate_wrapper_simulation') as validator:
                with self.assertRaisesRegex(ValueError, 'strict caller defines'):
                    run_per_test_validation((TestCase('one', image, 10, 20),), **kwargs)
                validator.assert_not_called()
                self.assertFalse((root / 'builds').exists())
                with self.assertRaisesRegex(ValueError, 'forbids extra_flags token'):
                    run_per_test_validation(
                        (TestCase('one', image, 10, 20),),
                        strict_define_reviews={'-DSYNTHESIS': 'claimed review'},
                        **{**kwargs, 'extra_flags': ['-DSYNTHESIS']})
                validator.assert_not_called()
                self.assertFalse((root / 'builds').exists())
                validator.return_value = {'status': 'pass'}
                result = run_per_test_validation(
                    (TestCase('one', image, 10, 20), TestCase('two', image, 10, 20)),
                    strict_define_reviews={'-DSELECTED=1': 'selected source reviewed'}, **kwargs)
            self.assertEqual(tuple(result), ('one', 'two'))
            self.assertEqual(validator.call_count, 2)
            for call in validator.call_args_list:
                self.assertEqual(call.kwargs['strict_define_reviews'],
                                 {'-DSELECTED=1': 'selected source reviewed'})

    def test_unreviewed_strict_waiver_fails_before_any_case_staging(self):
        with tempfile.TemporaryDirectory(prefix="wrapper-per-test-waiver-reject-") as temp:
            root = Path(temp)
            image = root / "image.hex"
            image.write_bytes(b"00000013\n")
            bad = (
                ("strict", ["-Wno-UNUSED"], None),
                ("strict", ["-Wno-UNUSED"], {"-Wno-WIDTH": "wrong warning"}),
                ("strict", ["-Wno-UNUSED"], {"-Wno-UNUSED": " "}),
                ("compatibility", ["-Wno-UNUSED"], {"-Wno-UNUSED": "reviewed"}),
            )
            with mock.patch("core.per_test_validation.validate_wrapper_simulation") as validator:
                for index, (mode, flags, reviews) in enumerate(bad):
                    with self.subTest(index=index):
                        build = root / f"builds-{index}"
                        with self.assertRaises(ValueError):
                            run_per_test_validation(
                                (TestCase("case", image, 10, 20),),
                                cpu_name="synthetic", files_list=[], include_flags=[],
                                extra_flags=flags, wrapper_path="wrapper.sv",
                                build_dir=build, simulation_mode=mode,
                                strict_warning_waivers=reviews,
                            )
                        self.assertFalse(build.exists())
                validator.assert_not_called()

    def test_later_case_uses_pre_run_image_snapshot(self):
        with tempfile.TemporaryDirectory(prefix="wrapper-per-test-image-snapshot-") as temp:
            root = Path(temp)
            image = root / "shared.hex"
            data = root / "shared-data.hex"
            image.write_bytes(b"00000013\n")
            data.write_bytes(b"11111111\n")
            seen = []

            def fake_validate(**kwargs):
                seen.append((kwargs["memory_file"], kwargs["data_memory_file"]))
                if len(seen) == 1:
                    image.write_bytes(b"DEADBEEF\n")
                    data.write_bytes(b"22222222\n")
                return {"status": "pass"}

            cases = (TestCase("first", image, 10, 10, data_memory_file=data),
                     TestCase("second", image, 10, 10, data_memory_file=data))
            with mock.patch("core.per_test_validation.validate_wrapper_simulation",
                            side_effect=fake_validate):
                run_per_test_validation(
                    cases, cpu_name="synthetic", files_list=[], include_flags=[],
                    wrapper_path="wrapper.sv", build_dir=root / "builds",
                    second_memory=True,
                )
            self.assertNotEqual(seen[0], seen[1])
            for instruction_path, data_path in seen:
                self.assertEqual(instruction_path.read_bytes(), b"00000013\n")
                self.assertEqual(data_path.read_bytes(), b"11111111\n")
            self.assertEqual(image.read_bytes(), b"DEADBEEF\n")
            self.assertEqual(data.read_bytes(), b"22222222\n")


if __name__ == "__main__":
    unittest.main()
