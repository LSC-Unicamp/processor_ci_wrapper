"""Versioned core-config acceptance at the pure Wrapper input boundary."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from processor_ci_configuration_contracts import ContractError

from core.neutral_input import resolve_wrapper_inputs


CATALOG = {
    "parameters": [{
        "name": "WIDTH", "type": "int",
        "application": {"kind": "vhdl_generic", "target": "WIDTH"},
    }],
}
REVISION = "synthetic-revision"
WRAPPER_KEYS = (
    "integration_wrapper_vhdl_generics",
    "integration_wrapper_vhdl_generics_provenance",
)


class NeutralLegacyCompatibilityTests(unittest.TestCase):
    def test_versioned_resolution_and_wrapper_generic_boundary(self) -> None:
        with TemporaryDirectory(prefix="neutral-compat-") as directory:
            root = Path(directory)
            for relative in ("rtl/first.vhd", "rtl/second.vhd", "rtl/last.vhd"):
                source = root / relative
                source.parent.mkdir(parents=True, exist_ok=True)
                source.write_bytes(b"-- synthetic source\n")

            for version in ("1.0.0", "1.1.0", "1.2.0"):
                with self.subTest(version=version):
                    config_key = "compat_" + version.replace(".", "_")
                    document = {
                        "kind": "core-config",
                        "schema_version": version,
                        "config_key": config_key,
                        "name": "Synthetic versioned core",
                        "folder": "synthetic",
                        "repository": "synthetic",
                        "source_revision": REVISION,
                        "source_sets": {
                            "files": ["rtl/second.vhd", "rtl/first.vhd"],
                            "source_files": ["generated/original.vhd"],
                            "stages": {"simulation": {
                                "include": ["rtl/last.vhd"],
                            }},
                        },
                        "elaboration": {"top": "synthetic_top"},
                        "design": {
                            "family": "synthetic",
                            "selected_values": {"WIDTH": 32},
                        },
                    }
                    if version == "1.2.0":
                        document["integration"] = {"wrapper": {
                            "vhdl_generics": {"PIPELINED_WISHBONE": True},
                        }}
                    config = root / (config_key + ".json")
                    config.write_text(json.dumps(document), encoding="utf-8")
                    before = {
                        path.relative_to(root): path.read_bytes()
                        for path in root.rglob("*") if path.is_file()
                    }

                    def resolve():
                        return resolve_wrapper_inputs(
                            config, stage="simulation", source_root=root,
                            source_revision=REVISION, catalog=CATALOG,
                            defaults={"timeout_s": 120}, frontend="ghdl",
                            frontend_version="5.0.0",
                        )

                    job, projection = resolve()
                    repeated_job, repeated_projection = resolve()
                    self.assertEqual(job.digest, repeated_job.digest)
                    self.assertEqual(projection, repeated_projection)
                    self.assertEqual(
                        before,
                        {path.relative_to(root): path.read_bytes()
                         for path in root.rglob("*") if path.is_file()},
                    )
                    ordered = ["rtl/second.vhd", "rtl/first.vhd", "rtl/last.vhd"]
                    self.assertEqual(job.raw["rtl_files"], ordered)
                    self.assertEqual(projection["files"], [
                        {"file": path, "library": "work"} for path in ordered
                    ])
                    self.assertEqual(projection["source_files"],
                                     ["generated/original.vhd"])
                    self.assertEqual(projection["vhdl_generics"], {"WIDTH": "32"})
                    self.assertEqual(job.raw["design"]["vhdl_generics"],
                                     {"WIDTH": "32"})
                    provenance = job.raw["provenance"]
                    self.assertEqual(provenance["rtl_files"]["origin"],
                                     "core.source_sets")
                    self.assertEqual(provenance["source_files"]["origin"],
                                     "core.source_sets")
                    self.assertEqual(provenance["design.vhdl_generics"]["origin"],
                                     "catalog")
                    self.assertEqual(job.raw["execution"]["timeout_s"], 120)
                    self.assertEqual(provenance["execution.timeout_s"]["origin"],
                                     "default")
                    self.assertEqual(provenance["execution.timeout_s"]["value"],
                                     120)

                    if version == "1.0.0":
                        self.assertNotIn("tool_options", job.raw)
                        self.assertNotIn("tool_options.defines", provenance)
                        self.assertNotIn("tool_options.flags", provenance)
                    else:
                        self.assertEqual(job.raw["tool_options"],
                                         {"defines": [], "flags": []})
                        for field in ("defines", "flags"):
                            self.assertEqual(
                                provenance["tool_options." + field]["origin"],
                                "default",
                            )
                            self.assertEqual(
                                provenance["tool_options." + field]["value"],
                                [],
                            )
                    self.assertEqual(projection["defines"], [])
                    self.assertEqual(projection["flags"], [])

                    if version in ("1.0.0", "1.1.0"):
                        for key in WRAPPER_KEYS:
                            self.assertNotIn(key, projection)
                        self.assertNotIn("integration_wrapper_vhdl_generics", job.raw)
                        self.assertNotIn("integration.wrapper.vhdl_generics",
                                         provenance)
                    else:
                        self.assertEqual(
                            projection["integration_wrapper_vhdl_generics"],
                            {"PIPELINED_WISHBONE": True},
                        )
                        self.assertEqual(
                            job.raw["integration_wrapper_vhdl_generics"],
                            {"PIPELINED_WISHBONE": True},
                        )
                        self.assertEqual(
                            projection["integration_wrapper_vhdl_generics_provenance"],
                            provenance["integration.wrapper.vhdl_generics"],
                        )
                        self.assertEqual(
                            provenance["integration.wrapper.vhdl_generics"]["origin"],
                            "core.integration.wrapper.vhdl_generics",
                        )
                        self.assertEqual(
                            provenance["integration.wrapper.vhdl_generics"]["status"],
                            "declared",
                        )

    def test_old_versions_reject_wrapper_local_generic_shape(self) -> None:
        with TemporaryDirectory(prefix="neutral-compat-reject-") as directory:
            root = Path(directory)
            (root / "top.vhd").write_bytes(b"-- synthetic source\n")
            for version in ("1.0.0", "1.1.0"):
                with self.subTest(version=version):
                    key = "old_" + version.replace(".", "_")
                    config = root / (key + ".json")
                    config.write_text(json.dumps({
                        "kind": "core-config", "schema_version": version,
                        "config_key": key, "name": "Synthetic old core",
                        "folder": "synthetic", "repository": "synthetic",
                        "source_sets": {"files": ["top.vhd"]},
                        "elaboration": {"top": "synthetic_top"},
                        "integration": {"wrapper": {
                            "vhdl_generics": {"PIPELINED_WISHBONE": True},
                        }},
                    }), encoding="utf-8")
                    with self.assertRaises(ContractError) as raised:
                        resolve_wrapper_inputs(
                            config, stage="simulation", source_root=root,
                            source_revision=REVISION, catalog=None, defaults={},
                            frontend="ghdl", frontend_version="5.0.0",
                        )
                    self.assertEqual(raised.exception.code, "schema")
                    self.assertEqual(raised.exception.path, "$['integration']")


if __name__ == "__main__":
    unittest.main()
