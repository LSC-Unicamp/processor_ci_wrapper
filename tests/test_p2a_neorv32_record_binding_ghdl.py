"""Opt-in, bounded GHDL analysis of the exact generated NEORV32 record profile."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import main
from core.neorv32_record_binding import (
    CONNECTIONS, GENERIC_VALUES, MARKER, POLICY, SOURCES, preflight,
)


BENCH = Path("/home/gabcro/Code/Processor_CI/RV-Bench")
SOURCE = BENCH / "cores/neorv32"
CONFIG = Path(os.environ.get("NEORV32_KNOWN_BAD_CONFIG", BENCH / "tests/fixtures/neorv32-pre-selection-known-bad.json"))
GHDL_SHA256 = "6e1c1ea01a4bb1238e146d81d1f45432e04e4bd265a495f95abab17143fe179d"


def _scratch_bytes(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def test_pinned_generated_neorv32_record_analysis(tmp_path: Path):
    available = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    ghdl = Path(shutil.which("ghdl") or "")
    assert ghdl.is_file() and hashlib.sha256(ghdl.read_bytes()).hexdigest() == GHDL_SHA256

    config = json.loads(CONFIG.read_text())
    config["interface"][MARKER] = True
    config["generic_map"] = dict(GENERIC_VALUES)
    config["connections"] = dict(CONNECTIONS)
    config["neorv32_bridge_policy"] = POLICY
    assert preflight(config, "neorv32", SOURCE, is_vhdl=True, generated_route=True)

    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "neorv32.json").write_text(json.dumps(config))
    output = tmp_path / "generated"
    with mock.patch.object(main, "connect_interfaces", side_effect=AssertionError(
            "authored roles must bypass the model")), \
            mock.patch.object(main, "_validate_staged_wrapper") as validator:
        main.build_wrapper(
            str(config_dir), "neorv32", 10, "unused", str(SOURCE),
            str(output), False, False,
        )
    assert validator.call_count == 1
    wrapper = output / "neorv32.vhd"
    assert wrapper.is_file()

    build = tmp_path / "ghdl"
    build.mkdir()
    commands = [
        [str(ghdl), "-a", "--std=08", "--work=neorv32",
         *(str(SOURCE / relative) for relative, _ in SOURCES)],
        [str(ghdl), "-a", "--std=08", "-P.", str(wrapper)],
    ]
    record = {
        "wrapper_sha256": hashlib.sha256(wrapper.read_bytes()).hexdigest(),
        "source_count": len(SOURCES),
        "ghdl_sha256": GHDL_SHA256,
        "calls": [],
    }
    for index, argv in enumerate(commands):
        metric = build / f"time_{index}.txt"
        result = subprocess.run(
            ["/usr/bin/time", "-f", "elapsed_s=%e peak_rss_kib=%M",
             "-o", str(metric), *argv],
            cwd=build, text=True, capture_output=True, timeout=120,
        )
        (build / f"stdout_{index}.txt").write_text(result.stdout)
        (build / f"stderr_{index}.txt").write_text(result.stderr)
        record["calls"].append({
            "argv": argv, "returncode": result.returncode,
            "time": metric.read_text().strip(),
            "stdout": result.stdout[-2000:], "stderr": result.stderr[-2000:],
            "scratch_bytes": _scratch_bytes(build),
        })
        (tmp_path / "checkpoint.json").write_text(json.dumps(record, indent=2))
        assert result.returncode == 0, (
            f"GHDL call {index} failed; saved raw evidence at {tmp_path}: "
            f"{result.stderr[-700:]}"
        )
