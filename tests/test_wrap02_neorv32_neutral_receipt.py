"""Pure comparison of the new neutral NEORV32 job with the selected old job."""

from __future__ import annotations

import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT / "docs/p4c-neorv32-selected-effective-job-2026-12-12.json"
NEW = ROOT / "docs/wrap02-neorv32-neutral-executed-2026-12-14.json"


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
