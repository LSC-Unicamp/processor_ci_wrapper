"""Profiled public VHDL AXI4-Lite Single pending-write reset and fresh read."""

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import main
import test_p1a_simple_vhdl_single_reset as simple
import test_p4a_axi4lite_public_vhdl_core_active as lite
from test_p4a_axi4lite_generated_vhdl_core_smoke import PORTS


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    "main.py": "07c94089fb7265aa1cb9e2ddd1ca383493887eff501fbcc252b9fa11c4404c0a",
    "core/make_wrapper.py": "d9d42fc964da7a97a8d2eb7dbd3288bb53e1f7716ca8b1acddd0c26201adcf7b",
    "core/bus_defines.py": "e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5",
    "internal/axi4lite_to_wishbone.vhd": "ca5e2a21208703d514f8ac23d8475e7b977d6aa03dd6ea9fe4605c9a1db3a3e9",
    "templates/wrapper_vhdl.j2": "178b0f999f5a27f5cd9e368e87213c6046af262292f263057f92342f59a5fdf3",
    "tests/test_p1a_simple_vhdl_single_reset.py": "efcbdd990e5630f71f880c5aae0aef5b92173234f4df4d4e54ffd1fdb6de456e",
    "tests/test_p4a_axi4lite_public_vhdl_core_active.py": "39ec9adc7375ede7ab9164892b007fa47c484c87497b423bf1e6bca7746d4a2b",
}
PROFILE = "lite32-serial-okay-cancel-v1"
MARKER = "P1A_AXI4LITE_VHDL_SINGLE_RESET_PASS"


def core_text() -> str:
    header = lite.CORE.split("architecture rtl of fixture_core is", 1)[0]
    body = simple.core_text().split("architecture rtl of fixture_core is", 1)[1]
    body = body.replace("AXI_", "")
    body = body.replace('  AWID <= x"1"; ', "  ")
    body = body.replace('  ARID <= x"3"; ', "  ")
    body = body.replace('RID = x"3" and ', "")
    body = body.replace('RID = x"3" and', "")
    return header + "architecture rtl of fixture_core is" + body


BENCH = simple.BENCH.replace("P1A_SIMPLE_VHDL_SINGLE_RESET_PASS", MARKER)


def render(work: Path) -> tuple[Path, Path, Path]:
    source, config, output = (work / name for name in ("source", "config", "output"))
    source.mkdir(parents=True)
    config.mkdir()
    core = source / "fixture_core.vhd"
    text = core_text()
    core.write_text(text)
    cfg = config / "fixture.json"
    cfg.write_text(json.dumps({
        "files": [core.name],
        "top_module": "fixture_core",
        "interface": {
            "bus_type": "AXI-Lite",
            "memory_interface": "Single",
            "decoupled_write_opt_in": True,
            "axi4lite_capability_profile": PROFILE,
        },
        "connections": {name: name for name in PORTS},
    }))
    with mock.patch.object(main, "process_vhdl", return_value=(text, [], [], [str(core)])), \
         mock.patch.object(main, "simulate_to_check") as validation:
        main.build_wrapper(str(config), "fixture", 10, "unused", str(source),
                           str(output), False, False)
    validation.assert_called_once()
    return core, cfg, output / "fixture.vhd"


def test_profiled_public_vhdl_single_reset(tmp_path: Path):
    for relative, expected in PINS.items():
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected, relative
    available = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    core, cfg, wrapper = render(tmp_path / "selected")
    assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == "c903f84e7825339a064591dbb92e410e229ba1a4885b573955903d11e4eeb908"
    assert wrapper.read_text().count("DECOUPLED_WRITE_OPT_IN => true") == 1
    assert json.loads(cfg.read_text())["interface"]["axi4lite_capability_profile"] == PROFILE
    bench = tmp_path / "tb.vhd"
    bench.write_text(BENCH)
    ghdl = shutil.which("ghdl")
    assert ghdl
    calls = [
        [ghdl, "-a", "--std=08", f"--workdir={tmp_path}",
         str(ROOT / "internal/axi4lite_to_wishbone.vhd"), str(core), str(wrapper), str(bench)],
        [ghdl, "-e", "--std=08", f"--workdir={tmp_path}", "tb"],
        [ghdl, "-r", "--std=08", f"--workdir={tmp_path}", "tb",
         "--assert-level=error", "--stop-time=350ns"],
    ]
    receipt = {
        "source_pins": PINS,
        "config_sha256": hashlib.sha256(cfg.read_bytes()).hexdigest(),
        "core_sha256": hashlib.sha256(core.read_bytes()).hexdigest(),
        "wrapper_sha256": hashlib.sha256(wrapper.read_bytes()).hexdigest(),
        "bench_sha256": hashlib.sha256(bench.read_bytes()).hexdigest(),
        "calls": [],
    }
    for index, argv in enumerate(calls):
        metric = tmp_path / f"time_{index}.txt"
        run = subprocess.run(
            ["/usr/bin/time", "-f", "elapsed_s=%e peak_rss_kib=%M",
             "-o", str(metric), *argv], cwd=tmp_path, capture_output=True,
            text=True, timeout=30,
        )
        receipt["calls"].append({
            "argv": argv, "returncode": run.returncode,
            "time": metric.read_text().strip(),
            "stdout": run.stdout[-6000:], "stderr": run.stderr[-4000:],
            "scratch_bytes": sum(p.stat().st_size for p in tmp_path.rglob("*") if p.is_file()),
        })
        (tmp_path / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
        assert run.returncode == 0, receipt
    assert run.stdout.count(MARKER) == 1
    assert run.stdout.count("CORE_FRESH_READ_PASS ar=1 r=1 old_aw=1 old_w=1") == 1
    if os.environ.get("P1A_AXI4LITE_VHDL_SINGLE_RESET_RECEIPT"):
        Path(os.environ["P1A_AXI4LITE_VHDL_SINGLE_RESET_RECEIPT"]).write_text(
            json.dumps(receipt, indent=2) + "\n"
        )
