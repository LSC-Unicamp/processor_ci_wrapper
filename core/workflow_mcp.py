"""Optional stdio MCP facade over the Wrapper workflow CLI.

The selected config and source root are fixed when the server starts. MCP
clients can pass only returned record IDs and a catalog adapter ID.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from core.workflow.initial import _state_dir


MAX_REPLY = 256 * 1024


def create_server(*, config: str, source_root: str, state_dir: str,
                  stage: str = "validation", frontend: str,
                  cli_argv: list[str] | None = None):
    from fastmcp import FastMCP

    source_arg, config_arg = Path(source_root), Path(config)
    if source_arg.is_symlink() or config_arg.is_symlink():
        raise ValueError("source root and config must not be symlinks")
    source = source_arg.resolve(strict=True)
    selected_config = config_arg.resolve(strict=True)
    state = _state_dir(state_dir)
    if state == source or state in source.parents or source in state.parents:
        raise ValueError("state must be separate from source root")
    prefix = cli_argv or [sys.executable, "-m", "core.workflow_cli"]
    server = FastMCP("ProcessorCI Wrapper workflow")

    def call(operation: str, *, project_id: str | None = None,
             interface_id: str | None = None, detection_id: str | None = None,
             adapter_id: str | None = None, selection_id: str | None = None,
             binding_id: str | None = None,
             candidate_id: str | None = None, compile_id: str | None = None,
             result_kind: str | None = None, result_id: str | None = None,
             connections: list[dict[str, str]] | None = None,
             failure_kind: str | None = None, failure_id: str | None = None,
             edits: list[dict[str, str]] | None = None,
             proposal_id: str | None = None,
             patch_validation_id: str | None = None,
             asset_edits: list[dict[str, str]] | None = None,
             behavior_contract: dict | None = None,
             state_machine_proposal_id: str | None = None,
             state_machine_validation_id: str | None = None,
             read_start: int | None = None, read_length: int | None = None) -> str:
        argv = [*prefix, operation, "--state-dir", str(state)]
        if operation == "inspect-project":
            argv += ["--config", str(selected_config), "--source-root", str(source),
                     "--stage", stage, "--frontend", frontend]
        for name, value in (("project-id", project_id), ("interface-id", interface_id),
                            ("detection-id", detection_id), ("adapter-id", adapter_id),
                            ("selection-id", selection_id), ("binding-id", binding_id),
                            ("candidate-id", candidate_id), ("compile-id", compile_id),
                            ("result-kind", result_kind), ("result-id", result_id),
                            ("failure-kind", failure_kind), ("failure-id", failure_id),
                            ("proposal-id", proposal_id),
                            ("patch-validation-id", patch_validation_id),
                            ("state-machine-proposal-id", state_machine_proposal_id),
                            ("state-machine-validation-id", state_machine_validation_id)):
            if value is not None:
                argv.extend((f"--{name}", value))
        if connections is not None:
            argv.extend(("--connections-json", json.dumps(connections, separators=(",", ":"))))
        if edits is not None:
            argv.extend(("--edits-json", json.dumps(edits, separators=(",", ":"))))
        if asset_edits is not None:
            argv.extend(("--asset-edits-json", json.dumps(asset_edits, separators=(",", ":"))))
        if behavior_contract is not None:
            argv.extend(("--behavior-contract-json", json.dumps(behavior_contract, separators=(",", ":"))))
        if read_start is not None:
            argv.extend(("--read-start", str(read_start)))
        if read_length is not None:
            argv.extend(("--read-length", str(read_length)))
        completed = subprocess.run(argv, stdin=subprocess.DEVNULL,
                                   capture_output=True,
                                   timeout=900 if operation == "validate-state-machine-patch" else
                                   300 if operation in {"compile-wrapper", "validate-wrapper", "validate-patch"} else 45,
                                   check=False,
                                   env={key: value for key, value in os.environ.items()
                                        if not key.startswith("GIT_")})
        if len(completed.stdout) > MAX_REPLY:
            raise ValueError("workflow CLI response exceeds byte limit")
        if completed.returncode not in (0, 2):
            raise RuntimeError("Wrapper workflow CLI failed")
        return completed.stdout.decode("utf-8")

    @server.tool
    def inspect_project() -> str:
        """Resolve and pin the selected neutral Wrapper job."""
        return call("inspect-project")

    @server.tool
    def inspect_interface(project_id: str) -> str:
        """Observe selected top ports and resolved values with the HDL frontend."""
        return call("inspect-interface", project_id=project_id)

    @server.tool
    def detect_bus(interface_id: str) -> str:
        """Classify the tool-observed bus without guessing a mapping."""
        return call("detect-bus", interface_id=interface_id)

    @server.tool
    def list_adapters(detection_id: str) -> str:
        """List candidate adapters for one detected bus and frontend."""
        return call("list-adapters", detection_id=detection_id)

    @server.tool
    def select_adapter(detection_id: str, adapter_id: str) -> str:
        """Record a checked candidate adapter choice for later binding."""
        return call("select-adapter", detection_id=detection_id,
                    adapter_id=adapter_id)

    @server.tool
    def propose_connections(selection_id: str,
                            connections: list[dict[str, str]] | None = None) -> str:
        """Admit a complete named or pinned direct binding."""
        return call("propose-connections", selection_id=selection_id,
                    connections=connections)

    @server.tool
    def render_wrapper(binding_id: str) -> str:
        """Render a private, pinned candidate without compiling or publishing it."""
        return call("render-wrapper", binding_id=binding_id)

    @server.tool
    def compile_wrapper(candidate_id: str) -> str:
        """Compile one pinned candidate with the fixed selected frontend job."""
        return call("compile-wrapper", candidate_id=candidate_id)

    @server.tool
    def read_candidate(candidate_id: str, start: int = 0, length: int = 8192) -> str:
        """Read a bounded verified candidate window by workflow ID."""
        return call("read-candidate", candidate_id=candidate_id,
                    read_start=start, read_length=length)

    @server.tool
    def validate_wrapper(compile_id: str) -> str:
        """Run only a matching fixed behavioral oracle on a compiled candidate."""
        return call("validate-wrapper", compile_id=compile_id)

    @server.tool
    def inspect_trace(failure_kind: str, failure_id: str) -> str:
        """Read the first saved compile or behavioral failure without rerunning it."""
        return call("inspect-trace", failure_kind=failure_kind, failure_id=failure_id)

    @server.tool
    def propose_patch(failure_kind: str, failure_id: str,
                      edits: list[dict[str, str]]) -> str:
        """Propose exact text edits to the private failed wrapper candidate."""
        return call("propose-patch", failure_kind=failure_kind,
                    failure_id=failure_id, edits=edits)

    @server.tool
    def validate_patch(proposal_id: str) -> str:
        """Compile and run the fixed oracle for one isolated repair proposal."""
        return call("validate-patch", proposal_id=proposal_id)

    @server.tool
    def compare_candidates(proposal_id: str, patch_validation_id: str) -> str:
        """Compare saved failed and repaired receipts without promotion."""
        return call("compare-candidates", proposal_id=proposal_id,
                    patch_validation_id=patch_validation_id)

    @server.tool
    def repair_contract(failure_kind: str, failure_id: str) -> str:
        """Read the fixed paired behavior contract for an eligible failed profile."""
        return call("repair-contract", failure_kind=failure_kind, failure_id=failure_id)

    @server.tool
    def read_state_machine_asset(failure_kind: str, failure_id: str,
                                 start: int = 0, length: int = 8192) -> str:
        """Read a bounded, pinned private endpoint from a real-core failure."""
        return call("read-state-machine-asset", failure_kind=failure_kind, failure_id=failure_id,
                    read_start=start, read_length=length)

    @server.tool
    def propose_state_machine_patch(failure_kind: str, failure_id: str,
                                    asset_edits: list[dict[str, str]],
                                    behavior_contract: dict) -> str:
        """Stage bounded adapter or template edits in private assets only."""
        return call("propose-state-machine-patch", failure_kind=failure_kind,
                    failure_id=failure_id, asset_edits=asset_edits,
                    behavior_contract=behavior_contract)

    @server.tool
    def validate_state_machine_patch(state_machine_proposal_id: str) -> str:
        """Render and run both fixed HDL protocol oracles for a staged proposal."""
        return call("validate-state-machine-patch",
                    state_machine_proposal_id=state_machine_proposal_id)

    @server.tool
    def compare_state_machine_candidates(state_machine_proposal_id: str,
                                         state_machine_validation_id: str) -> str:
        """Compare saved failure with both staged HDL oracle results."""
        return call("compare-state-machine-candidates",
                    state_machine_proposal_id=state_machine_proposal_id,
                    state_machine_validation_id=state_machine_validation_id)

    @server.tool
    def read_result(result_kind: str, result_id: str) -> str:
        """Read a saved compile or validation receipt without rerunning it."""
        return call("read-result", result_kind=result_kind, result_id=result_id)

    return server


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Optional Wrapper workflow MCP server")
    parser.add_argument("--config", required=True)
    parser.add_argument("--source-root", required=True)
    parser.add_argument("--state-dir", required=True)
    parser.add_argument("--stage", default="validation")
    parser.add_argument("--frontend", choices=("verilator", "ghdl"), required=True)
    args = parser.parse_args(argv)
    create_server(config=args.config, source_root=args.source_root,
                  state_dir=args.state_dir, stage=args.stage,
                  frontend=args.frontend).run(transport="stdio")


if __name__ == "__main__":
    main()
