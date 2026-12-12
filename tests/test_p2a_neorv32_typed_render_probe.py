"""Pinned source-only probe of the proposed NEORV32 CPU instance boundary."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

import pytest

from core.make_wrapper import generate_instance_vhdl


WRAPPER = Path(__file__).resolve().parents[1]
BENCH = Path("/home/gabcro/Code/Processor_CI/RV-Bench")
SOURCE = BENCH / "cores/neorv32"
CONFIG = BENCH / "config/cores/neorv32.json"
CPU = SOURCE / "rtl/core/neorv32_cpu.vhd"
PACKAGE = SOURCE / "rtl/core/neorv32_package.vhd"
OVERLAY = BENCH / "overlay/neorv32/wrappers/neorv32.vhd"
CANDIDATE = WRAPPER / "docs/p2a-neorv32-explicit-typed-candidate-2026-12-12.md"
INVENTORY = WRAPPER / "docs/p2a-neorv32-xml-ports-2026-12-10.json"
PINS = {
    CONFIG: "ad10a5c0ee6c4495931137c37816c0008f761fe711fd376cab870f9f68bafc87",
    CPU: "2a87a5b55fad502828ba0d20e27629890c9814681223922d9ff1f04b1f3f8ee0",
    PACKAGE: "16440c28c8d9f2757416d5d6ac78b60b752241a551c90a64cb9fa8629b310b8c",
    OVERLAY: "6ed1b6fda1278c3afea808fa2c7b697e90ed8554a1426a1028209cd0fe6c102b",
    CANDIDATE: "78874453a8a3c7cfdef6f7e84546280d3d74b191059c77291ec92562cfe654e5",
    WRAPPER / "main.py": "babc72d4e16444a4fff81b67e2198960713049c61daa42b33c4a88660e104f5f",
    WRAPPER / "core/make_wrapper.py": "1a7626c55c3a660cd69ae4a5e4577f82156e723fd763098b379802dbf4795d2c",
}
EXPECTED_INSTANCE_SHA256 = "5aa568aa208f6fadf4cf286adb4578566824a11bed1259399c3a6e6ec7f030b9"


def _preflight() -> tuple[str, dict[str, str]]:
    for path, expected in PINS.items():
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected, path
    assert subprocess.check_output(
        ["git", "-C", str(BENCH), "rev-parse", "HEAD"], text=True
    ).strip() == "bc479527debe00bee704f16a86b2ae739114adad"
    assert subprocess.check_output(
        ["git", "-C", str(SOURCE), "rev-parse", "HEAD"], text=True
    ).strip() == "352535060d629fe2d268020e85b7959b83774581"
    config = json.loads(CONFIG.read_text())
    inventory = json.loads(INVENTORY.read_text())
    assert "generic_map" not in config and "connections" not in config
    assert config["top_module"] == "neorv32_cpu"
    assert config["work_library"] == "neorv32"
    assert config["interface"] == {"bus_type": "Custom", "memory_interface": "Dual"}
    assert len(config["files"]) == len(inventory["source_order_and_hashes"]) == 20
    for relative, pinned in zip(config["files"], inventory["source_order_and_hashes"]):
        path = SOURCE / relative
        assert path == Path(pinned["path"])
        assert hashlib.sha256(path.read_bytes()).hexdigest() == pinned["sha256"]
    section = CANDIDATE.read_text().split("## Candidate generic actuals", 1)[1].split(
        "## Separate record", 1
    )[0]
    rows = re.findall(
        r"^\| `([A-Za-z0-9_]+)` \| [^|]+ \| `([^`]+)` \|$", section, re.M
    )
    assert len(rows) == len({name.casefold() for name, _ in rows}) == 47
    declared = CPU.read_text().split("  generic (", 1)[1].split("  port (", 1)[0]
    names = re.findall(r"^\s*([A-Za-z][A-Za-z0-9_]*)\s*:", declared, re.M)
    assert [name for name, _ in rows] == names
    return CPU.read_text(), dict(rows)


def _record_map() -> dict[str, str]:
    return {
        "ibus_req_o": "ibus_req",
        "ibus_rsp_i": "ibus_rsp",
        "dbus_req_o": "dbus_req",
        "dbus_rsp_i": "dbus_rsp",
        "msi_i": "'0'",
        "mei_i": "'0'",
        "mti_i": "'0'",
        "firq_i": "(others => '0')",
        "dbi_i": "'0'",
        "trace_o": "open",
        "sleep_o": "open",
    }


def test_exact_candidate_renders_but_record_bridge_is_absent():
    code, actuals = _preflight()
    instance, assignments, declarations, component, clauses = generate_instance_vhdl(
        code, _record_map(), second_memory=True, source_library="neorv32",
        generic_overrides=actuals,
    )
    assert hashlib.sha256(instance.encode()).hexdigest() == EXPECTED_INSTANCE_SHA256
    assert len(re.findall(r"^\s+[A-Za-z][A-Za-z0-9_]*\s+=>", instance, re.M)) == 47 + 13
    assert "ibus_req_o => ibus_req" in instance
    assert "ibus_rsp_i => ibus_rsp" in instance
    assert "dbus_req_o => dbus_req" in instance
    assert "dbus_rsp_i => dbus_rsp" in instance
    assert assignments == declarations == component == ""
    assert "library neorv32;" in clauses
    assert "use neorv32.neorv32_package.all;" in clauses


def test_missing_generic_rejected_but_swapped_record_roles_are_not_checked():
    code, actuals = _preflight()
    with pytest.raises(ValueError, match="Missing required VHDL generic values.*HART_ID"):
        generate_instance_vhdl(
            code, _record_map(), second_memory=True, source_library="neorv32",
            generic_overrides={name: value for name, value in actuals.items() if name != "HART_ID"},
        )
    swapped = _record_map()
    swapped["ibus_req_o"], swapped["dbus_req_o"] = "dbus_req", "ibus_req"
    instance, *_ = generate_instance_vhdl(
        code, swapped, second_memory=True, source_library="neorv32",
        generic_overrides=actuals,
    )
    assert "ibus_req_o => dbus_req" in instance
    assert "dbus_req_o => ibus_req" in instance
