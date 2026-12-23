"""Model-neutral CLI for Wrapper's initial MCP workflow operations."""

from __future__ import annotations

import argparse
import json

from core.workflow.binding import propose_connections, render_wrapper
from core.workflow.initial import (
    WorkflowInputError, detect_bus, inspect_interface, inspect_project,
    list_adapters, select_adapter,
)
from core.workflow.validation import compile_wrapper, read_candidate, read_result, validate_wrapper
from core.workflow.repair import inspect_trace, propose_patch, validate_patch, compare_candidates
from core.workflow.state_machine import (
    repair_contract, propose_state_machine_patch, validate_state_machine_patch,
    compare_state_machine_candidates, read_state_machine_asset,
)
from core.workflow.budget import apply_process_limits, reserve_operation


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="wrapper workflow")
    parser.add_argument("operation", choices=(
        "inspect-project", "inspect-interface", "detect-bus",
        "list-adapters", "select-adapter", "propose-connections",
        "render-wrapper", "compile-wrapper", "validate-wrapper", "read-result",
        "read-candidate",
        "inspect-trace", "propose-patch", "validate-patch", "compare-candidates",
        "repair-contract", "read-state-machine-asset", "propose-state-machine-patch", "validate-state-machine-patch",
        "compare-state-machine-candidates"))
    parser.add_argument("--state-dir", required=True)
    parser.add_argument("--config")
    parser.add_argument("--discovery-report")
    parser.add_argument("--source-root")
    parser.add_argument("--stage", default="validation")
    parser.add_argument("--frontend", choices=("verilator", "ghdl"))
    parser.add_argument("--project-id")
    parser.add_argument("--interface-id")
    parser.add_argument("--detection-id")
    parser.add_argument("--adapter-id")
    parser.add_argument("--selection-id")
    parser.add_argument("--binding-id")
    parser.add_argument("--candidate-id")
    parser.add_argument("--read-start", type=int, default=0)
    parser.add_argument("--read-length", type=int, default=8192)
    parser.add_argument("--compile-id")
    parser.add_argument("--result-kind")
    parser.add_argument("--result-id")
    parser.add_argument("--connections-json")
    parser.add_argument("--failure-kind")
    parser.add_argument("--failure-id")
    parser.add_argument("--edits-json")
    parser.add_argument("--proposal-id")
    parser.add_argument("--patch-validation-id")
    parser.add_argument("--asset-edits-json")
    parser.add_argument("--behavior-contract-json")
    parser.add_argument("--state-machine-proposal-id")
    parser.add_argument("--state-machine-validation-id")
    args = parser.parse_args(argv)
    try:
        reserve_operation(args.state_dir, args.operation)
        apply_process_limits(args.operation)
        if args.operation == "inspect-project":
            if not args.config or not args.source_root or not args.frontend:
                raise WorkflowInputError("inspect-project requires config, source-root and frontend")
            result = inspect_project(config_path=args.config, source_root=args.source_root,
                                     state_dir=args.state_dir, stage=args.stage,
                                     frontend=args.frontend,
                                     discovery_report_path=args.discovery_report)
        elif args.operation == "inspect-interface":
            if not args.project_id:
                raise WorkflowInputError("inspect-interface requires project-id")
            result = inspect_interface(state_dir=args.state_dir, project_id=args.project_id)
        elif args.operation == "detect-bus":
            if not args.interface_id:
                raise WorkflowInputError("detect-bus requires interface-id")
            result = detect_bus(state_dir=args.state_dir, interface_id=args.interface_id)
        elif args.operation == "list-adapters":
            if not args.detection_id:
                raise WorkflowInputError("list-adapters requires detection-id")
            result = list_adapters(state_dir=args.state_dir, detection_id=args.detection_id)
        elif args.operation == "select-adapter":
            if not args.detection_id or not args.adapter_id:
                raise WorkflowInputError("select-adapter requires detection-id and adapter-id")
            result = select_adapter(state_dir=args.state_dir, detection_id=args.detection_id,
                                    adapter_id=args.adapter_id)
        elif args.operation == "propose-connections":
            if not args.selection_id:
                raise WorkflowInputError("propose-connections requires selection-id")
            if args.connections_json and len(args.connections_json) > 65536:
                raise WorkflowInputError("connections JSON exceeds byte limit")
            connections = (json.loads(args.connections_json)
                           if args.connections_json is not None else None)
            result = propose_connections(state_dir=args.state_dir,
                                         selection_id=args.selection_id,
                                         connections=connections)
        elif args.operation == "render-wrapper":
            if not args.binding_id:
                raise WorkflowInputError("render-wrapper requires binding-id")
            result = render_wrapper(state_dir=args.state_dir, binding_id=args.binding_id)
        elif args.operation == "compile-wrapper":
            if not args.candidate_id:
                raise WorkflowInputError("compile-wrapper requires candidate-id")
            result = compile_wrapper(state_dir=args.state_dir, candidate_id=args.candidate_id)
        elif args.operation == "read-candidate":
            if not args.candidate_id:
                raise WorkflowInputError("read-candidate requires candidate-id")
            result = read_candidate(state_dir=args.state_dir, candidate_id=args.candidate_id,
                                    start=args.read_start, length=args.read_length)
        elif args.operation == "validate-wrapper":
            if not args.compile_id:
                raise WorkflowInputError("validate-wrapper requires compile-id")
            result = validate_wrapper(state_dir=args.state_dir, compile_id=args.compile_id)
        elif args.operation == "inspect-trace":
            if not args.failure_kind or not args.failure_id:
                raise WorkflowInputError("inspect-trace requires failure-kind and failure-id")
            result = inspect_trace(state_dir=args.state_dir, failure_kind=args.failure_kind,
                                   failure_id=args.failure_id)
        elif args.operation == "propose-patch":
            if not args.failure_kind or not args.failure_id or args.edits_json is None:
                raise WorkflowInputError("propose-patch requires failure-kind, failure-id and edits-json")
            if len(args.edits_json.encode()) > 65536:
                raise WorkflowInputError("patch edits JSON exceeds byte limit")
            result = propose_patch(state_dir=args.state_dir, failure_kind=args.failure_kind,
                                   failure_id=args.failure_id, edits=json.loads(args.edits_json))
        elif args.operation == "validate-patch":
            if not args.proposal_id:
                raise WorkflowInputError("validate-patch requires proposal-id")
            result = validate_patch(state_dir=args.state_dir, proposal_id=args.proposal_id)
        elif args.operation == "compare-candidates":
            if not args.proposal_id or not args.patch_validation_id:
                raise WorkflowInputError("compare-candidates requires proposal-id and patch-validation-id")
            result = compare_candidates(state_dir=args.state_dir, proposal_id=args.proposal_id,
                                        patch_validation_id=args.patch_validation_id)
        elif args.operation == "repair-contract":
            if not args.failure_kind or not args.failure_id:
                raise WorkflowInputError("repair-contract requires failure-kind and failure-id")
            result = repair_contract(state_dir=args.state_dir, failure_kind=args.failure_kind,
                                     failure_id=args.failure_id)
        elif args.operation == "read-state-machine-asset":
            if not args.failure_kind or not args.failure_id:
                raise WorkflowInputError("state-machine asset read requires failure-kind and failure-id")
            result = read_state_machine_asset(state_dir=args.state_dir,
                                              failure_kind=args.failure_kind, failure_id=args.failure_id,
                                              start=args.read_start, length=args.read_length)
        elif args.operation == "propose-state-machine-patch":
            if not args.failure_kind or not args.failure_id or args.asset_edits_json is None or args.behavior_contract_json is None:
                raise WorkflowInputError("state-machine proposal requires failure, asset edits and behavior contract")
            if len(args.asset_edits_json.encode()) > 262144 or len(args.behavior_contract_json.encode()) > 8192:
                raise WorkflowInputError("state-machine proposal JSON exceeds byte limit")
            result = propose_state_machine_patch(
                state_dir=args.state_dir, failure_kind=args.failure_kind,
                failure_id=args.failure_id, asset_edits=json.loads(args.asset_edits_json),
                behavior_contract=json.loads(args.behavior_contract_json))
        elif args.operation == "validate-state-machine-patch":
            if not args.state_machine_proposal_id:
                raise WorkflowInputError("state-machine validation requires proposal ID")
            result = validate_state_machine_patch(state_dir=args.state_dir,
                                                  proposal_id=args.state_machine_proposal_id)
        elif args.operation == "compare-state-machine-candidates":
            if not args.state_machine_proposal_id or not args.state_machine_validation_id:
                raise WorkflowInputError("state-machine comparison requires proposal and validation IDs")
            result = compare_state_machine_candidates(
                state_dir=args.state_dir, proposal_id=args.state_machine_proposal_id,
                validation_id=args.state_machine_validation_id)
        else:
            if not args.result_kind or not args.result_id:
                raise WorkflowInputError("read-result requires result-kind and result-id")
            result = read_result(state_dir=args.state_dir,
                                 result_kind=args.result_kind, result_id=args.result_id)
        code = 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        result = {"status": "input_error", "error": str(exc)[:512]}
        code = 2
    print(json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
