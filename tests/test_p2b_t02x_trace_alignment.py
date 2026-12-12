"""Pinned pure comparison of immediate and delayed T02x fetch alignment."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
IMMEDIATE = ROOT / "tests/fixtures/t02x_immediate_accepted.vcd"
QUEUED = ROOT / "tests/fixtures/t02x_grant_queue_diagnostic.vcd"
SOURCE = Path("/home/gabcro/Code/Processor_CI/RV-Bench/cores/T02x/klessydra-t0-2th")
PATCH = Path("/home/gabcro/Code/Processor_CI/RV-Bench/overlay/_repos/T02x/patches/T02x.patch")
BASE = "verification_tb.dut.ptop.u_processor."
PATHS = {
    "data_cyc": "verification_tb.dut.data_mem_cyc",
    "data_we": "verification_tb.dut.data_mem_we",
    "data_addr": "verification_tb.dut.data_mem_addr",
    "data_out": "verification_tb.dut.data_mem_data_out",
    "data_ack": "verification_tb.dut.data_mem_ack",
    "instr_rvalid": BASE + "instr_rvalid_i",
    "data_rvalid": BASE + "data_rvalid_i",
    "pc_if": BASE + "pc_if",
    "pc_ie": BASE + "pipe.pc_ie_wire",
    "word_ie": BASE + "pipe.instr_word_ie_wire",
    "busy_ie": BASE + "pipe.busy_ie",
    "queue_ack": "verification_tb.dut.secondmemory.response_ack",
}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _rows(vcd: Path, times_ns: tuple[int, ...], names: dict[str, str]):
    lines = vcd.read_text().splitlines()
    assert re.search(r"\$timescale\s+1 fs\s+\$end", "\n".join(lines[:30]))
    scopes: list[str] = []
    declarations: dict[str, str] = {}
    start = 0
    for index, line in enumerate(lines):
        parts = line.split()
        if not parts:
            continue
        if parts[0] == "$scope":
            scopes.append(parts[2])
        elif parts[0] == "$upscope":
            scopes.pop()
        elif parts[0] == "$var":
            path = ".".join((*scopes, parts[4].split("[")[0]))
            assert path not in declarations
            declarations[path] = parts[3]
        elif parts[0] == "$enddefinitions":
            start = index + 1
            break
    assert start
    assert set(names.values()) <= set(declarations)
    wanted = {t * 1_000_000: t for t in times_ns}
    state: dict[str, str] = {}
    before = {}
    after = {}
    tick = None

    def sample():
        return {key: state.get(declarations[path], "x") for key, path in names.items()}

    for line in lines[start:]:
        if line.startswith("#"):
            if tick in wanted:
                after[wanted[tick]] = sample()
            tick = int(line[1:])
            if tick in wanted:
                before[wanted[tick]] = sample()
        elif line.startswith("b"):
            parts = line.split()
            if len(parts) == 2:
                state[parts[1]] = parts[0][1:].lower()
        elif line and line[0] in "01xXzZ":
            state[line[1:]] = line[0].lower()
    if tick in wanted:
        after[wanted[tick]] = sample()
    assert set(before) == set(after) == set(times_ns)
    return before, after


def _known(bits: str) -> int:
    assert bits and set(bits) <= set("01"), bits
    return int(bits, 2)


def test_store_word_loses_pc_association_after_delayed_response():
    assert _sha(IMMEDIATE) == "4f7f3ce5ea335a853079f0f2560d6597a4a61aa01f1609dc152978b6943e6cc0"
    assert _sha(QUEUED) == "114a33a785d942c924257b434b14293f8e830a270379dfe70ed5fc24bef1390d"
    assert _sha(SOURCE / "RTL-Processing_Pipeline.vhd") == (
        "16ed7730874a1e7d7da9ec445fd83e382e7ff39eb146053f5b0b14456271b133")
    assert _sha(PATCH) == "f10e179c5fcb6610027e3abe352b3a58a85b8ef8e9061c2d1bdee5286242c4ad"
    source = (SOURCE / "RTL-Processing_Pipeline.vhd").read_text()
    patch = PATCH.read_text()
    assert "if instr_gnt_i = '1' then\n        pc_ID" in source
    assert "+      if instr_rvalid_i = '1' then" in patch
    assert "+        instr_word_ID_lat <= instr_rdata_i;" in patch

    old_pre, old_post = _rows(IMMEDIATE, (25, 145, 155),
                              {key: path for key, path in PATHS.items()
                               if key != "queue_ack"})
    new_pre, new_post = _rows(QUEUED, (25, 55, 175, 185, 195, 205, 215), PATHS)
    assert _known(old_pre[25]["data_ack"]) == 0
    assert _known(new_pre[25]["instr_rvalid"]) == 0
    assert _known(new_post[55]["instr_rvalid"]) == 1
    assert (_known(old_post[145]["word_ie"]), _known(old_post[145]["pc_ie"])) == (
        0x02B02E23, 0x10)
    assert (_known(new_post[175]["word_ie"]), _known(new_post[175]["pc_ie"])) == (
        0x02B02E23, 0xA0)
    assert _known(old_pre[155]["data_ack"]) == 1
    assert (_known(new_pre[185]["data_cyc"]), _known(new_pre[185]["data_we"]),
            _known(new_pre[185]["data_addr"]), _known(new_pre[185]["data_out"])) == (
        1, 1, 0x3C, 5)
    assert _known(new_pre[185]["data_ack"]) == 0
    assert _known(new_post[195]["queue_ack"]) == 1
    assert _known(new_pre[205]["data_ack"]) == 1
    assert _known(new_post[205]["data_rvalid"]) == 1
    assert _known(new_post[205]["busy_ie"]) == 0
    assert _known(new_pre[215]["data_cyc"]) == 0


def test_no_data_read_request_in_bounded_queued_trace():
    pre, _ = _rows(QUEUED, tuple(range(205, 806, 10)), PATHS)
    assert not any(
        _known(row["data_cyc"]) == 1 and _known(row["data_we"]) == 0 and
        _known(row["data_addr"]) == 0x3C
        for row in pre.values()
    )
