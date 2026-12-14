"""Replay the selected public T02x bundled-sink CLI receipt and VCD."""

from __future__ import annotations

import gzip
import hashlib
import json
import subprocess
from pathlib import Path

from core import hdl_process


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
RECEIPT = FIXTURES / "t02x_sink_cli_receipt.json"
TOP = FIXTURES / "t02x_sink_cli_verification_top.vhd"
TRACE = FIXTURES / "t02x_sink_cli.vcd.gz"
WRAPPER = FIXTURES / "t02x_sink_cli_selected_wrapper.vhd.gz"
RECEIPT_SHA = "e38577e9b0a1f0600dc0345777f2f6bbd4fe837af7973da298707462357ca8cf"
TOP_SHA = "54285d05f4945e118fcd4c069d96edbbc783bb38c48c54f26342f15ffab3b3a7"
TRACE_SHA = "4f28b9ee03cb6bb77f32afa53bf4d0ad2c336670e3442031672ea731fb1d4e58"
RAW_VCD_SHA = "e7a4aa419ff3c6adc447b5a8bb7726555e40c68043350441a9844b6353a4f379"
WRAPPER_GZIP_SHA = "dc458ba2c3637f3469c3fcfb9557bb7fd620fd622dc55beccbdab88a9528fdd7"
WRAPPER_SHA = "1928fdbc6000c1b26b7be9d1b4ff4f544416bac354064c799d6e983c29bda894"
ARCHIVED_SOURCE_COMMIT = "caea461508d311de51015df3ac44439878065525"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _archived_sha(relative: str) -> str:
    data = subprocess.check_output(
        ["git", "show", f"{ARCHIVED_SOURCE_COMMIT}:{relative}"], cwd=ROOT)
    return hashlib.sha256(data).hexdigest()


def _first_ack_edges(vcd: str) -> dict[str, dict[str, object]]:
    ids: dict[str, str] = {}
    scopes: list[str] = []
    in_header = True
    values: dict[str, str] = {}
    previous: dict[str, str] = {}
    first: dict[str, dict[str, object]] = {}
    time_fs: int | None = None

    def observe() -> None:
        if time_fs is None:
            return
        for kind, names in {
            "core": ("core_ack", "core_cyc", "core_stb", "core_addr[31:0]", "core_data_in[31:0]", "core_we"),
            "data": ("data_mem_ack", "data_mem_cyc", "data_mem_stb", "data_mem_addr[31:0]", "data_mem_data_in[31:0]", "data_mem_we"),
        }.items():
            if kind in first:
                continue
            ack, cyc, stb, addr, data, we = (ids[name] for name in names)
            if values.get(ack) == "1" and previous.get(ack) != "1":
                first[kind] = {
                    "time_fs": time_fs,
                    "cyc": values.get(cyc), "stb": values.get(stb),
                    "addr": int(values[addr], 2), "data": int(values[data], 2),
                    "we": values.get(we),
                }
        previous.update(values)

    for line in vcd.splitlines() + ["#999999999999"]:
        if in_header:
            if line.startswith("$scope "):
                scopes.append(line.split()[2])
            elif line.startswith("$upscope "):
                scopes.pop()
            elif line.startswith("$var ") and scopes == ["verification_tb", "dut"]:
                parts = line.split()
                ids[parts[4]] = parts[3]
            elif line == "$enddefinitions $end":
                in_header = False
            continue
        if line.startswith("#"):
            observe()
            time_fs = int(line[1:])
        elif line.startswith("b"):
            bits, identifier = line[1:].split()
            values[identifier] = bits
        elif line and line[0] in "01xXzZ" and not line.startswith("$"):
            values[line[1:]] = line[0]
    return first


def test_saved_public_job_receipt_and_first_ack_edges():
    assert _sha(RECEIPT) == RECEIPT_SHA
    assert _sha(TOP) == TOP_SHA
    assert _sha(TRACE) == TRACE_SHA
    assert _sha(WRAPPER) == WRAPPER_GZIP_SHA
    assert hashlib.sha256(gzip.decompress(WRAPPER.read_bytes())).hexdigest() == WRAPPER_SHA
    receipt = json.loads(RECEIPT.read_text())
    assert receipt["memory_sha256"] == _archived_sha("internal/memory.vhd")
    assert receipt["top_template_sha256"] == _archived_sha("internal/verification_top.vhd")
    assert receipt["rendered_top_sha256"] == TOP_SHA
    assert receipt["scope"] == "selected T02x bundled VHDL verification memory only"
    assert receipt["compile_argv"].count(receipt["compiled_memory_path"]) == 1
    assert receipt["compile_argv"].count("/tmp/wrapper-t02x-sink-cli-run/build/verification_top.vhd") == 1
    assert TOP.read_text().count("MainMemory : entity work.Memory") == 1
    assert TOP.read_text().count("SecondMemory : entity work.Memory") == 1
    assert "ack_o  => core_ack" in TOP.read_text()
    assert "ack_o  => data_mem_ack" in TOP.read_text()
    raw = gzip.decompress(TRACE.read_bytes())
    assert hashlib.sha256(raw).hexdigest() == RAW_VCD_SHA
    assert _first_ack_edges(raw.decode()) == {
        "core": {"time_fs": 25_000_000, "cyc": "1", "stb": "1",
                 "addr": 0, "data": 0x00500593, "we": "0"},
        "data": {"time_fs": 385_000_000, "cyc": "1", "stb": "1",
                 "addr": 0x3C, "data": 0, "we": "1"},
    }


def test_omitted_contract_keeps_original_memory_argv(tmp_path, monkeypatch):
    wrapper = tmp_path / "T02x.vhd"
    wrapper.write_text("-- pure argv control\n")
    image = tmp_path / "memory.hex"
    image.write_text("00000000\n")
    calls = []

    def capture(argv, cwd, env=None, timeout=None):
        calls.append(list(argv))
        return subprocess.CompletedProcess(argv, 0, "Expected output reached\n", "")

    monkeypatch.setattr(hdl_process, "_run_capture", capture)
    result = hdl_process.validate_wrapper_simulation(
        "T02x", [], [], wrapper_path=wrapper, second_memory=True, is_vhdl=True,
        build_dir=tmp_path / "build", memory_file=image, data_memory_file=image,
        vhdl_standard="08",
    )
    assert result["status"] == "pass"
    assert "bundled_sink_receipt" not in result
    assert len(calls) == 3
    assert calls[0] == [
        "ghdl", "-i", "--std=08", "--work=work",
        f"--workdir={tmp_path / 'build'}", f"-P{tmp_path / 'build'}",
        str(wrapper), str(ROOT / "internal/memory.vhd"),
        str(tmp_path / "build/verification_top.vhd"),
        str(tmp_path / "build/verification_tb.vhd"),
    ]
