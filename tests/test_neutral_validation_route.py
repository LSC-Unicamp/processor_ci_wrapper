"""Focused public opt-in neutral validation and legacy isolation checks."""

from __future__ import annotations

import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import main  # noqa: E402
from test_validate_vhdl_cli import WRAPPER, source_text  # noqa: E402


def _fixture(root: Path, *, backend: str = "ghdl", real_vhdl: bool = False,
             source_library: str | None = None) -> tuple[Path, Path, Path]:
    checkout = root / "source"
    checkout.mkdir()
    suffix = ".vhd" if backend == "ghdl" else ".sv"
    source = checkout / f"source{suffix}"
    source.write_text(source_text(True) if real_vhdl else
                      "-- source\n" if backend == "ghdl" else "// source\n", encoding="utf-8")
    image = checkout / "program.hex"
    image.write_bytes((ROOT / "internal" / "memory.hex").read_bytes())
    subprocess.run(["git", "init", "-q", str(checkout)], check=True)
    subprocess.run(["git", "-C", str(checkout), "add", "."], check=True)
    subprocess.run(["git", "-C", str(checkout), "-c", "user.name=Fixture",
                    "-c", "user.email=fixture@example.invalid", "commit", "-qm", "pin"], check=True)
    revision = subprocess.run(["git", "-C", str(checkout), "rev-parse", "HEAD"],
                              check=True, capture_output=True, text=True).stdout.strip()
    config = root / "chip.json"
    config.write_text(json.dumps({
        "kind": "core-config", "schema_version": "1.1.0", "config_key": "chip",
        "name": "Chip", "folder": "source", "repository": "fixture",
        "source_revision": revision,
        "source_sets": {"files": ([{"file": source.name, "library": source_library}]
                                   if source_library else [source.name]),
                        "include_dirs": [],
                        **({"vhdl": {"default_library": source_library}}
                           if source_library else {})},
        "elaboration": {"top": "chip"},
        "execution": {"validation": {
            "reason": "Pinned Wrapper validation", "evidence_ref": "fixture",
            "review_target": "WRAP-02", "backend": backend,
            "timeout_seconds": 30, "simulation_cycles": 30,
            "program_image": image.name,
        }},
    }), encoding="utf-8")
    wrapper = root / f"wrapper{suffix}"
    wrapper.write_text((WRAPPER.replace("use work.fixture_settings.all;",
                                     f"library {source_library};\nuse {source_library}.fixture_settings.all;")
                        if source_library else WRAPPER) if real_vhdl else
                       "-- wrapper\n" if backend == "ghdl" else "// wrapper\n", encoding="utf-8")
    return checkout, config, wrapper


def _invoke(checkout: Path, config: Path, wrapper: Path, *extra: str,
            explicit_neutral_flag: bool = True) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    argv = ["main.py", "--validate", *(["--neutral-validation"] if explicit_neutral_flag else []), "-p", "chip",
            "--wrapper-path", str(wrapper), "--neutral-core-config", str(config),
            "--processor-path", str(checkout), *extra]
    with mock.patch.object(sys, "argv", argv), redirect_stdout(out), redirect_stderr(err):
        with unittest.TestCase().assertRaises(SystemExit) as exited:
            main.main()
    return exited.exception.code, out.getvalue(), err.getvalue()


def _select_wrapper_stage(config: Path) -> None:
    document = json.loads(config.read_text())
    document["source_sets"]["stages"] = {"wrapper_validation": {}}
    document["execution"]["wrapper_validation"] = document["execution"]["validation"]
    config.write_text(json.dumps(document), encoding="utf-8")


class NeutralValidationRouteTests(unittest.TestCase):
    def test_neutral_config_selects_resolver_without_extra_flag(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            checkout, config, wrapper = _fixture(Path(directory))
            extra = checkout / "extra.vhd"
            extra.write_text("-- second Wrapper-only source\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(checkout), "add", "extra.vhd"], check=True)
            subprocess.run(["git", "-C", str(checkout), "-c", "user.name=Fixture",
                            "-c", "user.email=fixture@example.invalid", "commit", "-qm",
                            "wrapper source"], check=True)
            document = json.loads(config.read_text())
            document["source_revision"] = subprocess.check_output(
                ["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True).strip()
            document["source_sets"]["stages"] = {
                "wrapper_validation": {"include": ["extra.vhd"]}}
            document["execution"]["wrapper_validation"] = (
                document["execution"]["validation"] | {"timeout_seconds": 31})
            config.write_text(json.dumps(document), encoding="utf-8")
            with mock.patch.object(main, "validate_wrapper_simulation", return_value={
                "status": "pass", "stage": "signature", "signature_found": True,
            }) as validate:
                code, output, error = _invoke(
                    checkout, config, wrapper, explicit_neutral_flag=False)
            self.assertEqual(code, 0, error)
            self.assertEqual(validate.call_count, 1)
            result = json.loads(output)
            self.assertEqual(result["neutral_job"]["schema"], "wrapper-neutral-validation/v1")
            self.assertEqual(result["neutral_job"]["stage"], "wrapper_validation")
            self.assertEqual(validate.call_args.kwargs["files_list"],
                             [str(checkout / "source.vhd"), str(extra)])
            self.assertEqual(validate.call_args.kwargs["timeout"], 31)
            del document["execution"]["wrapper_validation"]
            config.write_text(json.dumps(document), encoding="utf-8")
            with mock.patch.object(main, "validate_wrapper_simulation") as validation:
                code, output, error = _invoke(
                    checkout, config, wrapper, explicit_neutral_flag=False)
            self.assertEqual((code, output), (2, ""))
            self.assertIn("neutral backend must match", error)
            validation.assert_not_called()

    def test_portable_wrapper_program_image(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            checkout, config, wrapper = _fixture(Path(directory))
            document = json.loads(config.read_text())
            document["execution"]["validation"]["program_image"] = {
                "root": "wrapper", "path": "internal/memory.hex",
            }
            config.write_text(json.dumps(document), encoding="utf-8")
            with mock.patch.object(main, "validate_wrapper_simulation", return_value={"status": "pass"}) as validate:
                code, output, _ = _invoke(checkout, config, wrapper)
            self.assertEqual(code, 0)
            self.assertEqual(validate.call_args.kwargs["memory_file"], str(ROOT / "internal/memory.hex"))
            self.assertEqual(json.loads(output)["neutral_job"]["schema"], "wrapper-neutral-validation/v1")
            document["execution"]["validation"]["program_image"]["path"] = "../internal/memory.hex"
            config.write_text(json.dumps(document), encoding="utf-8")
            with mock.patch.object(main, "validate_wrapper_simulation") as validate:
                code, output, error = _invoke(checkout, config, wrapper)
            self.assertEqual((code, output), (2, ""))
            self.assertIn("escapes the Wrapper root", error)
            validate.assert_not_called()

    def test_real_ghdl_separate_source_library(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            checkout, config, wrapper = _fixture(Path(directory), real_vhdl=True,
                                                  source_library="neorv32")
            _select_wrapper_stage(config)
            code, output, error = _invoke(checkout, config, wrapper)
            self.assertEqual(code, 0, error + output)
            result = json.loads(output)
            self.assertEqual(result["status"], "pass", result.get("reason"))
            self.assertEqual(result["neutral_job"]["frontend"], "ghdl")
            self.assertEqual(result["neutral_job"]["stage"], "wrapper_validation")
            self.assertIn("--work=neorv32", result["neutral_job"]["commands"][0]["argv"])
            self.assertIn("--work=work", result["neutral_job"]["commands"][1]["argv"])

    def test_real_verilator_neutral_job(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            checkout, config, wrapper = _fixture(Path(directory), backend="verilator")
            _select_wrapper_stage(config)
            wrapper.write_bytes((ROOT / "tests" / "fixtures" / "known_good" /
                                 "processorci_top.sv").read_bytes())
            code, output, error = _invoke(checkout, config, wrapper)
            self.assertEqual(code, 0, error + output)
            result = json.loads(output)
            self.assertEqual(result["status"], "pass", result.get("reason"))
            self.assertEqual(result["stage"], "runtime")
            self.assertTrue(result["smoke_only"])
            self.assertEqual(result["neutral_job"]["frontend"], "verilator")
            self.assertEqual(result["neutral_job"]["stage"], "wrapper_validation")
            self.assertEqual([item["returncode"] for item in result["neutral_job"]["commands"]], [0, 0])
            self.assertIn("--cc", result["neutral_job"]["commands"][0]["argv"])

    def test_real_ghdl_neutral_job(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            checkout, config, wrapper = _fixture(Path(directory), real_vhdl=True)
            code, output, error = _invoke(checkout, config, wrapper)
            self.assertEqual(code, 0, error + output)
            result = json.loads(output)
            self.assertEqual(result["status"], "pass", result.get("reason"))
            self.assertEqual(result["stage"], "signature")
            self.assertTrue(result["smoke_only"])
            self.assertEqual(result["neutral_job"]["frontend"], "ghdl")
            self.assertEqual([item["returncode"] for item in result["neutral_job"]["commands"]], [0, 0, 0, 0])
            self.assertIn("--std=08", result["neutral_job"]["commands"][0]["argv"])

    def test_public_job_resolves_inputs_and_rejects_flat_override(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            checkout, config, wrapper = _fixture(Path(directory))
            defaults = Path(directory) / "defaults.json"
            defaults.write_text(json.dumps({"timeout_seconds": 60,
                "frontends": {"ghdl": {"vhdl_standard": "08"}}}), encoding="utf-8")
            with mock.patch.object(main, "validate_wrapper_simulation", return_value={
                "status": "pass", "stage": "signature", "signature_found": True,
            }) as validate:
                code, output, _ = _invoke(checkout, config, wrapper,
                                          "--neutral-execution-defaults", str(defaults))
                self.assertEqual(code, 0)
                result = json.loads(output)
                self.assertEqual(result["neutral_job"]["schema"], "wrapper-neutral-validation/v1")
                self.assertEqual(result["neutral_job"]["execution"]["timeout_seconds"], 30)
                self.assertEqual(result["neutral_job"]["applied_execution"]["vhdl_standard"], "08")
                self.assertIsNotNone(result["neutral_job"]["defaults"])
                kwargs = validate.call_args.kwargs
                self.assertEqual(kwargs["files_list"], [str(checkout / "source.vhd")])
                self.assertEqual(kwargs["memory_file"], str(checkout / "program.hex"))
                self.assertEqual(kwargs["timeout"], 30)
                self.assertEqual(kwargs["vhdl_source_libraries"], ["work"])
                validate.reset_mock()
                code, output, error = _invoke(checkout, config, wrapper, "--timeout", "31")
                self.assertEqual(code, 2)
                self.assertEqual(output, "")
                self.assertIn("derives source", error)
                validate.assert_not_called()
            def change_defaults(**_kwargs: object) -> dict:
                defaults.write_text('{"timeout_seconds": 1}', encoding="utf-8")
                return {"status": "pass"}
            with mock.patch.object(main, "validate_wrapper_simulation", side_effect=change_defaults):
                code, output, _ = _invoke(checkout, config, wrapper,
                                          "--neutral-execution-defaults", str(defaults))
            self.assertEqual(code, 1)
            self.assertIn("defaults changed during validation", json.loads(output)["reason"])

    def test_source_mutation_cannot_promote_passing_result(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            checkout, config, wrapper = _fixture(Path(directory), backend="verilator")
            source = checkout / "source.sv"
            def mutate(**_kwargs: object) -> dict:
                source.write_text("// changed\n", encoding="utf-8")
                return {"status": "pass"}
            with mock.patch.object(main, "validate_wrapper_simulation", side_effect=mutate):
                code, output, _ = _invoke(checkout, config, wrapper)
            self.assertEqual(code, 1)
            self.assertIn("after validation", json.loads(output)["reason"])

    def test_new_include_file_cannot_pass(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            checkout, config, wrapper = _fixture(Path(directory), backend="verilator")
            include = checkout / "inc"
            include.mkdir()
            document = json.loads(config.read_text())
            document["source_sets"]["include_dirs"] = ["inc"]
            config.write_text(json.dumps(document), encoding="utf-8")
            def add_header(**_kwargs: object) -> dict:
                (include / "new.svh").write_text("`define NEW 1\n", encoding="utf-8")
                return {"status": "pass"}
            with mock.patch.object(main, "validate_wrapper_simulation", side_effect=add_header):
                code, output, _ = _invoke(checkout, config, wrapper)
            self.assertEqual(code, 1)
            self.assertIn("include tree changed during validation", json.loads(output)["reason"])


if __name__ == "__main__":
    unittest.main()
