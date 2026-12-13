"""Bounded generated VHDL Dual simple AXI4 partial-write arbitration probe."""

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import main
import test_p4a_simple_vhdl_dual_public_accepted as prior


ROOT = Path(__file__).resolve().parents[1]
PROFILE = "simple32-id4-onebeat-okay-v1"
SOURCE_PINS = dict(prior.PINS)
SOURCE_PINS["tests/test_p4a_simple_vhdl_dual_public_accepted.py"] = (
    "2f5a7d813c4b1118db37d2121bd005217d78ca14e34dc8239cea79d5b735d190"
)


def _pinned() -> None:
    for relative, expected in SOURCE_PINS.items():
        actual = hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()
        assert actual == expected, (relative, actual)


def _core() -> str:
    source = prior._core()
    old = "AXI_ARVALID <= '1' when state = send_ar else '0';"
    new = ("AXI_ARVALID <= '1' when state = delay_w or state = send_w or "
           "state = wait_b or state = hold_b or state = take_b or "
           "state = send_ar else '0';")
    assert source.count(old) == 1
    source = source.replace(old, new)
    assert source.count("if delay_count = 3 then state <= send_w;") == 1
    source = source.replace("if delay_count = 3 then state <= send_w;",
                            "if delay_count = 10 then state <= send_w;")
    assert source.count("when delay_w =>\n          if delay_count") == 1
    source = source.replace("when delay_w =>\n          if delay_count",
                            "when delay_w =>\n"
                            "          assert AXI_ARVALID = '1' and AXI_ARREADY = '0'\n"
                            "            report \"CORE AR accepted before W\" severity failure;\n"
                            "          if delay_count",
                            1)
    assert source.count("when send_w =>\n          if AXI_WREADY") == 1
    source = source.replace("when send_w =>\n          if AXI_WREADY = '1' then",
                            "when send_w =>\n          if AXI_WREADY = '1' then\n"
                            "            report \"CORE_W_ACCEPTED\" severity note;", 1)
    source = source.replace("if AXI_ARVALID = '1' and AXI_ARREADY = '1' then",
                            "if AXI_ARVALID = '1' and AXI_ARREADY = '1' then\n"
                            "        report \"CORE_AR_ACCEPTED\" severity note;", 1)
    source = source.replace("when hold_b =>\n          assert AXI_BVALID",
                            "when hold_b =>\n          report \"CORE_B_HELD\" severity note;\n"
                            "          assert AXI_BVALID", 1)
    source = source.replace("when hold_r =>\n          assert AXI_RVALID",
                            "when hold_r =>\n          report \"CORE_R_HELD\" severity note;\n"
                            "          assert AXI_RVALID", 1)
    source = source.replace("when hold_r =>\n          assert DATA_AXI_RVALID",
                            "when hold_r =>\n          report \"DATA_R_HELD\" severity note;\n"
                            "          assert DATA_AXI_RVALID", 1)
    source = source.replace("when hold_b =>\n          assert DATA_AXI_BVALID",
                            "when hold_b =>\n          report \"DATA_B_HELD\" severity note;\n"
                            "          assert DATA_AXI_BVALID", 1)
    return source


def _bench() -> str:
    source = prior._bench()
    # Both sinks are independent. The CORE sink records its first request;
    # the Processor records W acceptance. Their ordered simulator reports
    # are compared after the run, without relying on adapter state names.
    needle = "if seen = 0 then\n          assert now >= 65 ns"
    assert source.count(needle) == 1
    source = source.replace(needle,
                            "if seen = 0 then\n"
                            "          report \"CORE_WB_WRITE_FIRST\" severity note;\n"
                            "          assert now >= 65 ns", 1)
    needle = "if seen = 0 then\n          assert data_mem_we = '0'"
    assert source.count(needle) == 1
    source = source.replace(needle,
                            "if seen = 0 then\n"
                            "          report \"DATA_WB_READ_FIRST\" severity note;\n"
                            "          assert data_mem_we = '0'", 1)
    source = source.replace("wait for 390 ns;", "wait for 490 ns;")
    source = source.replace("PUBLIC_VHDL_DUAL_AXI_ACCEPTED_PASS core=2/2 data=2/2",
                            "DUAL_PARTIAL_WRITE_ARBITRATION_PASS core=2/2 data=2/2")
    return source


def _render(root: Path) -> tuple[Path, Path, Path]:
    source_dir, config_dir, output_dir = (root / x for x in ("source", "config", "output"))
    source_dir.mkdir(parents=True)
    config_dir.mkdir()
    core = source_dir / "fixture_core.vhd"
    body = _core()
    core.write_text(body)
    config = config_dir / "fixture.json"
    config.write_text(json.dumps({
        "files": [core.name, str(prior.ADAPTER)], "top_module": "fixture_core",
        "interface": {"bus_type": "AXI", "memory_interface": "Dual",
                      "accepted_handshake_opt_in": True,
                      "axi4_capability_profile": PROFILE},
        "connections": {prefix + "AXI_" + name: prefix + "AXI_" + name
                        for prefix in ("", "DATA_") for name in prior.CHANNELS},
    }))
    with mock.patch.object(main, "process_vhdl", return_value=(
            body, [], [], [str(core), str(prior.ADAPTER)])), \
         mock.patch.object(main, "simulate_to_check") as validator:
        main.build_wrapper(str(config_dir), "fixture", 10, "unused", str(source_dir),
                           str(output_dir), False, False)
    validator.assert_called_once()
    return output_dir / "fixture.vhd", core, config


def _check_log(output: str) -> dict:
    expected_once = ("CORE_W_ACCEPTED", "CORE_WB_WRITE_FIRST",
                     "CORE_AR_ACCEPTED", "DATA_WB_READ_FIRST",
                     "PROCESSOR_AXI_DONE aw=1 w=1 b=1 ar=1 r=1",
                     "PROCESSOR_DATA_DONE aw=1 w=1 b=1 ar=1 r=1",
                     "DUAL_PARTIAL_WRITE_ARBITRATION_PASS core=2/2 data=2/2")
    for marker in expected_once:
        assert output.count(marker) == 1, (marker, output)
    assert output.index("DATA_WB_READ_FIRST") < output.index("CORE_W_ACCEPTED")
    assert output.index("CORE_W_ACCEPTED") < output.index("CORE_WB_WRITE_FIRST")
    assert output.index("CORE_WB_WRITE_FIRST") < output.index("CORE_AR_ACCEPTED")
    held = {marker: output.count(marker) for marker in
            ("CORE_B_HELD", "CORE_R_HELD", "DATA_R_HELD", "DATA_B_HELD")}
    assert held == {marker: 3 for marker in held}, held
    return {"ordered_events": ["DATA_WB_READ_FIRST", "CORE_W_ACCEPTED",
                               "CORE_WB_WRITE_FIRST", "CORE_AR_ACCEPTED"],
            "held_cycles": held,
            "core_axi": {"aw": 1, "w": 1, "b": 1, "ar": 1, "r": 1},
            "data_axi": {"aw": 1, "w": 1, "b": 1, "ar": 1, "r": 1},
            "core_wb": {"requests": 2, "acks": 2},
            "data_wb": {"requests": 2, "acks": 2}}


def test_source_only_partial_write_window() -> None:
    _pinned()
    core = _core()
    assert "state = delay_w or state = send_w" in core
    assert "CORE AR accepted before W" in core
    assert "if delay_count = 10 then state <= send_w" in core
    assert _bench().count("DUAL_PARTIAL_WRITE_ARBITRATION_PASS") == 1


def test_generated_dual_partial_write_arbitration(tmp_path: Path) -> None:
    _pinned()
    memory = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert memory and int(memory.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    ghdl = shutil.which("ghdl")
    assert ghdl
    wrapper, core, config = _render(tmp_path / "generated")
    text = wrapper.read_text()
    assert text.count("ACCEPTED_HANDSHAKE_OPT_IN => true") == 2
    bench = tmp_path / "tb.vhd"
    bench.write_text(_bench())
    commands = (
        [ghdl, "-a", "--std=08", str(prior.ADAPTER), str(core), str(wrapper), str(bench)],
        [ghdl, "-e", "--std=08", "tb"],
        [ghdl, "-r", "--std=08", "tb", "--assert-level=error", "--stop-time=510ns"],
    )
    record = {"source_pins": SOURCE_PINS, "profile": PROFILE,
              "config_sha256": hashlib.sha256(config.read_bytes()).hexdigest(),
              "core_sha256": hashlib.sha256(core.read_bytes()).hexdigest(),
              "wrapper_sha256": hashlib.sha256(wrapper.read_bytes()).hexdigest(),
              "bench_sha256": hashlib.sha256(bench.read_bytes()).hexdigest(),
              "stages": []}
    for command in commands:
        metric = tmp_path / f"time_{len(record['stages'])}.txt"
        result = subprocess.run(["/usr/bin/time", "-f", "elapsed_s=%e peak_rss_kib=%M",
                                 "-o", str(metric), *command], cwd=tmp_path,
                                capture_output=True, text=True, timeout=90)
        record["stages"].append({"argv": command, "returncode": result.returncode,
                                 "time": metric.read_text().strip() if metric.exists() else "",
                                 "stdout": result.stdout, "stderr": result.stderr})
        record["scratch_bytes"] = sum(p.stat().st_size for p in tmp_path.rglob("*")
                                      if p.is_file())
        (tmp_path / "receipt.json").write_text(json.dumps(record, indent=2) + "\n")
        assert result.returncode == 0, record
    record["measurements"] = _check_log(record["stages"][-1]["stdout"])
    record["first_mismatch"] = None
    (tmp_path / "receipt.json").write_text(json.dumps(record, indent=2) + "\n")
    if os.environ.get("P4A_ARBITRATION_RECEIPT"):
        Path(os.environ["P4A_ARBITRATION_RECEIPT"]).write_text(
            json.dumps(record, indent=2) + "\n")
    _pinned()
