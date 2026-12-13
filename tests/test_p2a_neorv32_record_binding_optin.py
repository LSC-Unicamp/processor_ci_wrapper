"""Pure controls for the pinned, explicit NEORV32 record bridge profile."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

import main
from core.make_wrapper import generate_instance_vhdl
from core.neorv32_record_binding import (
    CONNECTIONS, GENERIC_VALUES, MARKER, POLICY, SOURCES, preflight,
)


BENCH = Path("/home/gabcro/Code/Processor_CI/RV-Bench")
SOURCE = BENCH / "cores/neorv32"
CONFIG = Path(os.environ.get("NEORV32_KNOWN_BAD_CONFIG", BENCH / "tests/fixtures/neorv32-pre-selection-known-bad.json"))
CPU = SOURCE / "rtl/core/neorv32_cpu.vhd"
CONFIG_SHA256 = "ad10a5c0ee6c4495931137c37816c0008f761fe711fd376cab870f9f68bafc87"


def _candidate() -> dict:
    assert hashlib.sha256(CONFIG.read_bytes()).hexdigest() == CONFIG_SHA256
    assert len(SOURCES) == 20 and len(GENERIC_VALUES) == 47 and len(CONNECTIONS) == 13
    config = json.loads(CONFIG.read_text())
    config["interface"][MARKER] = True
    config["neorv32_bridge_policy"] = POLICY
    config["generic_map"] = copy.deepcopy(GENERIC_VALUES)
    config["connections"] = dict(CONNECTIONS)
    return config


def _render(config: dict, *, selected: bool):
    return generate_instance_vhdl(
        CPU.read_text(), config["connections"], second_memory=True,
        source_library="neorv32", generic_overrides=config["generic_map"],
        neorv32_record_binding_opt_in=selected,
    )


def test_exact_authored_profile_emits_two_isolated_typed_bridges():
    config = _candidate()
    assert preflight(config, "neorv32", SOURCE, is_vhdl=True, generated_route=True)
    instance, assignments, declarations, component, clauses = _render(config, selected=True)
    assert "ibus_req_o => ibus_req" in instance
    assert "dbus_req_o => dbus_req" in instance
    assert "ibus_rsp_i => ibus_rsp" in instance
    assert "dbus_rsp_i => dbus_rsp" in instance
    assert "signal ibus_req, dbus_req : bus_req_t;" in declarations
    assert "signal ibus_rsp, dbus_rsp : bus_rsp_t;" in declarations
    for role, scalar in (("ibus", "core"), ("dbus", "data_mem")):
        assert f"{scalar}_cyc <= {role}_pending;" in assignments
        assert f"{scalar}_stb <= {role}_pending;" in assignments
        assert f"if {scalar}_ack = '1' then" in assignments
        assert f"{role}_rsp_ack <= '1';" in assignments
        assert f"{role}_rsp <= (ack => {role}_rsp_ack, err => '0'" in assignments
        assert f"{role}_req.amo = '1'" in assignments
        assert f"{role}_req.fence = '0'" in assignments
    assert component == ""
    assert "use neorv32.neorv32_package.all;" in clauses


def test_absent_and_false_selection_keep_renderer_bytes():
    config = _candidate()
    legacy = _render(config, selected=False)
    assert legacy == generate_instance_vhdl(
        CPU.read_text(), config["connections"], second_memory=True,
        source_library="neorv32", generic_overrides=config["generic_map"],
    )
    assert legacy[1] == legacy[2] == ""
    raw = json.loads(CONFIG.read_text())
    assert not preflight(raw, "neorv32", SOURCE, is_vhdl=True, generated_route=True)
    raw["interface"][MARKER] = False
    assert not preflight(raw, "neorv32", SOURCE, is_vhdl=True, generated_route=True)


@pytest.mark.parametrize("mutation", [
    lambda c: c["generic_map"].pop("HART_ID"),
    lambda c: c["generic_map"].__setitem__("HART_ID", "0"),
    lambda c: c["generic_map"].__setitem__("RISCV_ISA_C", "true"),
    lambda c: c["generic_map"].__setitem__("BOOT_ADDR", "x\"00000000\""),
    lambda c: c["connections"].__setitem__("ibus_req_o", "dbus_req"),
    lambda c: c["connections"].__setitem__("dbus_rsp_i", "ibus_rsp"),
    lambda c: c["connections"].pop("ibus_rsp_i"),
    lambda c: c.__setitem__("neorv32_bridge_policy", "overlay_direct"),
    lambda c: c["interface"].__setitem__(MARKER, "true"),
    lambda c: c["interface"].__setitem__("memory_interface", "Single"),
])
def test_changed_selection_fails_before_render(mutation):
    config = _candidate()
    mutation(config)
    with pytest.raises(ValueError):
        preflight(config, "neorv32", SOURCE, is_vhdl=True, generated_route=True)


def test_wrong_mode_and_source_pin_fail_closed():
    config = _candidate()
    with pytest.raises(ValueError, match="generated VHDL"):
        preflight(config, "neorv32", SOURCE, is_vhdl=True, generated_route=False)
    with pytest.raises(ValueError, match="generated VHDL"):
        preflight(config, "neorv32", SOURCE, is_vhdl=False, generated_route=True)
    with pytest.raises(ValueError, match="source pin changed"):
        with mock.patch("core.neorv32_record_binding._sha256", return_value="0" * 64):
            preflight(config, "neorv32", SOURCE, is_vhdl=True, generated_route=True)


def test_selected_profile_requires_current_native_record_and_protocol_admission():
    config = _candidate()
    rejected = SimpleNamespace(status="unsupported", reason="changed saved record")
    with mock.patch("core.neorv32_saved_record_admission.admit_saved_neorv32_records",
                    return_value=rejected) as admit:
        with pytest.raises(ValueError, match="native record admission failed"):
            preflight(config, "neorv32", SOURCE, is_vhdl=True, generated_route=True)
    assert admit.call_args.kwargs == {
        "selected_memory_interface": "Dual", "legacy_two_memory": False,
    }
    with mock.patch("core.observed_protocol.detect_admitted_neorv32_protocol",
                    return_value=SimpleNamespace(
                        status="unsupported", protocol=None, profile=None,
                        reason="stale evidence")):
        with pytest.raises(ValueError, match="native record protocol is unsupported"):
            preflight(config, "neorv32", SOURCE, is_vhdl=True, generated_route=True)


def test_direct_renderer_rejects_swapped_role_and_missing_typed_actual():
    config = _candidate()
    config["connections"]["ibus_req_o"] = "dbus_req"
    with pytest.raises(ValueError, match="distinct port roles"):
        _render(config, selected=True)
    config = _candidate()
    config["generic_map"].pop("HART_ID")
    with pytest.raises(ValueError, match="47 typed generic actuals"):
        _render(config, selected=True)


def test_public_generated_route_uses_authored_profile_without_a_model():
    config = _candidate()
    with tempfile.TemporaryDirectory(prefix="neorv32-pure-route-") as directory:
        root = Path(directory)
        config_dir = root / "config"
        config_dir.mkdir()
        (config_dir / "neorv32.json").write_text(json.dumps(config))
        output = root / "output"
        with mock.patch.object(main, "connect_interfaces", side_effect=AssertionError(
                "authored record connections must avoid the model")), \
                mock.patch.object(main, "_validate_staged_wrapper") as validate:
            main.build_wrapper(
                str(config_dir), "neorv32", 10, "unused", str(SOURCE),
                str(output), False, False,
            )
        assert validate.call_count == 1
        rendered = (output / "neorv32.vhd").read_text()
        assert "signal ibus_req, dbus_req : bus_req_t;" in rendered
        assert "ibus_req_o => ibus_req" in rendered
        assert "dbus_req_o => dbus_req" in rendered
        assert "p_ibus_bridge : process (clk_core)" in rendered
        assert "p_dbus_bridge : process (clk_core)" in rendered


def test_public_false_marker_preserves_omitted_rendered_bytes():
    base = _candidate()
    del base["neorv32_bridge_policy"]
    del base["interface"][MARKER]
    false = copy.deepcopy(base)
    false["interface"][MARKER] = False
    with tempfile.TemporaryDirectory(prefix="neorv32-false-route-") as directory:
        root = Path(directory)
        rendered = []
        for index, candidate in enumerate((base, false)):
            config_dir = root / f"config_{index}"
            config_dir.mkdir()
            (config_dir / "neorv32.json").write_text(json.dumps(candidate))
            output = root / f"output_{index}"
            with mock.patch.object(main, "connect_interfaces", side_effect=AssertionError(
                    "connections are already authored")), \
                    mock.patch.object(main, "_validate_staged_wrapper"):
                main.build_wrapper(
                    str(config_dir), "neorv32", 10, "unused", str(SOURCE),
                    str(output), False, False,
                )
            rendered.append((output / "neorv32.vhd").read_bytes())
        assert rendered[0] == rendered[1]
