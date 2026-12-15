"""Focused Phase 5 saved-evidence publication and stale-handoff checks."""

from __future__ import annotations

import hashlib
import json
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


def test_reference_rejects_selected_input_drift(tmp_path: Path) -> None:
    source = tmp_path / "source"
    wrapper = tmp_path / "wrapper"
    source.mkdir()
    wrapper.mkdir()
    rtl = source / "top.sv"
    rtl.write_text("module top; endmodule\n")
    for name in ("config.json", "wrapper.sv", "program.hex"):
        (wrapper / name).write_text(name + "\n")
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
    }
    assert _verify(failed_ref, source, wrapper, neutral).status_level == "failed"
