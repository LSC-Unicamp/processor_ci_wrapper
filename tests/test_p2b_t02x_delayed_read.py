"""One pinned T02x run against delayed instruction and data read responses."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from unittest import mock

import main
from core import hdl_process
from test_p2b_t02x_first_transactions import (IMAGE_SHA, PATCH, PATCH_SHA, ROOT,
                                              SAVED, SOURCE, WRAPPER_SHA,
                                              old_wrapper_copy,
                                              sha, selected_pre_edge_values)
from test_p2b_t02x_response_consumption import selected_post_edge_values


SELECTED = ROOT / "tests/fixtures/t02x_selected_readonly.json"
HISTORICAL_PUBLIC_WRAPPER_SHA = "83102974c8be33de526bf3c175f4da77b667f91f090abe800608a5477a81594c"
CURRENT_PUBLIC_WRAPPER_SHA = "1928fdbc6000c1b26b7be9d1b4ff4f544416bac354064c799d6e983c29bda894"
SELECTED_SHA = "e553717e240871382696d97e238b4c92c549c46e6f04761e55da8a93cd8de843"
MEMORY_SHA = "a476936d633c9620468a414ad440c6e051dfb06aa87578e05e0bc150d60e783d"
TOP_SHA = "08b9ce18ae6b655025c697bc263d382780922b09eedf0f19726d4e0f2fec52dc"
TB_SHA = "953414c1de566c3873326f3dceb982aa7e717907d4f8be9343bfdff89140d4b5"
INSTR = "verification_tb.dut.ptop.u_processor.instr_rvalid_i"
INSTR_DATA = "verification_tb.dut.ptop.u_processor.instr_rdata_i"
DATA = "verification_tb.dut.ptop.u_processor.data_rvalid_i"
DATA_WORD = "verification_tb.dut.ptop.u_processor.data_rdata_i"
PC = "verification_tb.dut.ptop.u_processor.pc_if"


def _first_failure(before: dict[int, dict[str, str]],
                   after: dict[int, dict[str, str]]) -> str | None:
    def bit(row: dict[str, str], name: str) -> int | None:
        raw = row[name]
        return int(raw, 2) if raw and set(raw) <= set("01") else None

    times = sorted(before)
    first_fetch = next((t for t in times if bit(before[t], "verification_tb.dut.core_cyc") == 1
                        and bit(before[t], "verification_tb.dut.core_stb") == 1
                        and bit(before[t], "verification_tb.dut.core_addr") == 0), None)
    if first_fetch is None:
        return "no first instruction request at address 0"
    fetch_ack = next((t for t in times if t >= first_fetch and
                      bit(before[t], "verification_tb.dut.core_ack") == 1 and
                      bit(before[t], "verification_tb.dut.core_addr") == 0), None)
    if fetch_ack is None:
        return "no delayed first instruction ACK at address 0"
    if fetch_ack <= first_fetch:
        return f"instruction ACK was not delayed: request={first_fetch}, ACK={fetch_ack}"
    fetched = next((t for t in times if t >= fetch_ack and bit(after[t], INSTR) == 1 and
                    bit(after[t], INSTR_DATA) == 0x00500593), None)
    if fetched is None:
        return f"core did not receive first delayed instruction word after {fetch_ack} ns"
    write = next((t for t in times if bit(before[t], "verification_tb.dut.data_mem_ack") == 1
                  and bit(before[t], "verification_tb.dut.data_mem_we") == 1
                  and bit(before[t], "verification_tb.dut.data_mem_addr") == 0x3C
                  and bit(before[t], "verification_tb.dut.data_mem_data_out") == 5), None)
    if write is None:
        return "first data store to address 0x3c did not complete"
    read_request = next((t for t in times if t > write and
                         bit(before[t], "verification_tb.dut.data_mem_cyc") == 1 and
                         bit(before[t], "verification_tb.dut.data_mem_stb") == 1 and
                         bit(before[t], "verification_tb.dut.data_mem_we") == 0 and
                         bit(before[t], "verification_tb.dut.data_mem_addr") == 0x3C), None)
    if read_request is None:
        return "data read request for address 0x3c was not observed"
    read_ack = next((t for t in times if t >= read_request and
                     bit(before[t], "verification_tb.dut.data_mem_ack") == 1 and
                     bit(before[t], "verification_tb.dut.data_mem_we") == 0 and
                     bit(before[t], "verification_tb.dut.data_mem_addr") == 0x3C), None)
    if read_ack is None:
        return "delayed data read ACK at address 0x3c was not observed"
    if read_ack <= read_request:
        return f"data read ACK was not delayed: request={read_request}, ACK={read_ack}"
    received = next((t for t in times if t >= read_ack and bit(after[t], DATA) == 1 and
                     bit(after[t], DATA_WORD) == 5), None)
    if received is None:
        return f"core did not receive delayed data read word after {read_ack} ns"
    final = next((t for t in times if t > received and
                  bit(before[t], "verification_tb.dut.data_mem_ack") == 1 and
                  bit(before[t], "verification_tb.dut.data_mem_we") == 1 and
                  bit(before[t], "verification_tb.dut.data_mem_addr") == 0x40 and
                  bit(before[t], "verification_tb.dut.data_mem_data_out") == 5), None)
    if final is None:
        return "loaded value was not observed in the final store at address 0x40"
    if not any(bit(after[t], PC) is not None and bit(after[t], PC) >= 4
               for t in times if t >= fetched):
        return "PC did not progress after delayed instruction response"
    return None


def _prepare_harness(harness: Path) -> Path:
    assert sha(ROOT / "internal/memory.vhd") == MEMORY_SHA
    assert sha(ROOT / "internal/verification_top.vhd") == TOP_SHA
    assert sha(ROOT / "internal/verification_tb.vhd") == TB_SHA
    shutil.copytree(ROOT / "internal", harness)
    memory = harness / "memory.vhd"
    text = memory.read_text()
    assert text.count("MEMORY_SIZE : natural := 4096") == 1
    text = text.replace("MEMORY_SIZE : natural := 4096",
                        "MEMORY_SIZE : natural := 4096;\n    READ_DELAY_CYCLES : natural := 0", 1)
    marker = "  signal memory : memory_array_t := init_memory;\n\nbegin"
    assert text.count(marker) == 1
    text = text.replace(marker, """  signal memory : memory_array_t := init_memory;
  signal read_age : natural range 0 to READ_DELAY_CYCLES := 0;
  signal read_active : std_logic := '0';
  signal read_acked : std_logic := '0';
  signal read_addr : std_logic_vector(31 downto 0) := (others => '0');

begin
  process(clk)
  begin
    if rising_edge(clk) then
      if cyc_i = '1' and stb_i = '1' and we_i = '0' then
        if read_active = '1' and read_addr = addr_i then
          if read_age < READ_DELAY_CYCLES then
            read_age <= read_age + 1;
          elsif read_acked = '0' then
            read_acked <= '1';
          end if;
        else
          read_age <= 0;
          read_acked <= '0';
        end if;
        read_addr <= addr_i;
        read_active <= '1';
      else
        read_age <= 0;
        read_active <= '0';
        read_acked <= '0';
      end if;
    end if;
  end process;""", 1)
    assert text.count("ack_o <= cyc_i and stb_i;") == 1
    text = text.replace("ack_o <= cyc_i and stb_i;",
                        "ack_o <= cyc_i and stb_i when we_i = '1' or "
                        "(read_active = '1' and read_addr = addr_i and "
                        "read_age = READ_DELAY_CYCLES and read_acked = '0') else '0';", 1)
    assert text.count("when (cyc_i = '1' and stb_i = '1' and we_i = '0')") == 1
    text = text.replace("when (cyc_i = '1' and stb_i = '1' and we_i = '0')",
                        "when (cyc_i = '1' and stb_i = '1' and we_i = '0' and "
                        "read_active = '1' and read_addr = addr_i and "
                        "read_age = READ_DELAY_CYCLES and read_acked = '0')", 1)
    memory.write_text(text)
    top = harness / "verification_top.vhd"
    top_text = top.read_text()
    assert top_text.count("MEMORY_SIZE => 4096") == 2
    top_text = top_text.replace("MEMORY_SIZE => 4096",
                                "MEMORY_SIZE => 4096,\n      READ_DELAY_CYCLES => 2", 1)
    second = top_text.rfind("MEMORY_SIZE => 4096")
    top_text = (top_text[:second] +
                top_text[second:].replace("MEMORY_SIZE => 4096",
                                          "MEMORY_SIZE => 4096,\n      READ_DELAY_CYCLES => 3", 1))
    main_at = top_text.index("MainMemory : entity work.Memory")
    second_at = top_text.index("SecondMemory : entity work.Memory")
    assert "READ_DELAY_CYCLES => 2" in top_text[main_at:second_at]
    assert "READ_DELAY_CYCLES => 3" in top_text[second_at:]
    top.write_text(top_text)
    tb = harness / "verification_tb.vhd"
    tb_text = tb.read_text()
    assert tb_text.count('x"0000003C"') == 1
    tb_text = tb_text.replace('x"0000003C"', 'x"00000040"', 1)
    tb_text = tb_text.replace('      assert false\n        report "Timeout waiting for expected output"\n'
                              '        severity failure;',
                              '      report "DELAYED_WINDOW_END" severity note;\n      stop;', 1)
    tb.write_text(tb_text)
    words = ([0x00500593] + [0x00000013] * 3 + [0x02B02E23] +
             [0x00000013] * 4 + [0x03C02603] +
             [0x00000013] * 4 + [0x04C02023] + [0x00000013] * 16)
    image = harness / "delayed_read.hex"
    image.write_text("\n".join(f"{word:08x}" for word in words) + "\n")
    return image


def test_selected_t02x_delayed_instruction_and_data_read_once():
    historical = json.loads((ROOT / "docs/p2b-t02x-public-held-bridge-2026-12-12.json").read_text())
    assert historical["wrapper_sha256"] == HISTORICAL_PUBLIC_WRAPPER_SHA
    assert sha(SELECTED) == SELECTED_SHA
    assert sha(PATCH) == PATCH_SHA
    assert sha(ROOT / "internal/memory.hex") == IMAGE_SHA
    for relative, digest in SAVED["selected_source_sha256"].items():
        assert sha(SOURCE / relative) == digest, relative
    available = int(re.search(r"^MemAvailable:\s+(\d+)",
                              Path("/proc/meminfo").read_text(), re.M).group(1))
    assert available * 1024 >= 12 * 1024**3
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    assert shutil.which("ghdl")
    with tempfile.TemporaryDirectory(prefix="t02x-delayed-read-", dir="/tmp") as scratch:
        root = Path(scratch)
        bench = root / "bench"
        config = bench / "config/cores"
        config.mkdir(parents=True)
        (config / "T02x.json").write_bytes(SELECTED.read_bytes())
        patch = bench / json.loads(SELECTED.read_text())["patch"]
        patch.parent.mkdir(parents=True)
        patch.write_bytes(PATCH.read_bytes())
        harness = root / "internal"
        image = _prepare_harness(harness)
        build = root / "build"
        output = root / "output"
        calls = []
        result = {}
        real_capture = hdl_process._run_capture

        def capture(argv, cwd, env=None, timeout=None):
            completed = real_capture(argv, cwd, env=env, timeout=timeout)
            calls.append({"argv": list(map(str, argv)), "returncode": completed.returncode})
            return completed

        def validate(*args, **kwargs):
            wrapper = Path(args[3]) / "T02x.vhd"
            assert sha(wrapper) == CURRENT_PUBLIC_WRAPPER_SHA
            old_wrapper = old_wrapper_copy(root)
            assert kwargs["vhdl_generics"] == {"PIPELINED_WISHBONE": True}
            with mock.patch.object(hdl_process, "INTERNAL_DIR", str(harness)):
                observed = hdl_process.validate_wrapper_simulation(
                    cpu_name=args[0], files_list=args[1], include_flags=args[2],
                    output_dir=args[3], wrapper_path=old_wrapper, build_dir=build,
                    second_memory=kwargs["second_memory"], is_vhdl=kwargs["is_vhdl"],
                    extra_flags=kwargs["extra_flags"], vhdl_generics=kwargs["vhdl_generics"],
                    memory_file=image, simulation_cycles=80,
                )
            result.update(observed)
            return observed

        build_error = None
        with mock.patch.object(main, "simulate_to_check", side_effect=validate), \
                mock.patch.object(hdl_process, "_run_capture", side_effect=capture):
            try:
                main.build_wrapper(
                    config=str(config), processor="T02x", context=10, model="unused",
                    processor_path=str(SOURCE), output=str(output), convert=False,
                    format=False, ghdl_omit_verilator_latches=True,
                    ghdl_pipelined_wishbone_generic=True,
                    expected_wrapper_sha256=CURRENT_PUBLIC_WRAPPER_SHA,
                )
            except Exception as error:
                build_error = repr(error)
        vcd = build / "build/top.vcd"
        mismatch = None
        if vcd.is_file():
            last_tick = max(int(line[1:]) for line in vcd.read_text().splitlines()
                            if line.startswith("#"))
            times = tuple(range(25, min(last_tick // 1_000_000, 805) + 1, 10))
            before = selected_pre_edge_values(vcd, times)
            after = selected_post_edge_values(vcd, times)
            mismatch = _first_failure(before, after)
        else:
            mismatch = f"no VCD after {result.get('stage')}: {result.get('reason')}"
        summary = {
            "first_failure": mismatch, "build_error": build_error,
            "status": result.get("status"),
            "stage": result.get("stage"), "reason": result.get("reason"),
            "calls": calls, "wrapper_sha256": sha(output / "T02x.vhd") if (output / "T02x.vhd").is_file() else WRAPPER_SHA,
            "selected_config_sha256": SELECTED_SHA, "patch_sha256": sha(patch),
            "image_sha256": sha(image), "memory_model_sha256": sha(harness / "memory.vhd"),
            "top_template_sha256": sha(harness / "verification_top.vhd"),
            "tb_sha256": sha(harness / "verification_tb.vhd"),
            "vcd_sha256": sha(vcd) if vcd.is_file() else None,
            "scratch_bytes": sum(p.stat().st_size for p in root.rglob("*") if p.is_file()),
        }
        retained_vcd = os.environ.get("T02X_DELAYED_RETAIN_VCD")
        if retained_vcd and vcd.is_file():
            shutil.copy2(vcd, retained_vcd)
        evidence = os.environ.get("T02X_DELAYED_EVIDENCE")
        if evidence:
            Path(evidence).write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
        print(json.dumps(summary, sort_keys=True))
        assert [call["returncode"] for call in calls] == [0, 0, 0], summary
        assert build_error is None, summary
        assert mismatch == "no delayed first instruction ACK at address 0", summary
        assert result["status"] == "signature_missing", summary
