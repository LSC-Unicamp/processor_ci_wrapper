"""Model-neutral CLI for Wrapper's initial MCP workflow operations."""

from __future__ import annotations

import argparse
import json

from core.workflow.initial import (
    WorkflowInputError, detect_bus, inspect_interface, inspect_project,
    list_adapters, select_adapter,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="wrapper workflow")
    parser.add_argument("operation", choices=(
        "inspect-project", "inspect-interface", "detect-bus",
        "list-adapters", "select-adapter"))
    parser.add_argument("--state-dir", required=True)
    parser.add_argument("--config")
    parser.add_argument("--source-root")
    parser.add_argument("--stage", default="validation")
    parser.add_argument("--frontend", choices=("verilator", "ghdl"))
    parser.add_argument("--project-id")
    parser.add_argument("--interface-id")
    parser.add_argument("--detection-id")
    parser.add_argument("--adapter-id")
    args = parser.parse_args(argv)
    try:
        if args.operation == "inspect-project":
            if not args.config or not args.source_root or not args.frontend:
                raise WorkflowInputError("inspect-project requires config, source-root and frontend")
            result = inspect_project(config_path=args.config, source_root=args.source_root,
                                     state_dir=args.state_dir, stage=args.stage,
                                     frontend=args.frontend)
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
        else:
            if not args.detection_id or not args.adapter_id:
                raise WorkflowInputError("select-adapter requires detection-id and adapter-id")
            result = select_adapter(state_dir=args.state_dir, detection_id=args.detection_id,
                                    adapter_id=args.adapter_id)
        code = 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        result = {"status": "input_error", "error": str(exc)[:512]}
        code = 2
    print(json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
