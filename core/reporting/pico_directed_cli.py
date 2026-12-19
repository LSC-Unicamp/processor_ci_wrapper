"""One explicit producer/consumer command for the pinned Pico directed job."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess

from core.reporting.integration import IntegrationReportError
from core.reporting.pico_directed import (
    publish_pico_directed, verify_pico_directed_reference,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="wrapper pico directed integration")
    sub = parser.add_subparsers(dest="operation", required=True)
    publish = sub.add_parser("publish")
    publish.add_argument("--config", required=True, type=Path)
    publish.add_argument("--source-root", required=True, type=Path)
    publish.add_argument("--wrapper-root", required=True, type=Path)
    publish.add_argument("--output-dir", required=True, type=Path)
    publish.add_argument("--validation-root", required=True, type=Path)
    verify = sub.add_parser("verify")
    verify.add_argument("--reference", required=True, type=Path)
    verify.add_argument("--config", required=True, type=Path)
    verify.add_argument("--source-root", required=True, type=Path)
    verify.add_argument("--wrapper-root", required=True, type=Path)
    verify.add_argument("--consumer", choices=("perf",), required=True)
    args = parser.parse_args(argv)
    try:
        if args.operation == "publish":
            report, reference = publish_pico_directed(
                config_path=args.config, source_root=args.source_root,
                wrapper_root=args.wrapper_root, output_dir=args.output_dir,
                validation_root=args.validation_root)
            result = {"status": "published", "report": str(report),
                      "reference": str(reference)}
        else:
            identity = verify_pico_directed_reference(
                reference_path=args.reference, config_path=args.config,
                source_root=args.source_root, wrapper_root=args.wrapper_root,
                consumer=args.consumer)
            result = {"status": "verified", "identity": identity}
        code = 0
    except (IntegrationReportError, OSError, RuntimeError, ValueError,
            KeyError, TypeError, subprocess.CalledProcessError) as exc:
        result = {"status": "input_error", "error": str(exc)[:512]}
        code = 2
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
