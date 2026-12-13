"""Saved ACT configured-base fetch/retire oracle for frozen P1-C T02."""

from __future__ import annotations

import gzip
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import p1c_cv32e40s_act_breadth as act


def verify_fetch_retire(stdout: str, image: bytes) -> tuple[int, int]:
    """Require each non-trap retirement to match image and an earlier CORE ACK."""
    words = [int(line, 16) for line in image.splitlines()]
    if not words:
        raise ValueError("empty instruction image")
    fetched: dict[int, int] = {}
    fetch_count = retire_count = 0
    for line in stdout.splitlines():
        if line.startswith("CORE_EDGE:"):
            fields = line[10:].split(",")
            if len(fields) != 6:
                raise ValueError("malformed CORE response")
            _, write, addr, mask, _, data = fields
            address, value = int(addr, 16), int(data, 16)
            if (int(write) != 0 or int(mask, 16) != 15 or address % 4
                    or address // 4 >= len(words) or words[address // 4] != value):
                raise ValueError("CORE response disagrees with selected image")
            fetched[address] = value
            fetch_count += 1
        elif line.startswith("RETIRE:"):
            fields = line[7:].split(",")
            if len(fields) != 7:
                raise ValueError("malformed retirement")
            _, pc, insn, trap, *_ = fields
            if int(trap):
                continue
            address, value = int(pc, 16), int(insn, 16)
            if (address % 4 or address // 4 >= len(words)
                    or words[address // 4] != value or fetched.get(address) != value):
                raise ValueError("retirement lacks matching prior image-backed CORE ACK")
            retire_count += 1
    if not fetch_count or not retire_count:
        raise ValueError("missing fetch or non-trap retirement")
    return fetch_count, retire_count


@pytest.mark.parametrize("name", ["I-sw-00", "I-beq-00", "I-jal-00"])
def test_saved_configured_base(name: str):
    _, cases, *_ = act.preflight(Path("/tmp/rv-bench-p1c-act-breadth"))
    report_path = ROOT / "docs" / f"p1c-act-{name}-corrected-map-2026-12-13.json.gz"
    raw_path = ROOT / "docs" / f"p1c-act-{name}-corrected-map-2026-12-13.json.stdout.gz"
    report = json.loads(gzip.decompress(report_path.read_bytes()))
    raw = gzip.decompress(raw_path.read_bytes()).decode()
    assert hashlib.sha256(raw.encode()).hexdigest() == report["stdout_sha256"]
    assert report["image_sha256"] == cases[name]["image_sha256"]
    assert report["status"] == "captured_completion" and report["terminal_bus"]["tohost_value"] == "0x00000001"
    fetches, retired = verify_fetch_retire(raw, cases[name]["image"])
    assert fetches == len(report["response_edges"]["core"])
    assert retired == sum(not row["trap"] for row in report["retired"])
    first_fetch = report["response_edges"]["core"][0]
    assert first_fetch["address"] == 0 and first_fetch["rdata"] == int(cases[name]["image"].splitlines()[0], 16)


def test_mutated_fetch_or_retirement_fails_closed():
    _, cases, *_ = act.preflight(Path("/tmp/rv-bench-p1c-act-breadth"))
    name = "I-sw-00"
    raw = gzip.decompress((ROOT / "docs" / f"p1c-act-{name}-corrected-map-2026-12-13.json.stdout.gz").read_bytes()).decode()
    assert verify_fetch_retire(raw, cases[name]["image"])[1] > 100
    for changed in (raw.replace("CORE_EDGE:9,0,00000000,f,00000000,0003b097", "", 1),
                    raw.replace("CORE_EDGE:9,0,00000000,f,00000000,0003b097",
                                "CORE_EDGE:9,0,00000000,f,00000000,00000013", 1),
                    raw.replace("RETIRE:2,00000000,0003b097", "RETIRE:2,00000000,00000013", 1)):
        assert changed != raw
        with pytest.raises(ValueError):
            verify_fetch_retire(changed, cases[name]["image"])
