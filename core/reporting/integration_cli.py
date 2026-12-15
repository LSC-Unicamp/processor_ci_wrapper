"""Opt-in Wrapper Phase 5 report publication and consumer verification."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict

from core.reporting.integration import (
    IntegrationReportError, publish_saved_validation, verify_reference,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="wrapper integration report")
    commands = parser.add_subparsers(dest="operation", required=True)
    publish = commands.add_parser("publish")
    publish.add_argument("--receipt", required=True)
    publish.add_argument("--source-root", required=True)
    publish.add_argument("--wrapper-root", required=True)
    publish.add_argument("--config-root")
    publish.add_argument("--output-dir", required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("--reference", required=True)
    verify.add_argument("--source-root", required=True)
    verify.add_argument("--wrapper-root", required=True)
    verify.add_argument("--config-root")
    verify.add_argument("--consumer", choices=("ntv", "inspector", "tests"), required=True)
    verify.add_argument("--expected-job-digest", required=True)
    verify.add_argument("--expected-config-sha256", required=True)
    verify.add_argument("--expected-source-revision", required=True)
    verify.add_argument("--expected-wrapper-sha256", required=True)
    args = parser.parse_args(argv)
    try:
        if args.operation == "publish":
            report, reference = publish_saved_validation(
                receipt_path=args.receipt, source_root=args.source_root,
                wrapper_root=args.wrapper_root, output_dir=args.output_dir,
                config_root=args.config_root)
            result = {"status": "published", "report": str(report),
                      "reference": str(reference)}
        else:
            identity = verify_reference(
                reference_path=args.reference, source_root=args.source_root,
                wrapper_root=args.wrapper_root, consumer=args.consumer,
                expected_job_digest=args.expected_job_digest,
                expected_config_sha256=args.expected_config_sha256,
                expected_source_revision=args.expected_source_revision,
                expected_wrapper_sha256=args.expected_wrapper_sha256,
                config_root=args.config_root)
            result = {"status": "verified", "identity": asdict(identity)}
        code = 0
    except (IntegrationReportError, OSError, KeyError, TypeError, ValueError) as exc:
        result = {"status": "input_error", "error": str(exc)[:512]}
        code = 2
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
