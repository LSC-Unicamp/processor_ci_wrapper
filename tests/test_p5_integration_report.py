"""Focused Phase 5 saved-evidence publication and stale-handoff checks."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from core.reporting.integration import (
    IntegrationReportError, publish_saved_validation, verify_reference,
)


ROOT = Path(__file__).resolve().parents[1]
STAMP = "2026-12-15T00:00:00+00:00"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _verify(reference: Path, source: Path, wrapper: Path, neutral: dict,
            config_root: Path | None = None) -> object:
    return verify_reference(
        reference_path=reference, source_root=source, wrapper_root=wrapper,
        consumer="tests", expected_job_digest=neutral["effective_job_digest"],
        expected_config_sha256=neutral["config"]["sha256"],
        expected_source_revision=neutral["source_revision"],
        expected_wrapper_sha256=neutral["wrapper"]["sha256"],
        config_root=config_root,
    )


@pytest.mark.parametrize("core,receipt_name,external_config", [
    ("ibex", "wrap02-ibex-neutral-executed-2026-12-14.json", False),
    ("neorv32", "wrap02-neorv32-neutral-executed-2026-12-14.json", False),
    ("ibex", "cfg02-ibex-published-final-job-2026-12-14.json", True),
])
def test_publish_saved_real_receipts_without_new_execution(
        tmp_path: Path, core: str, receipt_name: str, external_config: bool) -> None:
    source = Path(f"/home/gabcro/Code/Processor_CI/RV-Bench/cores/{core}")
    receipt = ROOT / "docs" / receipt_name
    config_root = (Path("/home/gabcro/Code/Processor_CI/processor_ci_discover")
                   if external_config else None)
    saved = json.loads(receipt.read_text())
    report_path, reference = publish_saved_validation(
        receipt_path=receipt, source_root=source, wrapper_root=ROOT,
        output_dir=tmp_path, published_at=STAMP, config_root=config_root)
    report = json.loads(report_path.read_text())
    assert _verify(reference, source, ROOT, saved["neutral_job"], config_root).status_level == "smoke"
    assert report["selected_inputs"]["config_root"] == ("external" if external_config else "wrapper")
    if external_config:
        with pytest.raises(IntegrationReportError, match="external config root is required"):
            _verify(reference, source, ROOT, saved["neutral_job"])
    assert report["provenance"]["fresh_execution"] is False
    assert report["artifacts"]["receipt"]["sha256"] == _sha(receipt)
    assert report["artifacts"]["waveform"]["status"] == "not_retained_in_saved_receipt"
    assert report["validation"]["per_test"][0]["tests_package_id"] is None
    assert report["failure"]["cause"] == "none"
    assert report["execution"]["timeout_seconds"] == 120
    assert len(report["selected_inputs"]["rtl"]) == (65 if core == "ibex" else 20)
    assert report["commands"] == saved["neutral_job"]["commands"]
    assert report["observed_interface"]["status"] == "unavailable_in_neutral_receipt"
    assert not list(tmp_path.glob("*.vcd"))


def test_reference_rejects_tampering_and_wrong_expected_identity(tmp_path: Path) -> None:
    source = Path("/home/gabcro/Code/Processor_CI/RV-Bench/cores/neorv32")
    receipt = ROOT / "docs/wrap02-neorv32-neutral-executed-2026-12-14.json"
    neutral = json.loads(receipt.read_text())["neutral_job"]
    report_path, reference = publish_saved_validation(
        receipt_path=receipt, source_root=source, wrapper_root=ROOT,
        output_dir=tmp_path, published_at=STAMP)
    with pytest.raises(IntegrationReportError, match="expected identity"):
        verify_reference(
            reference_path=reference, source_root=source, wrapper_root=ROOT,
            consumer="inspector", expected_job_digest="0" * 64,
            expected_config_sha256=neutral["config"]["sha256"],
            expected_source_revision=neutral["source_revision"],
            expected_wrapper_sha256=neutral["wrapper"]["sha256"])
    report_path.write_bytes(report_path.read_bytes() + b" ")
    with pytest.raises(IntegrationReportError, match="report bytes differ"):
        _verify(reference, source, ROOT, neutral)


def test_directed_neorv32_handoff_and_retained_artifact_drift(tmp_path: Path) -> None:
    source = Path("/home/gabcro/Code/Processor_CI/RV-Bench/cores/neorv32")
    receipt = ROOT / "docs/p5-neorv32-directed-neutral-final-2026-12-15.json"
    saved = json.loads(receipt.read_text())
    report_path, reference = publish_saved_validation(
        receipt_path=receipt, source_root=source, wrapper_root=ROOT,
        output_dir=tmp_path / "published", published_at=STAMP)
    report = json.loads(report_path.read_text())
    assert _verify(reference, source, ROOT, saved["neutral_job"]).status_level == "directed"
    assert report["provenance"]["fresh_execution"] is True
    assert report["execution_time"] == saved["phase5_capture"]["completed_at"]
    assert report["validation"]["per_test"][0]["test_id"] == "t09_split"
    assert report["validation"]["directed_validation"]["response_count"] == 2
    assert report["validation"]["directed_validation"]["first_mismatch"] is None
    assert report["validation_profile"]["validation_backing"] == "dual_separate"
    assert report["failure"] == {"cause": "none", "first_failure": None, "review": None}
    assert report["observed_interface"]["status"] == "source_verified_selected_fixture"
    assert report["observed_interface"]["route_support"] == "compatibility_custom_native"
    assert set(report["artifacts"]) == {"receipt", "waveform", "ack_report",
                                        "per_test_report", "interface_evidence"}

    shadow = tmp_path / "shadow"
    selected = report["selected_inputs"]
    interface = json.loads((ROOT / report["artifacts"]["interface_evidence"]["path"]).read_text())
    for item in (selected["config"], selected["wrapper"], selected["program"],
                 selected["data_program"], *report["artifacts"].values(),
                 interface["binding_source"], interface["prior_checkpoint"]):
        target = shadow / item["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / item["path"], target)
    assert _verify(reference, source, shadow, saved["neutral_job"]).status_level == "directed"
    (shadow / report["artifacts"]["waveform"]["path"]).write_bytes(b"changed")
    with pytest.raises(IntegrationReportError, match="waveform bytes differ"):
        _verify(reference, source, shadow, saved["neutral_job"])


def test_reference_rejects_selected_input_drift(tmp_path: Path) -> None:
    source = tmp_path / "source"
    wrapper = tmp_path / "wrapper"
    source.mkdir()
    wrapper.mkdir()
    rtl = source / "top.sv"
    rtl.write_text("module top; endmodule\n")
    for name in ("config.json", "wrapper.sv", "program.hex"):
        (wrapper / name).write_text(name + "\n")
    (wrapper / "config.json").write_text("{}\n")
    subprocess.run(["git", "init", "-q", str(source)], check=True)
    subprocess.run(["git", "-C", str(source), "add", "top.sv"], check=True)
    subprocess.run(["git", "-C", str(source), "-c", "user.name=Test",
                    "-c", "user.email=test@example.org", "commit", "-qm", "pin"], check=True)
    revision = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()

    def pin(path: Path) -> dict[str, str]:
        return {"path": str(path), "sha256": _sha(path)}

    neutral = {
        "schema": "wrapper-neutral-validation/v1", "source_revision": revision,
        "effective_job_digest": "a" * 64, "core_digest": "b" * 64,
        "source_list_digest": "c" * 64, "config": pin(wrapper / "config.json"),
        "wrapper": pin(wrapper / "wrapper.sv"), "program": pin(wrapper / "program.hex"),
        "data_program": None, "rtl": [pin(rtl)], "include_dirs": [],
        "include_tree": {"file_count": 0, "sha256": hashlib.sha256(b"[]").hexdigest()},
        "applied_execution": {"backend": "verilator", "timeout_seconds": 1,
                              "simulation_cycles": 5},
        "commands": [{"argv": ["verilator", "--version"], "returncode": 0}],
    }
    receipt = wrapper / "receipt.json"
    receipt.write_text(json.dumps({
        "processor": "synthetic", "status": "pass", "stage": "runtime",
        "reason": "synthetic smoke", "smoke_only": True,
        "signature_found": True, "neutral_job": neutral,
    }))
    _, reference = publish_saved_validation(
        receipt_path=receipt, source_root=source, wrapper_root=wrapper,
        output_dir=tmp_path / "reports", published_at=STAMP)
    assert _verify(reference, source, wrapper, neutral).status_level == "smoke"
    (wrapper / "program.hex").write_text("changed\n")
    with pytest.raises(IntegrationReportError, match="bytes differ"):
        _verify(reference, source, wrapper, neutral)
    (wrapper / "program.hex").write_text("program.hex\n")
    failure = json.loads(receipt.read_text())
    failure.update(status="compile_error", stage="compile", reason="first compile error",
                   smoke_only=False, signature_found=False, stderr_tail="first diagnostic")
    failure["neutral_job"]["commands"][0]["returncode"] = 1
    receipt.write_text(json.dumps(failure))
    with pytest.raises(IntegrationReportError, match="saved receipt bytes are stale"):
        _verify(reference, source, wrapper, neutral)
    failed_report, failed_ref = publish_saved_validation(
        receipt_path=receipt, source_root=source, wrapper_root=wrapper,
        output_dir=tmp_path / "failed", published_at=STAMP)
    failed = json.loads(failed_report.read_text())
    assert failed["failure"] == {
        "cause": "unknown",
        "first_failure": {"stage": "compile", "reason": "first compile error",
                          "stdout_tail": None, "stderr_tail": "first diagnostic"},
        "review": None,
    }
    assert _verify(failed_ref, source, wrapper, neutral).status_level == "failed"
    first = failed["failure"]["first_failure"]
    first_sha = hashlib.sha256(json.dumps(
        first, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
    review_path = wrapper / "review.json"
    review_path.write_text(json.dumps({
        "kind": "wrapper-failure-review", "schema_version": "1.0.0",
        "cause": "harness_or_environment", "basis": "tool_diagnostic",
        "first_failure_sha256": first_sha, "reviewer": "fixture-review"}))
    failure["phase5_failure_review"] = {"path": str(review_path),
                                        "sha256": _sha(review_path)}
    receipt.write_text(json.dumps(failure))
    reviewed_report, reviewed_ref = publish_saved_validation(
        receipt_path=receipt, source_root=source, wrapper_root=wrapper,
        output_dir=tmp_path / "reviewed", published_at=STAMP)
    assert json.loads(reviewed_report.read_text())["failure"]["cause"] == "harness_or_environment"
    assert _verify(reviewed_ref, source, wrapper, neutral).status_level == "failed"
    review_path.write_text("changed")
    with pytest.raises(IntegrationReportError, match="failure_review bytes differ"):
        _verify(reviewed_ref, source, wrapper, neutral)
