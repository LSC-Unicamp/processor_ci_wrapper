"""Pure comparison of selected neutral jobs with earlier executed jobs."""

from __future__ import annotations

import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT / "docs/p4c-neorv32-selected-effective-job-2026-12-12.json"
NEW = ROOT / "docs/wrap02-neorv32-neutral-executed-2026-12-14.json"
IBEX_OLD = ROOT / "docs/cfg02-wrapper-ibex-main-actual-job.json"
IBEX_NEW = ROOT / "docs/wrap02-ibex-neutral-executed-2026-12-14.json"


def _normalized(argv: list[str]) -> list[str]:
    result = []
    for token in argv:
        token = re.sub(r"/tmp/processorci-validate-[^/]+", "{BUILD}", token)
        token = token.replace("/tmp/wrapper-p4c-neorv32-selected-receipt", "{WRAPPER}")
        token = token.replace(str(ROOT), "{WRAPPER}")
        result.append("ghdl" if token in {"ghdl", "/usr/bin/ghdl"} else token)
    return result


def test_neutral_selected_job_classifies_saved_command_and_input_drift() -> None:
    old = json.loads(OLD.read_text())
    new = json.loads(NEW.read_text())
    assert new["status"] == "pass" and new["smoke_only"] is True
    job = new["neutral_job"]
    assert job["schema"] == "wrapper-neutral-validation/v1"
    assert job["source_revision"] == old["source_revision"]
    assert job["wrapper"]["sha256"] == old["wrapper_sha256"]
    assert job["config"]["sha256"] == "24f06460eaf7af4569c30dc49aa0adfa5ac7c820eb1155276f179677f15169d6"
    assert len(job["rtl"]) == 20
    assert [item["sha256"] for item in job["rtl"]] == [item["sha256"] for item in old["source_files"]]
    assert len(job["commands"]) == len(old["stages"]) == 4
    for new_stage, old_stage in zip(job["commands"], old["stages"]):
        assert new_stage["returncode"] == old_stage["returncode"] == 0
        assert _normalized(new_stage["argv"]) == _normalized(old_stage["argv"])
    new_inputs = job["commands"][1]["input_files"]
    old_inputs = old["stages"][1]["input_files"]
    assert [Path(item["path"]).name for item in new_inputs] == [
        Path(item["path"]).name for item in old_inputs]
    assert [new_inputs[index]["sha256"] == old_inputs[index]["sha256"]
            for index in range(4)] == [True, False, False, True]


def test_ibex_neutral_job_preserves_selected_compile_command_shape() -> None:
    old = json.loads(IBEX_OLD.read_text())
    new = json.loads(IBEX_NEW.read_text())
    assert new["status"] == old["result"]["status"] == "pass"
    assert new["smoke_only"] is True
    job = new["neutral_job"]
    assert job["source_revision"] == old["source_revision"]
    assert job["wrapper"]["sha256"] == old["overlay_sha256"]
    assert job["config"]["sha256"] == "744384866e0632453eb2c0cc0ef3cf775767b7f8036858212d6ac7a21576a9fa"
    assert [Path(item["path"]).relative_to(
        "/home/gabcro/Code/Processor_CI/RV-Bench/cores/ibex").as_posix()
            for item in job["rtl"]] == old["selected_compile_sources"]
    assert len(job["rtl"]) == 65
    assert len(job["commands"]) == len(old["final_calls"]) == 2
    wrapper_root = str(ROOT)
    source_root = "/home/gabcro/Code/Processor_CI/RV-Bench/cores/ibex"
    selected_wrapper = wrapper_root + "/tests/fixtures/p1b_ibex_original_overlay.sv"
    for current, previous in zip(job["commands"], old["final_calls"]):
        argv = []
        for token in current["argv"]:
            token = re.sub(r"/tmp/processorci-validate-[^/]+", "{BUILD_DIR}", token)
            token = token.replace(selected_wrapper, "{OUTPUT_DIR}/ibex.sv")
            token = token.replace(wrapper_root + "/tests/fixtures", "{OUTPUT_DIR}")
            token = token.replace(wrapper_root, "{WRAPPER_ROOT}")
            token = token.replace(source_root, "{SOURCE_ROOT}")
            argv.append(token)
        assert current["returncode"] == previous["returncode"] == 0
        assert argv == previous["argv"]
