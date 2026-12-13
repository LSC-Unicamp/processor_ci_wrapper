"""One supported strict VHDL directed pass and one assertion failure."""

import hashlib
import shutil
import tempfile
from pathlib import Path

import pytest

from core.hdl_process import validate_wrapper_simulation
from core.validation_report import from_legacy_result
from core.vhdl_response_oracle import VhdlAckEvent


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/vhdl_response_parity/processorci_top.vhd"
MEMORY = ROOT / "internal/memory.hex"
PINS = {
    FIXTURE: "167a167327618feb215a604933595739a0da1dd1278d4179d8949986897b91ab",
    MEMORY: "5adad510333a71b8b538f440db4f082579a40e8b06e678910994e4571344d5ec",
    ROOT / "internal/memory.vhd": "78665abcab877a986ff0c30c1acdc6ca575971a9e893962495bfd8910fc8003d",
    ROOT / "internal/verification_top.vhd": "08b9ce18ae6b655025c697bc263d382780922b09eedf0f19726d4e0f2fec52dc",
    ROOT / "internal/verification_tb.vhd": "953414c1de566c3873326f3dceb982aa7e717907d4f8be9343bfdff89140d4b5",
}
PLAN = (
    VhdlAckEvent(True, 0x20, 0xA1B2C3D4, 0, 0),
    VhdlAckEvent(False, 0x20, 0, 0xA1B2C3D4, 0),
    VhdlAckEvent(True, 0x3C, 5, 0, 0),
    VhdlAckEvent(True, 0xFC, 0xC0DEF00D, 0, 0),
)
FINAL = (0xFC, 0xC0DEF00D)
SENTINEL = "P1D_STRICT_VHDL_ASSERT_SENTINEL"


def _run(wrapper: Path, build: Path):
    return validate_wrapper_simulation(
        "synthetic", files_list=[], include_flags=[], wrapper_path=wrapper,
        build_dir=build, memory_file=MEMORY, is_vhdl=True,
        simulation_mode="strict", vhdl_standard="08", simulation_cycles=20,
        timeout=30, vhdl_expected_ack_events=PLAN, vhdl_final_write=FINAL,
    )


def test_strict_vhdl_directed_pass_and_source_assertion_failure():
    if shutil.which("ghdl") is None:
        pytest.fail("GHDL unavailable for strict VHDL runtime check")
    for path, expected in PINS.items():
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected

    source = FIXTURE.read_text()
    marker = "elsif rising_edge(sys_clk) then"
    assert source.count(marker) == 1
    with tempfile.TemporaryDirectory(prefix="p1d-strict-vhdl-") as directory:
        root = Path(directory)
        good = _run(FIXTURE, root / "good")
        good_report = from_legacy_result(good)
        assert (good["status"], good["stage"]) == ("pass", "directed"), good
        assert good_report.status_level == "directed" and not good_report.issues
        assert good["directed_validation"]["observed_count"] == 4
        assert good["directed_validation"]["first_mismatch"] is None
        assert good["directed_validation"]["signature_count"] == 1
        assert good["directed_validation"]["completion_count"] == 1

        bad_wrapper = root / "assertion_mutant.vhd"
        bad_wrapper.write_text(source.replace(
            marker, marker + f'\n      assert false report "{SENTINEL}" severity failure;', 1
        ))
        bad = _run(bad_wrapper, root / "bad")
        bad_report = from_legacy_result(bad)
        assert (bad["status"], bad["stage"]) == ("runtime_error", "runtime"), bad
        assert bad_report.status_level == "failed" and not bad_report.issues
        assert SENTINEL in bad["reason"]
        assert bad["directed_validation"]["status"] == "failed"
        assert not bad["signature_found"]

        for result in (good, bad):
            assert "--assert-level=error" in result["command"]
        print("P1D_STRICT_VHDL_PASS directed=4 assertion_runtime_error=1")
