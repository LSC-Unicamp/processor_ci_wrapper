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
from core.workflow.binding import propose_connections, render_wrapper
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
            binding = await call("propose_connections", {"selection_id": selected["id"]})
            candidate = await call("render_wrapper", {"binding_id": binding["id"]})
            candidate_read = await call("read_candidate", {"candidate_id": candidate["id"],
                                                            "start": 0, "length": 8192})
            assert candidate_read["sha256"] == candidate["sha256"]
            assert "processorci_top" in candidate_read["text"]
            assert candidate_read["complete"]
            oversized_read = await call("read_candidate", {"candidate_id": candidate["id"],
                                                            "length": 16385})
            assert oversized_read["status"] == "input_error"
            compiled = await call("compile_wrapper", {"candidate_id": candidate["id"]})
            validated = await call("validate_wrapper", {"compile_id": compiled["id"]})
            assert selected["status"] == "selected_for_binding"
            assert detection["profile"] == "axi4lite-master32-single"
            assert binding["status"] == "admitted_for_render"
            assert candidate["status"] == "rendered_unvalidated"
            assert compiled["status"] == "compiled"
            assert validated["status"] == "behavior_pass"
            assert (await call("compile_wrapper", {"candidate_id": candidate["id"]}))["id"] == compiled["id"]
            assert (await call("validate_wrapper", {"compile_id": compiled["id"]}))["id"] == validated["id"]
            assert (await call("read_result", {"result_kind": "validation",
                                                "result_id": validated["id"]}))["id"] == validated["id"]
            (source / "rtl/fixture_core.sv").write_text("module fixture_core; endmodule\n")
            assert (await call("read_result", {"result_kind": "validation",
                                                "result_id": validated["id"]}))["id"] == validated["id"]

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


@pytest.mark.skipif(shutil.which("verilator") is None, reason="Verilator required")
def test_selected_verilator_options_are_observed_and_compiled_without_fixture_claim(tmp_path):
    from core.workflow.validation import compile_wrapper, validate_wrapper

    source, config, state = _case(tmp_path, "sv")
    document = json.loads(config.read_text())
    document["source_sets"]["source_files"] = document["source_sets"]["files"][:]
    document["tool_options"] = {"simulation": {
        "defines": ["EN_EXCEPT", "EN_RVZICSR"],
        "flags": {"verilator": ["-Wno-lint", "-Wno-fatal"]},
    }}
    config.write_text(json.dumps(document))
    project = initial.inspect_project(config_path=config, source_root=source,
                                      state_dir=state, stage="validation", frontend="verilator")
    interface = initial.inspect_interface(state_dir=state, project_id=project["id"])
    assert interface["status"] == "ok"
    for option in ("-DEN_EXCEPT", "-DEN_RVZICSR", "-Wno-lint", "-Wno-fatal"):
        assert option in interface["argv"]
    detection = initial.detect_bus(state_dir=state, interface_id=interface["id"])
    adapter = initial.list_adapters(state_dir=state, detection_id=detection["id"])["adapters"][0]
    selection = initial.select_adapter(state_dir=state, detection_id=detection["id"],
                                       adapter_id=adapter["adapter_id"])
    binding = propose_connections(state_dir=state, selection_id=selection["id"])
    candidate = render_wrapper(state_dir=state, binding_id=binding["id"])
    compiled = compile_wrapper(state_dir=state, candidate_id=candidate["id"])
    assert compiled["status"] == "compiled", compiled
    argv = compiled["steps"][0]["argv"]
    for option in ("-DEN_EXCEPT", "-DEN_RVZICSR", "-Wno-lint", "-Wno-fatal"):
        assert option in argv
    assert argv.count("-Wno-fatal") == 1
    validation = validate_wrapper(state_dir=state, compile_id=compiled["id"])
    assert validation["status"] == "unsupported"
    assert validation["qualification_status"] == "incomplete"


def test_verilator_observer_rejects_non_warning_flags_without_invoking_tool():
    from core.verilator_port_evidence import observe_sv_top

    evidence = observe_sv_top(["unused.sv"], "unused", protocol="unclassified",
                              warning_flags=["-I/tmp/unselected"])
    assert evidence.status == "unsupported"
    assert "warning waivers" in evidence.reason


def _selected_case(tmp_path: Path, frontend: str,
                   fixture: str = "axi4lite_single_core",
                   body: str | None = None) -> tuple[Path, Path, Path, dict]:
    suffix = "vhd" if frontend == "ghdl" else "sv"
    source, config, state = _case(tmp_path, suffix, fixture)
    if body is not None:
        (source / f"rtl/fixture_core.{suffix}").write_text(body)
        _git(source, "add", ".")
        _git(source, "-c", "user.name=Workflow", "-c", "user.email=workflow@example.invalid",
             "commit", "-qm", "pin selected body")
        document = json.loads(config.read_text())
        document["source_revision"] = _git(source, "rev-parse", "HEAD")
        config.write_text(json.dumps(document))
    project = initial.inspect_project(config_path=config, source_root=source,
                                      state_dir=state, stage="validation", frontend=frontend)
    interface = initial.inspect_interface(state_dir=state, project_id=project["id"])
    detection = initial.detect_bus(state_dir=state, interface_id=interface["id"])
    adapters = initial.list_adapters(state_dir=state, detection_id=detection["id"])
    assert len(adapters["adapters"]) == 1
    selected = initial.select_adapter(state_dir=state, detection_id=detection["id"],
                                      adapter_id=adapters["adapters"][0]["adapter_id"])
    return source, config, state, selected


@pytest.mark.skipif(shutil.which("verilator") is None, reason="Verilator required")
def test_sv_binding_and_private_rendered_candidate_compile(tmp_path):
    source, _, state, selected = _selected_case(tmp_path, "verilator")
    binding = propose_connections(state_dir=state, selection_id=selected["id"])
    assert binding["status"] == "admitted_for_render"
    assert len(binding["connections"]) == 21
    assert {row["core_port"]: (row["wrapper_signal"], row["operation"])
            for row in binding["connections"]}["rst_ni"] == ("rst_core", "invert")
    wrong = [dict(row) for row in binding["connections"]]
    wrong[2]["wrapper_signal"] = "unrelated_same_width"
    with pytest.raises(initial.WorkflowInputError, match="exact selected binding"):
        propose_connections(state_dir=state, selection_id=selected["id"], connections=wrong)
    assert propose_connections(state_dir=state, selection_id=selected["id"],
                               connections=binding["connections"])["id"] == binding["id"]
    code, via_cli_binding = _cli(
        "propose-connections", "--state-dir", str(state), "--selection-id", selected["id"],
        "--connections-json", json.dumps(binding["connections"]))
    assert code == 0 and via_cli_binding["id"] == binding["id"]
    code, rejected = _cli(
        "propose-connections", "--state-dir", str(state), "--selection-id", selected["id"],
        "--connections-json", json.dumps(wrong))
    assert code == 2 and rejected["status"] == "input_error"
    code, via_cli = _cli("render-wrapper", "--state-dir", str(state),
                         "--binding-id", binding["id"])
    assert code == 0 and via_cli["status"] == "rendered_unvalidated"
    candidate = state / via_cli["artifact"]
    assert candidate.is_file() and candidate.stat().st_mode & 0o077 == 0
    import hashlib
    assert hashlib.sha256(candidate.read_bytes()).hexdigest() == via_cli["sha256"]
    result = subprocess.run(("verilator", "--lint-only", "-Wno-fatal",
                             "--top-module", "processorci_top", "-DSIMULATION",
                             str(source / "rtl/fixture_core.sv"),
                             str(ROOT / "internal/axi4lite_to_wishbone.sv"),
                             str(candidate)), capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr[:1000]
    (source / "rtl/fixture_core.sv").write_text("module fixture_core; endmodule\n")
    with pytest.raises(initial.WorkflowInputError, match="selected source changed"):
        render_wrapper(state_dir=state, binding_id=binding["id"])
    from core.workflow.validation import compile_wrapper
    with pytest.raises(initial.WorkflowInputError, match="selected source changed"):
        compile_wrapper(state_dir=state, candidate_id=via_cli["id"])


@pytest.mark.skipif(shutil.which("ghdl") is None, reason="GHDL required")
def test_vhdl_binding_and_private_rendered_candidate_analyze(tmp_path):
    source, _, state, selected = _selected_case(tmp_path, "ghdl")
    binding = propose_connections(state_dir=state, selection_id=selected["id"])
    candidate_record = render_wrapper(state_dir=state, binding_id=binding["id"])
    candidate = state / candidate_record["artifact"]
    assert candidate.is_file() and "u_processor" in candidate.read_text()
    result = subprocess.run(("ghdl", "-a", "--std=08",
                             str(source / "rtl/fixture_core.vhd"),
                             str(ROOT / "internal/axi4lite_to_wishbone.vhd"),
                             str(candidate)), cwd=tmp_path, capture_output=True,
                            text=True, timeout=30)
    assert result.returncode == 0, result.stderr[:1000]
    code, compiled = _cli("compile-wrapper", "--state-dir", str(state),
                          "--candidate-id", candidate_record["id"])
    assert code == 0 and compiled["status"] == "compiled", compiled
    code, validated = _cli("validate-wrapper", "--state-dir", str(state),
                           "--compile-id", compiled["id"])
    assert code == 0 and validated["status"] == "behavior_pass", validated
    code, saved = _cli("read-result", "--state-dir", str(state),
                       "--result-kind", "validation", "--result-id", validated["id"])
    assert code == 0 and saved == validated


@pytest.mark.skipif(shutil.which("ghdl") is None, reason="GHDL required")
def test_ahb_fixed_oracle_and_unmatched_candidate_boundary(tmp_path):
    from core.workflow.validation import compile_wrapper, validate_wrapper

    source, _, state, selected = _selected_case(
        tmp_path / "pinned", "ghdl", "ahb_single_staged_core")
    binding = propose_connections(state_dir=state, selection_id=selected["id"])
    candidate = render_wrapper(state_dir=state, binding_id=binding["id"])
    compiled = compile_wrapper(state_dir=state, candidate_id=candidate["id"])
    assert compiled["status"] == "compiled"
    validated = validate_wrapper(state_dir=state, compile_id=compiled["id"])
    assert validated["status"] == "behavior_pass", validated
    assert validated["oracle_id"] == "ahb-single-pinned-v1"

    _, _, state, selected = _selected_case(
        tmp_path / "unmatched", "ghdl", "axi4lite_align_guard_core")
    binding = propose_connections(state_dir=state, selection_id=selected["id"])
    candidate = render_wrapper(state_dir=state, binding_id=binding["id"])
    compiled = compile_wrapper(state_dir=state, candidate_id=candidate["id"])
    assert compiled["status"] == "compiled"
    unsupported = validate_wrapper(state_dir=state, compile_id=compiled["id"])
    assert unsupported["status"] == "unsupported"
    assert "oracle_id" not in unsupported and unsupported["candidate_id"] == candidate["id"]


@pytest.mark.skipif(shutil.which("ghdl") is None, reason="GHDL required")
def test_failed_private_candidate_repair_replays_fixed_oracle(tmp_path):
    import hashlib
    from core.workflow.initial import _save_state
    from core.workflow.repair import inspect_trace, propose_patch, validate_patch, compare_candidates
    from core.workflow.validation import compile_wrapper

    _, _, state, selected = _selected_case(tmp_path, "ghdl", "ahb_single_staged_core")
    binding = propose_connections(state_dir=state, selection_id=selected["id"])
    base = render_wrapper(state_dir=state, binding_id=binding["id"])
    broken_bytes = b"THIS_IS_BROKEN\n" + (state / base["artifact"]).read_bytes()
    broken_sha = hashlib.sha256(broken_bytes).hexdigest()
    broken_artifact = state / "artifacts" / f"{broken_sha}.vhd"
    broken_artifact.write_bytes(broken_bytes)
    broken_artifact.chmod(0o600)
    broken = _save_state(state, "candidate", {
        **{key: value for key, value in base.items() if key not in {"id", "kind"}},
        "artifact": f"artifacts/{broken_sha}.vhd", "sha256": broken_sha,
        "size": len(broken_bytes),
    })
    failed = compile_wrapper(state_dir=state, candidate_id=broken["id"])
    assert failed["status"] == "compile_failed"
    trace = inspect_trace(state_dir=state, failure_kind="compile", failure_id=failed["id"])
    assert trace["first_mismatch"] and trace["candidate_sha256"] == broken_sha
    with pytest.raises(initial.WorkflowInputError, match="exactly once"):
        propose_patch(state_dir=state, failure_kind="compile",
                      failure_id=failed["id"],
                      edits=[{"old": "not present", "new": "x"}])
    proposal = propose_patch(state_dir=state, failure_kind="compile",
                             failure_id=failed["id"],
                             edits=[{"old": "THIS_IS_BROKEN", "new": "-- repaired fixture"}])
    assert proposal["status"] == "pending" and proposal["diff"]
    repaired = validate_patch(state_dir=state, proposal_id=proposal["id"])
    assert repaired["status"] == "validated", repaired
    assert validate_patch(state_dir=state, proposal_id=proposal["id"])["id"] == repaired["id"]
    compared = compare_candidates(state_dir=state, proposal_id=proposal["id"],
                                  patch_validation_id=repaired["id"])
    assert compared["status"] == "improved"
    assert compared["original_result_id"] == failed["id"]
    code, via_cli = _cli("compare-candidates", "--state-dir", str(state),
                         "--proposal-id", proposal["id"],
                         "--patch-validation-id", repaired["id"])
    assert code == 0 and via_cli == compared
    pytest.importorskip("fastmcp")
    from fastmcp import Client

    async def check_repair_facade():
        server = create_server(config=str(tmp_path / "fixture_core.json"),
                               source_root=str(tmp_path / "source"),
                               state_dir=str(state), frontend="ghdl")
        async with Client(server) as client:
            for name, arguments, wanted in (
                ("inspect_trace", {"failure_kind": "compile", "failure_id": failed["id"]},
                 trace["failure_id"]),
                ("propose_patch", {"failure_kind": "compile", "failure_id": failed["id"],
                                    "edits": [{"old": "THIS_IS_BROKEN", "new": "-- repaired fixture"}]},
                 proposal["id"]),
                ("validate_patch", {"proposal_id": proposal["id"]}, repaired["id"]),
                ("compare_candidates", {"proposal_id": proposal["id"],
                                        "patch_validation_id": repaired["id"]}, compared["id"]),
            ):
                response = await client.call_tool(name, arguments)
                assert not response.is_error
                record = json.loads(response.content[0].text)
                assert record.get("id", record.get("failure_id")) == wanted

    asyncio.run(check_repair_facade())


@pytest.mark.parametrize("frontend", ("verilator", "ghdl"))
def test_simple_axi4_single_uses_existing_fixed_oracle(tmp_path, frontend):
    from core.workflow.validation import compile_wrapper, validate_wrapper

    if shutil.which(frontend) is None:
        pytest.skip(f"{frontend} required")
    if frontend == "ghdl":
        from test_p4a_simple_vhdl_public_accepted import _core as selected_body
    else:
        from test_p4a_simple_sv_public_accepted import source_core as selected_body
    _, _, state, selected = _selected_case(tmp_path, frontend, body=selected_body())
    binding = propose_connections(state_dir=state, selection_id=selected["id"])
    candidate = render_wrapper(state_dir=state, binding_id=binding["id"])
    compiled = compile_wrapper(state_dir=state, candidate_id=candidate["id"])
    assert compiled["status"] == "compiled", compiled
    validated = validate_wrapper(state_dir=state, compile_id=compiled["id"])
    assert validated["status"] == "behavior_pass", validated
    assert validated["oracle_id"] == "simple-axi4-single-pinned-v1"


@pytest.mark.parametrize('case,top,source_name,profile,candidate_sha,oracle', (
    ('picorv32', 'picorv32_wb', 'picorv32.v', 'picorv32-wishbone-master32',
     'ca6e1c13c2d981184f3708aaa09d7ccac533aec52c53c8b2621a212da86942b7',
     'pico-wishbone-masked-v1'),
    ('VexRiscv', 'VexRiscv', 'VexRiscv.v', 'vexriscv-wishbone-dual',
     'af1499bc47f9de177a48ba4a9c47745db7d82923ae5cee4152602a5838547a22',
     'vex-wishbone-split-image-v1'),
))
def test_pinned_real_wishbone_direct_workflow(tmp_path, case, top, source_name,
                                               profile, candidate_sha, oracle):
    from core.workflow.validation import compile_wrapper, validate_wrapper

    root = Path('/home/gabcro/Code/Processor_CI/RV-Bench/cores') / case
    if not root.is_dir() or shutil.which('verilator') is None:
        pytest.skip('pinned real-core source or Verilator unavailable')
    config = tmp_path / f'{case}.json'
    config.write_text(json.dumps({
        'kind': 'core-config', 'schema_version': '1.1.0',
        'config_key': case, 'name': case, 'folder': case, 'repository': 'pinned',
        'source_revision': _git(root, 'rev-parse', 'HEAD'),
        'source_sets': {'files': [source_name], 'source_files': [], 'include_dirs': []},
        'elaboration': {'top': top},
    }))
    state = tmp_path / 'state'
    state.mkdir(mode=0o700)
    project = initial.inspect_project(config_path=config, source_root=root,
                                      state_dir=state, stage='validation', frontend='verilator')
    interface = initial.inspect_interface(state_dir=state, project_id=project['id'])
    assert interface['status'] == 'ok', interface['reason']
    detected = initial.detect_bus(state_dir=state, interface_id=interface['id'])
    assert detected['profile'] == profile
    assert detected['request_path_count'] == (2 if case == 'VexRiscv' else 1)
    assert detected['second_request_path'] is (case == 'VexRiscv')
    assert detected['second_memory_define'] is (case == 'VexRiscv')
    listed = initial.list_adapters(state_dir=state, detection_id=detected['id'])
    assert len(listed['adapters']) == 1
    if case == 'picorv32':
        assert len(listed['adapters'][0]['fixed_parameters']) == 25
        assert listed['adapters'][0]['endpoint_policy'] == 'pcpi-and-irq-zero-unused-outputs-v1'
    else:
        assert listed['adapters'][0]['policies'] == [
            'interrupts-low-v1', 'error-free-sink-v1', 'linear-cti-bte-per-beat-v1']
    selected = initial.select_adapter(state_dir=state, detection_id=detected['id'],
                                      adapter_id=listed['adapters'][0]['adapter_id'])
    binding = propose_connections(state_dir=state, selection_id=selected['id'])
    assert len(binding['connections']) == (24 if case == 'picorv32' else 27)
    wrong = [dict(row) for row in binding['connections']]
    wrong[0]['wrapper_signal'] = 'unrelated'
    with pytest.raises(initial.WorkflowInputError, match='exact selected binding'):
        propose_connections(state_dir=state, selection_id=selected['id'], connections=wrong)
    candidate = render_wrapper(state_dir=state, binding_id=binding['id'])
    assert candidate['sha256'] == candidate_sha
    compiled = compile_wrapper(state_dir=state, candidate_id=candidate['id'])
    assert compiled['status'] == 'compiled', compiled
    assert ('-DENABLE_SECOND_MEMORY' in compiled['steps'][0]['argv']) is (case == 'VexRiscv')
    validated = validate_wrapper(state_dir=state, compile_id=compiled['id'])
    assert validated['status'] == 'behavior_pass', validated
    assert validated['oracle_id'] == oracle
    assert validate_wrapper(state_dir=state, compile_id=compiled['id'])['id'] == validated['id']


@pytest.mark.parametrize("frontend,profile,adapter", (
    ("verilator", "lite_dual", "axi4lite_to_wishbone.sv"),
    ("ghdl", "lite_dual", "axi4lite_to_wishbone.vhd"),
    ("verilator", "simple_single", "axi4_to_wishbone.sv"),
    ("ghdl", "simple_single", "axi4_to_wishbone.vhd"),
    ("verilator", "simple_dual", "axi4_to_wishbone.sv"),
    ("ghdl", "simple_dual", "axi4_to_wishbone.vhd"),
    ("verilator", "ahb_single", "ahblite_to_wishbone.sv"),
    ("ghdl", "ahb_single", "ahblite_to_wishbone.vhd"),
))
def test_other_named_adapter_profiles_render_and_analyze(tmp_path, frontend, profile, adapter):
    if shutil.which(frontend) is None:
        pytest.skip(f"{frontend} required")
    from core.axi4lite_dual_selected_observation import _EXPECTED as lite_dual
    from core.simple_axi4_selected_observation import _EXPECTED as simple_single
    from core.simple_axi4_dual_selected_observation import _EXPECTED as simple_dual
    from core.make_wrapper import AHB_SINGLE_PORTS

    selected_ports = {
        "lite_dual": lite_dual, "simple_single": simple_single,
        "simple_dual": simple_dual, "ahb_single": AHB_SINGLE_PORTS,
    }[profile]
    suffix = "vhd" if frontend == "ghdl" else "sv"
    source, config, state = _case(tmp_path, suffix)
    if suffix == "sv":
        declarations = []
        for name, (direction, width) in selected_ports.items():
            vector = f" [{width - 1}:0]" if width > 1 else ""
            declarations.append(f"{direction} logic{vector} {name}")
        code = "module fixture_core (\n  " + ",\n  ".join(declarations) + "\n);\nendmodule\n"
    else:
        declarations = []
        for name, (direction, width) in selected_ports.items():
            kind = "std_logic" if width == 1 else f"std_logic_vector({width - 1} downto 0)"
            declarations.append(f"{name} : {'in' if direction == 'input' else 'out'} {kind}")
        code = ("library ieee; use ieee.std_logic_1164.all;\n"
                "entity fixture_core is port (\n  " + ";\n  ".join(declarations) +
                "\n); end entity;\narchitecture rtl of fixture_core is begin end architecture;\n")
    selected_source = source / f"rtl/fixture_core.{suffix}"
    selected_source.write_text(code)
    _git(source, "add", ".")
    _git(source, "-c", "user.name=Workflow", "-c", "user.email=workflow@example.invalid",
         "commit", "-qm", "pin other profile")
    document = json.loads(config.read_text())
    document["source_revision"] = _git(source, "rev-parse", "HEAD")
    config.write_text(json.dumps(document))
    project = initial.inspect_project(config_path=config, source_root=source,
                                      state_dir=state, stage="validation", frontend=frontend)
    interface = initial.inspect_interface(state_dir=state, project_id=project["id"])
    detection = initial.detect_bus(state_dir=state, interface_id=interface["id"])
    assert detection["status"] == "identified", detection
    assert detection["request_path_count"] == (2 if profile.endswith("dual") else 1)
    assert detection["second_request_path"] is profile.endswith("dual")
    assert detection["second_memory_define"] is (profile.endswith("dual") and frontend == "verilator")
    adapters = initial.list_adapters(state_dir=state, detection_id=detection["id"])
    assert len(adapters["adapters"]) == 1, adapters
    selected = initial.select_adapter(state_dir=state, detection_id=detection["id"],
                                      adapter_id=adapters["adapters"][0]["adapter_id"])
    binding = propose_connections(state_dir=state, selection_id=selected["id"])
    candidate_record = render_wrapper(state_dir=state, binding_id=binding["id"])
    assert candidate_record["second_request_path"] is profile.endswith("dual")
    candidate = state / candidate_record["artifact"]
    if frontend == "verilator":
        argv = ("verilator", "--lint-only", "-Wno-fatal", "--top-module",
                "processorci_top", "-DSIMULATION", str(selected_source),
                str(ROOT / "internal" / adapter), str(candidate))
        result = subprocess.run(argv, capture_output=True, text=True, timeout=30)
    else:
        argv = ("ghdl", "-a", "--std=08", str(selected_source),
                str(ROOT / "internal" / adapter), str(candidate))
        result = subprocess.run(argv, cwd=tmp_path, capture_output=True,
                                text=True, timeout=30)
    assert result.returncode == 0, result.stderr[:1000]
