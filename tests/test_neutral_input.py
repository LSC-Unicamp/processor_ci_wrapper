"""Focused synthetic coverage for the neutral Wrapper input projection."""

from __future__ import annotations

import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from processor_ci_configuration_contracts import ContractError

from core.neutral_input import resolve_wrapper_inputs


PROJECTION_KEYS = {
    "files", "include_dirs", "top_module", "source_files",
    "selected_values", "verilog_params", "vhdl_generics",
    "generator_inputs", "defines", "flags", "vhdl_libraries",
    "source_list_digest", "core_digest", "effective_job_digest",
    "source_revision", "stage", "frontend", "frontend_version",
}


def _write_config(directory: Path, config_key: str, document: dict) -> Path:
    path = directory / f"{config_key}.json"
    path.write_text(json.dumps(document, indent=2), encoding="utf-8")
    return path


def _core_document(config_key: str, **overrides) -> dict:
    document = {
        "kind": "core-config",
        "schema_version": "1.1.0",
        "config_key": config_key,
        "name": f"Synthetic {config_key}",
        "folder": "synthetic",
        "repository": "synthetic",
    }
    document.update(overrides)
    return document


class VhdlOrderingProjectionTests(unittest.TestCase):
    """v1.1 VHDL order, library records, simulation include and GHDL flags."""

    def test_preserves_order_library_pairing_and_ghdl_options(self) -> None:
        with TemporaryDirectory(prefix="neutral-vhdl-") as directory:
            root = Path(directory) / "source"
            (root / "rtl" / "inc").mkdir(parents=True)
            for relative in ("rtl/first.vhd", "rtl/second.vhd", "tb/tb_top.vhd"):
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("-- synthetic\n", encoding="utf-8")
            config_path = _write_config(root, "synthetic_vhdl_order", _core_document(
                "synthetic_vhdl_order",
                source_revision="rev-vhdl",
                source_sets={
                    "files": [
                        {"file": "rtl/first.vhd", "library": "first_lib"},
                        "rtl/second.vhd",
                    ],
                    "source_files": ["generated/rtl/generated_pkg.vhd"],
                    "include_dirs": ["rtl/inc"],
                    "vhdl": {"default_library": "rtl_pkg_lib"},
                    "stages": {
                        "simulation": {
                            "include": [
                                {"file": "tb/tb_top.vhd", "library": "tb_lib"},
                            ],
                        },
                    },
                },
                tool_options={
                    "simulation": {
                        "defines": ["TB_MODE=fast", "TRACE"],
                        "flags": {"ghdl": ["--work=tb_lib", "--latches"]},
                    },
                },
                elaboration={"top": "tb_top"},
            ))
            config_before = config_path.read_bytes()

            job, projection = resolve_wrapper_inputs(
                config_path,
                stage="simulation",
                source_root=root,
                source_revision="rev-vhdl",
                catalog=None,
                defaults={},
                frontend="ghdl",
                frontend_version="5.0.0",
            )

            self.assertEqual(config_path.read_bytes(), config_before)
            self.assertEqual(set(projection), PROJECTION_KEYS)
            # Authored order plus the simulation-stage include, with each
            # resolved non-null library paired to its file.
            self.assertEqual(projection["files"], [
                {"file": "rtl/first.vhd", "library": "first_lib"},
                {"file": "rtl/second.vhd", "library": "rtl_pkg_lib"},
                {"file": "tb/tb_top.vhd", "library": "tb_lib"},
            ])
            self.assertEqual(projection["vhdl_libraries"], {
                "rtl/first.vhd": "first_lib",
                "rtl/second.vhd": "rtl_pkg_lib",
                "tb/tb_top.vhd": "tb_lib",
            })
            self.assertEqual(projection["include_dirs"], ["rtl/inc"])
            self.assertEqual(projection["top_module"], "tb_top")
            self.assertEqual(projection["source_files"],
                             ["generated/rtl/generated_pkg.vhd"])
            self.assertEqual(projection["selected_values"], {})
            self.assertEqual(projection["defines"], ["TB_MODE=fast", "TRACE"])
            self.assertEqual(projection["flags"], ["--work=tb_lib", "--latches"])
            # Defines and flags remain distinct until final argv capture.
            self.assertFalse(set(projection["defines"]) & set(projection["flags"]))
            self.assertEqual(projection["source_revision"], "rev-vhdl")
            self.assertEqual(projection["stage"], "simulation")
            self.assertEqual(projection["frontend"], "ghdl")
            self.assertEqual(projection["frontend_version"], "5.0.0")
            self.assertEqual(projection["core_digest"], job.raw["core_digest"])
            self.assertEqual(projection["source_list_digest"],
                             job.raw["source_list_digest"])
            self.assertEqual(projection["effective_job_digest"], job.digest)
            self.assertNotIn("work_library", projection)
            self.assertNotIn("interface", projection)


class SelectedValueProjectionTests(unittest.TestCase):
    """SV top with a catalog-selected bool, defines order and Verilator flags."""

    def test_binds_selected_bool_and_selects_verilator_flags(self) -> None:
        catalog = {
            "parameters": [
                {
                    "name": "ENABLE_DIV",
                    "type": "bool",
                    "application": {
                        "kind": "verilog_top_param",
                        "target": "ENABLE_DIV",
                    },
                },
            ],
        }
        catalog_before = deepcopy(catalog)
        with TemporaryDirectory(prefix="neutral-sv-") as directory:
            root = Path(directory) / "source"
            (root / "rtl" / "inc").mkdir(parents=True)
            for relative in ("rtl/sv_top.sv", "rtl/dep.sv"):
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("// synthetic\n", encoding="utf-8")
            config_path = _write_config(root, "synthetic_sv_selected", _core_document(
                "synthetic_sv_selected",
                source_revision="rev-sv",
                source_sets={
                    "files": ["rtl/sv_top.sv", "rtl/dep.sv"],
                    "source_files": ["generated/sv_top.sv"],
                    "include_dirs": ["rtl/inc"],
                },
                tool_options={
                    "simulation": {
                        "defines": ["WIDTH=32", "TRACE", "FIFO"],
                        "flags": {
                            "verilator": ["-Wall", "--trace"],
                            "ghdl": ["--work=never-selected"],
                        },
                    },
                },
                elaboration={"top": "sv_top"},
                design={
                    "family": "synthetic_sv",
                    "selected_values": {"ENABLE_DIV": True},
                },
            ))

            job, projection = resolve_wrapper_inputs(
                config_path,
                stage="simulation",
                source_root=root,
                source_revision="rev-sv",
                catalog=catalog,
                defaults={},
                frontend="verilator",
                frontend_version="5.020",
                execution={"timeout_s": 120},
            )

            self.assertEqual(catalog, catalog_before)
            self.assertEqual(set(projection), PROJECTION_KEYS)
            self.assertEqual(projection["top_module"], "sv_top")
            self.assertEqual(projection["selected_values"], {"ENABLE_DIV": True})
            self.assertEqual(projection["verilog_params"], {"ENABLE_DIV": "1"})
            self.assertEqual(projection["vhdl_generics"], {})
            self.assertEqual(projection["generator_inputs"], {})
            # Non-VHDL paths stay plain ordered strings with no library.
            self.assertEqual(projection["files"], ["rtl/sv_top.sv", "rtl/dep.sv"])
            self.assertEqual(projection["vhdl_libraries"], {})
            self.assertEqual(projection["source_files"], ["generated/sv_top.sv"])
            self.assertEqual(projection["defines"], ["WIDTH=32", "TRACE", "FIFO"])
            # Only the requested frontend's flags enter the projection.
            self.assertEqual(projection["flags"], ["-Wall", "--trace"])
            self.assertEqual(job.raw["execution"], {"timeout_s": 120})
            self.assertEqual(projection["effective_job_digest"], job.digest)


class RejectionTests(unittest.TestCase):
    """Flat/unsupported documents are rejected; missing sources propagate."""

    def test_rejects_flat_config_and_missing_source(self) -> None:
        with TemporaryDirectory(prefix="neutral-reject-") as directory:
            root = Path(directory) / "source"
            root.mkdir()
            flat_path = _write_config(root, "synthetic_flat", {
                "kind": "core-config",
                "schema_version": "2.0.0",
                "config_key": "synthetic_flat",
                "name": "Flat legacy shape",
                "folder": "synthetic",
                "repository": "synthetic",
                "files": ["rtl/flat.v"],
                "sim_files": ["rtl/flat_sim.v"],
            })
            with self.assertRaises(ContractError) as raised:
                resolve_wrapper_inputs(
                    flat_path,
                    stage="simulation",
                    source_root=root,
                    source_revision="rev-flat",
                    catalog=None,
                    defaults={},
                    frontend="verilator",
                    frontend_version="5.020",
                )
            self.assertEqual(raised.exception.code, "schema")

            (root / "rtl").mkdir()
            (root / "rtl" / "present.vhd").write_text("-- synthetic\n",
                                                      encoding="utf-8")
            missing_path = _write_config(root, "synthetic_missing", _core_document(
                "synthetic_missing",
                source_revision="rev-missing",
                source_sets={
                    "files": ["rtl/present.vhd", "rtl/absent.vhd"],
                },
                elaboration={"top": "tb_top"},
            ))
            with self.assertRaises(ContractError) as raised:
                resolve_wrapper_inputs(
                    missing_path,
                    stage="simulation",
                    source_root=root,
                    source_revision="rev-missing",
                    catalog=None,
                    defaults={},
                    frontend="ghdl",
                    frontend_version="5.0.0",
                )
            self.assertEqual(raised.exception.code, "missing_source")


if __name__ == "__main__":
    unittest.main()
