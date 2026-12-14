"""Real, bounded initial Wrapper CLI/MCP workflow and fail-closed pins."""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from core.workflow import initial
from core.workflow_mcp import create_server


ROOT = Path(__file__).resolve().parents[1]


def _git(root: Path, *args: str) -> str:
    return subprocess.run(("git", *args), cwd=root, check=True,
                          capture_output=True, text=True).stdout.strip()


def _case(tmp_path: Path, suffix: str, fixture: str = "axi4lite_single_core") -> tuple[Path, Path, Path]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    source = tmp_path / "source"
    source.mkdir()
    relative = f"rtl/fixture_core.{suffix}"
    target = source / relative
    target.parent.mkdir()
    target.write_bytes((ROOT / "core/fixtures" / f"{fixture}.{suffix}").read_bytes())
    _git(source, "init", "-q")
    _git(source, "add", ".")
    _git(source, "-c", "user.name=Workflow", "-c", "user.email=workflow@example.invalid",
         "commit", "-qm", "pin")
    document = {
        "kind": "core-config", "schema_version": "1.1.0",
        "config_key": "fixture_core", "name": "Workflow fixture",
        "folder": "fixture", "repository": "synthetic",
        "source_revision": _git(source, "rev-parse", "HEAD"),
        "source_sets": {"files": [relative], "source_files": [], "include_dirs": []},
        "elaboration": {"top": "fixture_core"},
    }
    config = tmp_path / "fixture_core.json"
    config.write_text(json.dumps(document))
    state = tmp_path / "state"
    state.mkdir(mode=0o700)
    return source, config, state


def _cli(*args: str) -> tuple[int, dict]:
    result = subprocess.run((sys.executable, "-m", "core.workflow_cli", *args),
                            cwd=ROOT, capture_output=True, text=True, timeout=45)
    return result.returncode, json.loads(result.stdout)


@pytest.mark.skipif(shutil.which("verilator") is None, reason="Verilator required")
def test_sv_cli_selects_only_detected_adapter_and_rejects_stale_source(tmp_path):
    source, config, state = _case(tmp_path, "sv")
    common = ("--state-dir", str(state))
    code, project = _cli("inspect-project", *common, "--config", str(config),
                         "--source-root", str(source), "--frontend", "verilator")
    assert code == 0 and project["status"] == "inspected"
    assert project["effective_job_digest"] and len(project["source_hashes"]) == 1
    code, interface = _cli("inspect-interface", *common, "--project-id", project["id"])
    assert code == 0 and interface["status"] == "ok"
    assert len(interface["interface"]["ports"]) == 21
    code, detected = _cli("detect-bus", *common, "--interface-id", interface["id"])
    assert code == 0 and (detected["status"], detected["protocol"], detected["profile"]) == (
        "identified", "axi4-lite", "axi4lite-master32-single")
    code, available = _cli("list-adapters", *common, "--detection-id", detected["id"])
    assert code == 0 and [row["adapter_id"] for row in available["adapters"]] == [
        "axi4lite-single-sv-v1"]
    code, wrong = _cli("select-adapter", *common, "--detection-id", detected["id"],
                       "--adapter-id", "ahb-single-sv-v1")
    assert code == 2 and wrong["status"] == "input_error"
    code, selected = _cli("select-adapter", *common, "--detection-id", detected["id"],
                          "--adapter-id", "axi4lite-single-sv-v1")
    assert code == 0 and selected["status"] == "selected_for_binding"
    assert selected["adapter"]["source_sha256"] and selected["qualification"].startswith("none")
    (source / "rtl/fixture_core.sv").write_text("module fixture_core; endmodule\n")
    code, stale = _cli("detect-bus", *common, "--interface-id", interface["id"])
    assert code == 2 and stale["status"] == "input_error"
    assert "selected source changed" in stale["error"]


@pytest.mark.skipif(shutil.which("ghdl") is None, reason="GHDL required")
def test_vhdl_default_work_library_and_config_drift(tmp_path):
    source, config, state = _case(tmp_path, "vhd")
    project = initial.inspect_project(config_path=config, source_root=source, state_dir=state,
                                      stage="validation", frontend="ghdl")
    interface = initial.inspect_interface(state_dir=state, project_id=project["id"])
    assert interface["status"] == "ok" and len(interface["interface"]["ports"]) == 21
    detection = initial.detect_bus(state_dir=state, interface_id=interface["id"])
    assert detection["profile"] == "axi4lite-master32-single"
    adapters = initial.list_adapters(state_dir=state, detection_id=detection["id"])
    assert [row["adapter_id"] for row in adapters["adapters"]] == ["axi4lite-single-vhdl-v1"]
    config.write_bytes(config.read_bytes() + b" ")
    with pytest.raises(initial.WorkflowInputError, match="config digest changed"):
        initial.select_adapter(state_dir=state, detection_id=detection["id"],
                               adapter_id="axi4lite-single-vhdl-v1")


@pytest.mark.skipif(shutil.which("verilator") is None, reason="Verilator required")
def test_mcp_facade_uses_same_cli_operations(tmp_path):
    pytest.importorskip("fastmcp")
    from fastmcp import Client

    source, config, state = _case(tmp_path, "sv")
    server = create_server(config=str(config), source_root=str(source),
                           state_dir=str(state), frontend="verilator")

    async def check():
        async with Client(server) as client:
            async def call(name, arguments):
                response = await client.call_tool(name, arguments)
                assert not response.is_error
                return json.loads(response.content[0].text)

            project = await call("inspect_project", {})
            interface = await call("inspect_interface", {"project_id": project["id"]})
            detection = await call("detect_bus", {"interface_id": interface["id"]})
            listed = await call("list_adapters", {"detection_id": detection["id"]})
            selected = await call("select_adapter", {
                "detection_id": detection["id"],
                "adapter_id": listed["adapters"][0]["adapter_id"],
            })
            assert selected["status"] == "selected_for_binding"
            assert detection["profile"] == "axi4lite-master32-single"

    asyncio.run(check())


@pytest.mark.skipif(shutil.which("verilator") is None, reason="Verilator required")
def test_dual_and_simple_profiles_do_not_select_single_axi4lite(tmp_path):
    from core.axi4lite_dual_selected_observation import _EXPECTED as lite_dual
    from core.simple_axi4_selected_observation import _EXPECTED as simple_single
    from core.simple_axi4_dual_selected_observation import _EXPECTED as simple_dual

    for label, ports, wanted in (
        ("lite_dual", lite_dual, "axi4lite-dual-sv-v1"),
        ("simple_single", simple_single, "simple-axi4-single-sv-v1"),
        ("simple_dual", simple_dual, "simple-axi4-dual-sv-v1"),
    ):
        source, config, state = _case(tmp_path / label, "sv")
        declarations = []
        for name, (direction, width) in ports.items():
            vector = f" [{width - 1}:0]" if width > 1 else ""
            declarations.append(f"{direction} logic{vector} {name}")
        (source / "rtl/fixture_core.sv").write_text(
            "module fixture_core (\n  " + ",\n  ".join(declarations) + "\n);\nendmodule\n")
        _git(source, "add", ".")
        _git(source, "-c", "user.name=Workflow", "-c", "user.email=workflow@example.invalid",
             "commit", "-qm", "pin selected ports")
        document = json.loads(config.read_text())
        document["source_revision"] = _git(source, "rev-parse", "HEAD")
        config.write_text(json.dumps(document))
        project = initial.inspect_project(config_path=config, source_root=source,
                                          state_dir=state, stage="validation", frontend="verilator")
        interface = initial.inspect_interface(state_dir=state, project_id=project["id"])
        assert interface["status"] == "ok"
        detected = initial.detect_bus(state_dir=state, interface_id=interface["id"])
        assert detected["status"] == "identified"
        available = initial.list_adapters(state_dir=state, detection_id=detected["id"])
        assert [row["adapter_id"] for row in available["adapters"]] == [wanted]
        with pytest.raises(initial.WorkflowInputError):
            initial.select_adapter(state_dir=state, detection_id=detected["id"],
                                   adapter_id="axi4lite-single-sv-v1")


@pytest.mark.skipif(shutil.which("verilator") is None, reason="Verilator required")
def test_unknown_bus_has_no_adapter_fallback(tmp_path):
    source, config, state = _case(tmp_path, "sv")
    (source / "rtl/fixture_core.sv").write_text(
        "module fixture_core(input logic clk_i, output logic custom_request);\n"
        "assign custom_request = clk_i;\nendmodule\n")
    _git(source, "add", ".")
    _git(source, "-c", "user.name=Workflow", "-c", "user.email=workflow@example.invalid",
         "commit", "-qm", "pin custom core")
    document = json.loads(config.read_text())
    document["source_revision"] = _git(source, "rev-parse", "HEAD")
    config.write_text(json.dumps(document))
    project = initial.inspect_project(config_path=config, source_root=source,
                                      state_dir=state, stage="validation", frontend="verilator")
    interface = initial.inspect_interface(state_dir=state, project_id=project["id"])
    detected = initial.detect_bus(state_dir=state, interface_id=interface["id"])
    assert detected["status"] == "unknown" and detected["protocol"] is None
    assert initial.list_adapters(state_dir=state, detection_id=detected["id"])["adapters"] == []


@pytest.mark.skipif(shutil.which("verilator") is None, reason="Verilator required")
def test_unconsumed_include_inputs_do_not_produce_bus_selection(tmp_path):
    source, config, state = _case(tmp_path, "sv")
    (source / "include").mkdir()
    document = json.loads(config.read_text())
    document["source_sets"]["include_dirs"] = ["include"]
    config.write_text(json.dumps(document))
    project = initial.inspect_project(config_path=config, source_root=source,
                                      state_dir=state, stage="validation", frontend="verilator")
    interface = initial.inspect_interface(state_dir=state, project_id=project["id"])
    assert interface["status"] == "unsupported" and interface["interface"] is None
    detected = initial.detect_bus(state_dir=state, interface_id=interface["id"])
    assert detected["status"] == "unsupported"
    assert initial.list_adapters(state_dir=state, detection_id=detected["id"])["adapters"] == []
