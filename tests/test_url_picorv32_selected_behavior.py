"""One exact URL PicoRV32 job must earn behavior from the selected candidate."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from core.workflow.binding import propose_connections, render_wrapper
from core.workflow.initial import (
    detect_bus, inspect_interface, inspect_project, list_adapters, select_adapter,
)
from core.workflow.validation import (
    _selected_url_pico, compile_wrapper, validate_wrapper,
)


_REVISION = "ef203c2b0a3fb793280f5114941416c425c5b461"
_CONFIG_SHA = "1f2103078db821976b51b1920b1222e2da6b37143d31e71061f2c48cc6cb63de"
_DISCOVER_CONFIG_SHA = "557596f21da4f1fb7488a59e0564b138457ed2e415ade09cead8bcee7b8920ae"
_SOURCE_SHA = "0836050971b3c6cdd28ac3b1e5719a67fb645161912bef1e472e63995ceb0622"
_CANDIDATE_SHA = "ca6e1c13c2d981184f3708aaa09d7ccac533aec52c53c8b2621a212da86942b7"


@pytest.mark.parametrize("config_name,config_sha", [
    pytest.param("yosys_pico.json", _CONFIG_SHA, id="reviewed"),
    pytest.param("yosyshq_picorv32.json", _DISCOVER_CONFIG_SHA, id="discover"),
])
def test_exact_url_pico_job_runs_bounded_protocol_and_core_program(
    tmp_path: Path, config_name: str, config_sha: str,
):
    source_repository = Path(__file__).resolve().parents[2] / "RV-Bench/cores/picorv32"
    if not source_repository.is_dir() or shutil.which("verilator") is None:
        pytest.skip("pinned PicoRV32 repository or Verilator is unavailable")
    present = subprocess.run(["git", "-C", str(source_repository), "cat-file", "-e",
                              f"{_REVISION}^{{commit}}"], capture_output=True, check=False)
    if present.returncode:
        pytest.skip("pinned PicoRV32 commit is unavailable locally")
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
                     if line.startswith("MemAvailable:"))
    if available < 12 * 1024 * 1024 or shutil.disk_usage(tmp_path).free < 4 * 1024**3:
        pytest.skip("bounded real-core simulator resource threshold is unavailable")

    config = Path(__file__).parent / "fixtures" / config_name
    assert hashlib.sha256(config.read_bytes()).hexdigest() == config_sha
    reviewed = json.loads((config.parent / "yosys_pico.json").read_text())
    selected = json.loads(config.read_text())
    for key in ("kind", "schema_version", "source_sets", "elaboration", "tool_options"):
        assert selected[key] == reviewed[key]
    source = tmp_path / "source"
    subprocess.run(["git", "clone", "-q", "--shared", str(source_repository), str(source)],
                   check=True)
    subprocess.run(["git", "-C", str(source), "checkout", "-q", "--detach", _REVISION],
                   check=True)
    assert hashlib.sha256((source / "picorv32.v").read_bytes()).hexdigest() == _SOURCE_SHA

    state = tmp_path / "state"
    state.mkdir(mode=0o700)
    project = inspect_project(config_path=config, source_root=source, state_dir=state,
                              stage="validation", frontend="verilator")
    interface = inspect_interface(state_dir=state, project_id=project["id"])
    assert interface["status"] == "ok"
    detected = detect_bus(state_dir=state, interface_id=interface["id"])
    assert detected["profile"] == "picorv32-wishbone-master32"
    listed = list_adapters(state_dir=state, detection_id=detected["id"])
    selected = select_adapter(state_dir=state, detection_id=detected["id"],
                              adapter_id=listed["adapters"][0]["adapter_id"])
    binding = propose_connections(state_dir=state, selection_id=selected["id"])
    candidate = render_wrapper(state_dir=state, binding_id=binding["id"])
    assert candidate["sha256"] == _CANDIDATE_SHA
    assert _selected_url_pico(detected, project, candidate)
    assert not _selected_url_pico(detected, {**project, "config_sha256": "0" * 64}, candidate)

    compiled = compile_wrapper(state_dir=state, candidate_id=candidate["id"])
    assert compiled["status"] == "compiled", compiled
    validated = validate_wrapper(state_dir=state, compile_id=compiled["id"])
    assert validated["status"] == "behavior_pass", validated
    assert validated["qualification_status"] == "fully_qualified"
    assert validated["qualification"] == "fully-qualified"
    assert validated["missing_suite"] == []
    assert set(validated["completed_suite"]) == set(validated["required_suite"])
    scope = validated["qualification_scope"]
    assert scope["kind"] == "exact_url_picorv32_wishbone_single"
    assert scope["source_sha256"] == _SOURCE_SHA
    assert scope["candidate_sha256"] == _CANDIDATE_SHA
    assert (scope["response_count"], scope["accepted_count"]) == (50, 50)
    assert {_SOURCE_SHA, _CANDIDATE_SHA} <= {
        row["sha256"] for row in scope["behavior_compile_inputs"]
    }
