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
import cv32e40s_act_breadth as act
from scripts.qualification.oracles.act_t02_fetch_oracle import verify_fetch_retire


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
