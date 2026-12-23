"""Qualification stays tied to selected bytes and a proved behavior run."""

from core.workflow import pico_validation
from core.workflow.validation import (
    _qualification_coverage, _selected_url_pico,
    _URL_PICO_CONFIG_SHA256, _URL_PICO_DEFINES, _URL_PICO_FLAGS,
    _URL_PICO_SOURCE_REVISION,
)


def test_validation_coverage_fails_closed_even_after_fixture_oracle_passes():
    coverage = _qualification_coverage(oracle_passed=True, oracle_id="pinned-oracle")

    assert coverage["qualification_status"] == "incomplete"
    assert coverage["fixture_oracle"] == {
        "status": "pass", "oracle_id": "pinned-oracle",
        "scope": "exact_pinned_fixture_only",
    }
    assert set(coverage["completed_suite"]) == {
        "selected_source_and_binding_integrity", "generated_candidate_compilation",
    }
    assert set(coverage["missing_suite"]) == {
        "candidate_route_protocol_behavior", "selected_core_execution_behavior",
    }
    assert set(coverage["required_suite"]) == set(coverage["completed_suite"] +
                                                   coverage["missing_suite"])


def test_selected_pico_qualification_requires_exact_job_identity():
    detection = {"profile": "picorv32-wishbone-master32"}
    project = {
        "frontend": "verilator", "config_sha256": _URL_PICO_CONFIG_SHA256,
        "source_revision": _URL_PICO_SOURCE_REVISION, "top": "picorv32_wb",
        "source_hashes": [["picorv32.v", pico_validation._SOURCE_SHA]],
        "include_dirs": [], "source_files": ["picorv32.v"],
        "defines": _URL_PICO_DEFINES, "flags": _URL_PICO_FLAGS,
        "verilog_params": {}, "generator_inputs": [],
    }
    candidate = {"sha256": pico_validation._CANDIDATE_SHA,
                 "request_path_count": 1, "second_memory_define": False}
    assert _selected_url_pico(detection, project, candidate)
    assert not _selected_url_pico(detection, {**project, "config_sha256": "0" * 64}, candidate)
    assert not _selected_url_pico(detection, {**project, "source_revision": "0" * 40}, candidate)
    assert not _selected_url_pico(detection, {**project, "flags": _URL_PICO_FLAGS[:-1]}, candidate)
    assert not _selected_url_pico(detection, project, {**candidate, "sha256": "0" * 64})
