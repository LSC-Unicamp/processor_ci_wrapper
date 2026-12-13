"""Bounded SV role admission for a selected conditional final ANSI port."""

from __future__ import annotations

import hashlib
from pathlib import Path
from unittest import mock

import pytest

from core import hdl_process


ROOT = Path(__file__).resolve().parents[1]
OVERLAY = Path("/home/gabcro/Code/Processor_CI/RV-Bench/overlay/ibex/wrappers/ibex.sv")
OVERLAY_SHA = "7b2949d92a9ac19205d7c7cdadfd95b787eca1ed9796a3c0d447378661194627"


def test_selected_conditional_dual_role_reaches_build_only_after_admission(tmp_path: Path):
    assert hashlib.sha256(OVERLAY.read_bytes()).hexdigest() == OVERLAY_SHA
    hdl_process._require_sv_validation_backing_roles(OVERLAY, True)
    image = tmp_path / "data.hex"
    image.write_text("00000005\n")
    build = tmp_path / "build"
    class PreflightReached(Exception):
        pass
    with mock.patch.object(hdl_process, "_run_capture", side_effect=PreflightReached) as run:
        with pytest.raises(PreflightReached):
            hdl_process.validate_wrapper_simulation(
                "ibex", [], [], wrapper_path=OVERLAY, build_dir=build,
                second_memory=True, data_memory_file=image,
                validation_backing="dual_separate")
    assert run.call_count == 1


def test_conditional_port_mutations_reject_before_build(tmp_path: Path):
    assert hashlib.sha256(OVERLAY.read_bytes()).hexdigest() == OVERLAY_SHA
    source = OVERLAY.read_text()
    cases = (
        ("input  logic        data_mem_ack", "output logic        data_mem_ack"),
        ("input  logic        data_mem_ack", "input logic [1:0] data_mem_ack"),
        ("input  logic        data_mem_ack", "input logic data_mem_ack_extra"),
        ("input  logic        data_mem_ack", "input logic `PORT_KIND data_mem_ack"),
        ("input  logic        data_mem_ack", "input logic data_mem_ack,\n    input logic data_mem_ack"),
        ("`ifdef ENABLE_SECOND_MEMORY", "`ifndef ENABLE_SECOND_MEMORY"),
        ("`ifdef ENABLE_SECOND_MEMORY", "`ifdef UNDECLARED_ROLE_MACRO"),
    )
    image = tmp_path / "data.hex"
    image.write_text("00000005\n")
    for index, (before, after) in enumerate(cases):
        assert source.count(before) >= 1
        wrapper = tmp_path / f"mutant-{index}.sv"
        wrapper.write_text(source.replace(before, after, 1))
        build = tmp_path / f"build-{index}"
        with mock.patch.object(hdl_process, "_run_capture") as run:
            with pytest.raises(ValueError, match="validation backing"):
                hdl_process.validate_wrapper_simulation(
                    "ibex", [], [], wrapper_path=wrapper, build_dir=build,
                    second_memory=True, data_memory_file=image,
                    validation_backing="dual_separate")
        assert not build.exists() and run.call_count == 0
    with pytest.raises(ValueError, match="single_shared backing requires no DATA"):
        hdl_process._require_sv_validation_backing_roles(OVERLAY, False)


def test_existing_plain_dual_role_remains_selected():
    wrapper = ROOT / "tests/fixtures/separate_memory/processorci_top.sv"
    hdl_process._require_sv_validation_backing_roles(wrapper, True)
