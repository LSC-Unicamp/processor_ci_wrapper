"""Run archived evidence tests only with their exact captured inputs.

The manifest names individual historical checks. Current-route tests have no
entry and continue to run. Saved receipts and their source pins stay intact.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
ROOTS = {
    "wrapper": ROOT,
    "processor_ci": Path("/home/gabcro/Code/Processor_CI"),
}
MANIFEST = Path(__file__).parent / "fixtures/archived_evidence_pins.json"
SHA256 = re.compile(r"[0-9a-f]{64}\Z")


def _load_cases() -> dict:
    document = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if document.get("schema") != "wrapper-archived-evidence-pins/v1":
        raise ValueError("archived evidence manifest schema changed")
    cases = document.get("cases")
    if not isinstance(cases, dict):
        raise ValueError("archived evidence cases must be an object")
    for nodeid, case in cases.items():
        if not isinstance(nodeid, str) or not nodeid.startswith("tests/test_"):
            raise ValueError(f"invalid archived evidence node ID: {nodeid!r}")
        if not isinstance(case, dict) or not isinstance(case.get("pins"), list) or not case["pins"]:
            raise ValueError(f"archived evidence case has no pins: {nodeid}")
        for pin in case["pins"]:
            if not isinstance(pin, dict) or pin.get("root") not in ROOTS:
                raise ValueError(f"invalid archived evidence root: {nodeid}")
            relative = Path(pin.get("path", ""))
            if not relative.parts or relative.is_absolute() or ".." in relative.parts:
                raise ValueError(f"invalid archived evidence path: {nodeid}")
            keys = set(pin) - {"root", "path"}
            if keys not in ({"sha256"}, {"git_head"}):
                raise ValueError(f"invalid archived evidence pin type: {nodeid}")
            expected = pin[next(iter(keys))]
            pattern = SHA256 if keys == {"sha256"} else re.compile(r"[0-9a-f]{40}\Z")
            if not isinstance(expected, str) or not pattern.fullmatch(expected):
                raise ValueError(f"invalid archived evidence digest: {nodeid}")
    return cases


def _observed(pin: dict) -> str:
    path = ROOTS[pin["root"]] / pin["path"]
    if "sha256" in pin:
        return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "missing"
    if not path.is_dir():
        return "missing"
    result = subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"],
                            capture_output=True, text=True, check=False, timeout=10)
    return result.stdout.strip() if result.returncode == 0 else "unavailable"


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    cases = _load_cases()
    observed: dict[tuple[str, str, str], str] = {}
    for item in items:
        case = cases.get(item.nodeid)
        if case is None:
            continue
        for pin in case["pins"]:
            kind = "sha256" if "sha256" in pin else "git_head"
            key = (pin["root"], pin["path"], kind)
            if key not in observed:
                observed[key] = _observed(pin)
            current = observed[key]
            expected = pin[kind]
            if current != expected:
                item.add_marker(pytest.mark.skip(
                    reason=f"archived evidence pin drift: {pin['root']}/{pin['path']} "
                           f"expected {expected[:12]}, observed {current[:12]}"))
                break
