"""Audit saved P0-A executable evidence without launching HDL tools."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def receipt(relative: str) -> tuple[dict, dict]:
    path = ROOT / relative
    data = json.loads(path.read_text())
    return data, {"path": relative, "sha256": digest(path)}


def calls_have_success(calls: list[dict]) -> bool:
    return bool(calls) and all(call.get("returncode") == 0 for call in calls)


def make_matrix() -> dict:
    corpus, corpus_ref = receipt("docs/p0a-executable-corpus-checkpoint-2026-12-13.json")
    ibex, f03x = corpus["cases"]
    assert (ibex["case"], f03x["case"]) == ("ibex_sv", "f03x_vhdl")
    assert all(c["classification"] == "executed_signature_smoke" for c in (ibex, f03x))

    ahb, ahb_ref = receipt("docs/cfg02-wrapper-ahb-main-actual-jobs.json")
    noel = ahb["cases"]["NOEL-V"]
    assert noel["main"]["status"] == "runtime_error"
    assert noel["main"]["calls"][-1]["returncode"] == 1

    axi_sv, axi_sv_ref = receipt("docs/p4a-simple-sv-single-masks-receipt-2026-12-13.json")
    axi_vhdl, axi_vhdl_ref = receipt("docs/p4a-simple-vhdl-dual-partial-write-arbitration-receipt-2026-12-13.json")
    lite_sv, lite_sv_ref = receipt("docs/p4a-axi4lite-public-sv-dual-write-read-2026-12-12.json")
    assert calls_have_success(axi_sv["calls"])
    assert calls_have_success(axi_vhdl["stages"])
    assert calls_have_success(lite_sv["calls"])

    classic_path = ROOT / "docs/p0-classic-interface-semantics.md"
    classic_fixture = ROOT / "tests/fixtures/directed_workload/processorci_top.sv"
    classic_test = ROOT / "tests/test_regression_fixtures.py"
    assert "test_named_directed_workload_passes_and_extra_write_fails" in classic_test.read_text()
    classic_run, classic_ref = receipt("docs/p0a-classic-wb-directed-receipt-2026-12-13.json")
    assert classic_run["result"]["status"] == "pass"
    assert classic_run["result"]["directed_validation"]["status"] == "passed"
    assert classic_run["source_sha256_before"] == classic_run["source_sha256_after"]
    assert len(classic_run["effective_verilator_argv"]) == 1
    ahb_run, ahb_run_ref = receipt("docs/p0a-ahb-noelv-failure-receipt-2026-12-13.json")
    assert ahb_run["result"]["status"] == "runtime_error"
    assert ahb_run["calls"][-1]["returncode"] == 1
    assert "Timeout waiting for expected output" in ahb_run["calls"][-1]["stdout"]
    assert not any(line.startswith(("BUS:", "WB_EDGE:"))
                   for line in ahb_run["calls"][-1]["stdout"].splitlines())

    failure, failure_ref = receipt("docs/p0a-cv32e40s-failure-classification-2026-12-13.json")
    for name, item in failure["evidence"].items():
        if digest(ROOT / item["path"]) != item["sha256"]:
            raise ValueError(f"CV32E40S {name} referenced artifact hash differs")
    assert failure["failures"]["A"]["classification"] == "wrapper_write_response_gate_stall_in_pinned_profile"
    assert failure["failures"]["B"]["classification"] == "wrapper_fence_ack_tieoff_stall_in_pinned_profile"

    entries = [
        {
            "id": "classic_wb_directed_fixture",
            "evidence_class": "accepted_synthetic_executed_directed",
            "protocol": "classic non-pipelined Wishbone", "topology": "Single synthetic",
            "language": "SystemVerilog", "selection": "synthetic directed fixture",
            "receipt": classic_ref,
            "source_pins": classic_run["source_sha256_before"],
            "source_contract": {"path": str(classic_path.relative_to(ROOT)), "sha256": digest(classic_path),
                                "fixture_sha256": digest(classic_fixture),
                                "test_sha256": digest(classic_test)},
            "tool_sha256": classic_run["tool"]["sha256"],
            "effective_argv": {"compile": "effective_verilator_argv[0].argv",
                               "run": "effective_run_argv"},
            "artifact_sha256": "generated_artifact_sha256",
            "result": "directed pass; independent monitor/oracle pass; 4 responses, 4 accepted, 1 completion",
            "counts_as_executable_profile": True,
        },
        {
            "id": "ibex_pipelined_wb_sv",
            "evidence_class": "accepted_real_executed_smoke",
            "protocol": "pipelined Wishbone selection; classic timing unproved",
            "topology": "authored two_memory=true; actual roles unproved",
            "language": "SystemVerilog", "selection": "real selected overlay",
            "receipt": corpus_ref,
            "source_revision": corpus["source_revisions"]["ibex"],
            "config_sha256": ibex["profile"]["artifact_sha256"]["config"],
            "wrapper_sha256": ibex["profile"]["artifact_sha256"]["selected_wrapper"],
            "tool_sha256": corpus["tool_sha256"]["verilator"],
            "image_sha256": ibex["profile"]["artifact_sha256"]["memory_image"],
            "effective_argv": {"compile": "cases[0].profile.effective_commands.compile",
                               "run": "cases[0].profile.effective_commands.run"},
            "result": "signature smoke pass; directed workload unknown",
            "counts_as_executable_profile": True,
            "counts_as_classic_wb": False,
        },
        {
            "id": "noelv_ahb_vhdl_runtime_error",
            "evidence_class": "accepted_real_executed_failure_unclassified",
            "protocol": "AHB", "topology": "not established by failed runtime",
            "language": "VHDL", "selection": "real selected overlay",
            "receipt": ahb_ref,
            "source_revision": noel["source_revision"],
            "config_sha256": noel["config_sha256"],
            "wrapper_sha256": noel["overlay_wrapper_sha256"],
            "tool_version": ahb["tool"], "tool_sha256": None,
            "effective_argv": "cases.NOEL-V.main.calls[*].argv",
            "result": "GHDL runtime_error; final run returncode 1; first bus failure not retained",
            "counts_as_executable_profile": False,
            "missing": ["first bus operation/failure attribution", "tool binary hash"],
        },
        {
            "id": "noelv_ahb_vhdl_attributed_timeout_replay",
            "evidence_class": "accepted_real_executed_failure_no_bus_observation",
            "protocol": "AHB", "topology": "not established by failed runtime",
            "language": "VHDL", "selection": "real selected overlay",
            "receipt": ahb_run_ref,
            "source_revision": ahb_run["source_revision"],
            "config_sha256": ahb_run["config_sha256"],
            "wrapper_sha256": ahb_run["wrapper_sha256"],
            "tool_sha256": ahb_run["tool"]["sha256"],
            "effective_argv": "calls[*].argv",
            "artifact_sha256": "generated_artifact_sha256",
            "first_runtime_warning": "0 ms: NOEL-V endianness generic/AHB bus endianness signal mismatch",
            "first_terminal_error": "verification_tb.vhd:74 at 40005 ns: Timeout waiting for expected output",
            "observed_bus_events": 0,
            "counts_as_executable_profile": False,
            "missing": ["observed first AHB bus transaction or independent selected AHB sink completion"],
        },
        {
            "id": "simple_axi_sv_single_synthetic",
            "evidence_class": "accepted_synthetic_executed",
            "protocol": "simple AXI4 one-beat subset", "topology": "Single core-only",
            "language": "SystemVerilog", "selection": "generated synthetic processor",
            "receipt": axi_sv_ref,
            "source_pins": axi_sv["source_pins"],
            "config_sha256": axi_sv["config_sha256"],
            "wrapper_sha256": axi_sv["wrapper_sha256"],
            "core_sha256": axi_sv["core_sha256"],
            "bench_sha256": axi_sv["bench_sha256"],
            "effective_argv": "calls[*].argv",
            "result": "selected bounded mask/write/read fixture pass",
            "counts_as_executable_profile": True,
        },
        {
            "id": "simple_axi_vhdl_dual_synthetic",
            "evidence_class": "accepted_synthetic_executed",
            "protocol": "simple AXI4 one-beat subset", "topology": "Dual independent sinks",
            "language": "VHDL", "selection": "generated synthetic processor",
            "receipt": axi_vhdl_ref,
            "source_pins": axi_vhdl["source_pins"],
            "config_sha256": axi_vhdl["config_sha256"],
            "wrapper_sha256": axi_vhdl["wrapper_sha256"],
            "core_sha256": axi_vhdl["core_sha256"],
            "bench_sha256": axi_vhdl["bench_sha256"],
            "effective_argv": "stages[*].argv",
            "result": "selected bounded dual partial-write/read fixture pass",
            "counts_as_executable_profile": True,
        },
        {
            "id": "axi4_lite_sv_dual_synthetic",
            "evidence_class": "accepted_synthetic_executed",
            "protocol": "AXI4-Lite selected opt-in", "topology": "Dual independent sinks",
            "language": "SystemVerilog", "selection": "generated synthetic processor",
            "receipt": lite_sv_ref,
            "config_sha256": lite_sv["config_sha256"],
            "wrapper_sha256": lite_sv["wrapper_sha256"],
            "core_sha256": lite_sv["core_sha256"],
            "bench_sha256": lite_sv["bench_sha256"],
            "effective_argv": "calls[*].argv",
            "result": "selected bounded concurrent write/read fixture pass",
            "counts_as_executable_profile": True,
        },
        {
            "id": "f03x_custom_vhdl_smoke",
            "evidence_class": "accepted_real_executed_smoke",
            "protocol": "custom; classic Wishbone timing unproved",
            "topology": "authored two_memory=false/interface Dual conflict; actual roles unproved",
            "language": "VHDL", "selection": "real selected overlay",
            "receipt": corpus_ref,
            "source_revision": corpus["source_revisions"]["F03x"],
            "config_sha256": f03x["profile"]["artifact_sha256"]["config"],
            "wrapper_sha256": f03x["profile"]["artifact_sha256"]["selected_wrapper"],
            "tool_sha256": corpus["tool_sha256"]["ghdl"],
            "image_sha256": f03x["profile"]["artifact_sha256"]["memory_image"],
            "effective_argv": "cases[1].ghdl_argv[*].argv",
            "result": "signature smoke pass; directed workload unknown",
            "counts_as_executable_profile": True,
        },
    ]
    ahb_synthetic_path = ROOT / "docs/p0a-ahb-synthetic-single-receipt-2026-12-13.json"
    ahb_synthetic_covered = ahb_synthetic_path.is_file()
    if ahb_synthetic_covered:
        ahb_synthetic, ahb_synthetic_ref = receipt(str(ahb_synthetic_path.relative_to(ROOT)))
        if ahb_synthetic.get("result") != "pass" or len(ahb_synthetic.get("calls", [])) != 3:
            raise ValueError("selected AHB synthetic receipt does not prove one passing analysis/elaboration/run")
        if not calls_have_success(ahb_synthetic["calls"]):
            raise ValueError("selected AHB synthetic receipt has a failed tool command")
        if ahb_synthetic["expected_marker"] not in ahb_synthetic["calls"][-1]["stdout"]:
            raise ValueError("selected AHB synthetic pass marker is absent")
        config_bytes = json.dumps(ahb_synthetic["config"], sort_keys=True,
                                  separators=(",", ":")).encode()
        if hashlib.sha256(config_bytes).hexdigest() != ahb_synthetic["pins"]["config_sha256"]:
            raise ValueError("selected AHB synthetic config hash differs")
        if (ahb_synthetic["generated_artifact_sha256"]["tb_ahb_stalled_single.vhd"]["sha256"]
                != ahb_synthetic["pins"]["bench_sha256"]):
            raise ValueError("selected AHB synthetic bench artifact hash differs")
        entries.append({
            "id": "ahb_vhdl_single_synthetic_selected",
            "evidence_class": "accepted_synthetic_executed",
            "protocol": "AHB-Lite NONSEQ SINGLE to independent Wishbone sink",
            "topology": "Single", "language": "VHDL",
            "selection": "selected opt-in adapter synthetic bench",
            "receipt": ahb_synthetic_ref,
            "config_sha256": ahb_synthetic["pins"]["config_sha256"],
            "source_pins": {key: value for key, value in ahb_synthetic["pins"].items()
                            if key.endswith("sha256")},
            "tool_sha256": ahb_synthetic["pins"]["tool_sha256"],
            "effective_argv": "calls[*].argv",
            "artifact_sha256": "generated_artifact_sha256",
            "result": "one independent delayed-ACK read completion with stable selected request",
            "counts_as_executable_profile": True,
        })
    return {
        "schema": "wrapper-p0a-executable-profile-matrix/v1",
        "boundary": "source-only audit of accepted receipts; no HDL tool launched",
        "entries": entries,
        "separate_real_failure_classification": {
            "evidence_class": "accepted_real_executed_bounded_noncompletion_with_controls",
            "receipt": failure_ref,
            "matched_pins": failure["matched_pins"],
            "A": failure["failures"]["A"],
            "B": failure["failures"]["B"],
            "positive_reference": failure["positive_reference"],
            "evidence_artifacts": failure["evidence"],
            "limit": "A and B are bounded noncompletions; neither is a completed wrong final state",
        },
        "coverage": {
            "classic_wb": "covered by accepted directed synthetic SV fixture with exact real Verilator receipt",
            "ahb": ("covered by selected synthetic independent-sink SINGLE fixture; real NOEL-V runtime timeout remains"
                    if ahb_synthetic_covered else
                    "real selected timeout and 0 ms warning attributed; no observed AHB bus transaction or independent selected sink"),
            "simple_axi": "covered by accepted bounded synthetic SV Single and VHDL Dual",
            "axi4_lite": "covered by accepted bounded synthetic SV Dual",
            "single_topology": "covered by selected synthetic single sink only",
            "dual_topology": "covered by selected synthetic independent dual sinks",
            "systemverilog": "covered by real smoke and selected synthetic execution",
            "vhdl": "covered by real smoke and selected synthetic execution",
        },
        "representative_execution_covered": ahb_synthetic_covered,
        "coordinator_review_required": True,
        "frozen_p0a_criterion_satisfied": ahb_synthetic_covered,
        "gate_disposition": ("evidence_supports_closure_pending_independent_review"
                             if ahb_synthetic_covered else "open_missing_ahb_executable_profile"),
        "remaining_executable_jobs": ([] if ahb_synthetic_covered else [
            "one selected synthetic AHB SINGLE run with independent Wishbone sink and exact real GHDL argv/artifact hashes",
        ]),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = make_matrix()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"entries": len(result["entries"]),
                      "frozen_p0a_criterion_satisfied": result["frozen_p0a_criterion_satisfied"]}))


if __name__ == "__main__":
    main()
