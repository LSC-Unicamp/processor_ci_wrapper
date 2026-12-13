"""Pure fail-closed checks for selected VHDL AXI-Lite Processor feedback."""

import json
import re
from pathlib import Path
from unittest import mock

import pytest

import main
from core.make_wrapper import generate_instance_vhdl
from test_p4a_axi4lite_generated_vhdl_core_smoke import CORE, PORTS


FEEDBACK = ("AWREADY", "WREADY", "BRESP", "BVALID", "ARREADY",
            "RDATA", "RRESP", "RVALID")
IDENTITY = {name: name for name in PORTS}
OPTIONS = {"use_adapter": True, "axi4lite_core_feedback": True}


def test_exact_eight_feedback_inputs_bind_to_adapter_nets():
    instance, *_ = generate_instance_vhdl(CORE, IDENTITY.copy(), **OPTIONS)
    for signal in FEEDBACK:
        assert re.search(rf"\b{signal}\s*=>\s*{signal}\b", instance)


def test_single_selected_forward_width_rejects_mismatched_association():
    narrowed = CORE.replace('AWADDR : out std_logic_vector(31 downto 0)',
                            'AWADDR : out std_logic_vector(15 downto 0)', 1)
    assert narrowed != CORE
    with pytest.raises(ValueError, match='VHDL AXI-Lite core requires AWADDR width 32'):
        generate_instance_vhdl(narrowed, IDENTITY.copy(), **OPTIONS)
    legacy_instance, *_ = generate_instance_vhdl(
        narrowed, IDENTITY.copy(), use_adapter=True)
    assert re.search(r'\bAWADDR\s*=>\s*AWADDR\b', legacy_instance)


@pytest.mark.parametrize("mutation,signal,reason", [
    (lambda m: m.pop("AWREADY"), "AWREADY", "mapped to itself"),
    (lambda m: m.update(AWREADY="'0'"), "AWREADY", "mapped to itself"),
    (lambda m: m.update(RDATA="(others => '0')"), "RDATA", "mapped to itself"),
    (lambda m: m.update(extra="AWREADY"), "AWREADY", "ambiguous mapping"),
    (lambda m: m.update(extra="awready"), "AWREADY", "ambiguous mapping"),
])
def test_missing_literal_or_alias_feedback_fails_only_selected_path(mutation, signal, reason):
    mapping = IDENTITY.copy()
    mutation(mapping)
    with pytest.raises(ValueError, match=rf"{reason}.*{signal}|{signal}.*{reason}"):
        generate_instance_vhdl(CORE, mapping, **OPTIONS)
    generate_instance_vhdl(CORE, mapping, use_adapter=True)


@pytest.mark.parametrize("before,after,signal,reason", [
    ("AWREADY : in std_logic", "AWREADY : out std_logic", "AWREADY", "input port"),
    ("AWREADY : in std_logic", "AWREADY, awready : in std_logic", "AWREADY", "input port"),
    ("AWREADY : in std_logic", "AWREADY : in std_logic_vector(0 downto 0)",
     "AWREADY", "width 1"),
    ("BRESP : in std_logic_vector(1 downto 0)",
     "BRESP : in std_logic_vector(2 downto 0)", "BRESP", "width 2"),
    ("RDATA : in std_logic_vector(31 downto 0)",
     "RDATA : in std_logic_vector(WIDTH-1 downto 0)", "RDATA", "width 32"),
    ("RDATA : in std_logic_vector(31 downto 0)",
     "RDATA : in std_logic_vector(0 to 31)", "RDATA", "width 32"),
])
def test_wrong_mode_duplicate_or_unresolved_width_fails_only_selected_path(
        before, after, signal, reason):
    changed = CORE.replace(before, after, 1)
    assert changed != CORE
    with pytest.raises(ValueError, match=rf"{signal}.*{reason}|{reason}.*{signal}"):
        generate_instance_vhdl(changed, IDENTITY.copy(), **OPTIONS)
    generate_instance_vhdl(changed, IDENTITY.copy(), use_adapter=True)


def test_direct_selected_route_requires_adapter():
    with pytest.raises(ValueError, match="requires an adapter"):
        generate_instance_vhdl(CORE, IDENTITY.copy(),
                               axi4lite_core_feedback=True, use_adapter=False)


def test_dual_selected_route_requires_data_feedback():
    with pytest.raises(ValueError, match="DATA_AWREADY mapped to itself"):
        generate_instance_vhdl(CORE, IDENTITY.copy(), use_adapter=True,
                               second_memory=True, axi4lite_core_feedback=True)


def test_public_true_rejects_bad_feedback_and_preserves_known_good(tmp_path):
    source = tmp_path / "source"
    config = tmp_path / "config"
    output = tmp_path / "output"
    source.mkdir()
    config.mkdir()
    output.mkdir()
    core = source / "fixture_core.vhd"
    core.write_text(CORE)
    known_good = output / "fixture.vhd"
    known_good.write_bytes(b"known-good-wrapper\n")
    mapping = IDENTITY.copy()
    mapping["AWREADY"] = "'0'"
    authored = {"files": [core.name], "top_module": "fixture_core",
                "interface": {"bus_type": "AXI-Lite", "memory_interface": "Single",
                              "decoupled_write_opt_in": True},
                "connections": mapping}
    config_path = config / "fixture.json"
    config_path.write_text(json.dumps(authored))
    before = config_path.read_bytes()
    with mock.patch.object(main, "process_vhdl", return_value=(CORE, [], [], [str(core)])), \
         mock.patch.object(main, "simulate_to_check") as validation:
        with pytest.raises(ValueError, match="AWREADY mapped to itself"):
            main.build_wrapper(str(config), "fixture", 10, "unused", str(source),
                               str(output), False, False)
    validation.assert_not_called()
    assert known_good.read_bytes() == b"known-good-wrapper\n"
    assert config_path.read_bytes() == before
    assert core.read_text() == CORE
