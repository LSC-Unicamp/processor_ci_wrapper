"""Pinned public generated VHDL simple AXI4 core accepted-handshake profile."""

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import pytest

import main
from test_p4a_axi4lite_public_vhdl_core_active import CORE as LITE_CORE


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "internal/axi4_to_wishbone.vhd"
PINS = {
    "main.py": "bb98d2ae87a7e227008e1f76a758f1c3a2532e8c141a82b99a2e75bfd8c0e56c",
    "core/make_wrapper.py": "3d75a1a2b3494d7c4c5b3ecc51610b1c394599d8e200892e82d711331a203908",
    "core/bus_defines.py": "e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5",
    "templates/wrapper_vhdl.j2": "178b0f999f5a27f5cd9e368e87213c6046af262292f263057f92342f59a5fdf3",
    "internal/axi4_to_wishbone.vhd": "00cee624907a333161aa1b5709f35a0d1b72b32c966cdac654cfc8ee415ddf08",
    "tests/test_p4a_axi4lite_public_vhdl_core_active.py": "39ec9adc7375ede7ab9164892b007fa47c484c87497b423bf1e6bca7746d4a2b",
}
CHANNELS = (
    "AWID", "AWADDR", "AWVALID", "AWREADY", "WDATA", "WSTRB",
    "WVALID", "WREADY", "BID", "BRESP", "BVALID", "BREADY",
    "ARID", "ARADDR", "ARVALID", "ARREADY", "RID", "RDATA",
    "RRESP", "RVALID", "RREADY",
)
FEEDBACK = (
    "AWREADY", "WREADY", "BID", "BRESP", "BVALID",
    "ARREADY", "RID", "RDATA", "RRESP", "RVALID",
)


def _core() -> str:
    source = LITE_CORE.replace("awready", "AWREADY")
    replacements = (
        ("AWPROT : out std_logic_vector(2 downto 0);",
         "AWID : out std_logic_vector(3 downto 0);"),
        ("ARPROT : out std_logic_vector(2 downto 0);",
         "ARID : out std_logic_vector(3 downto 0);"),
        ("BRESP : in std_logic_vector(1 downto 0);",
         "BID : in std_logic_vector(3 downto 0);\n    BRESP : in std_logic_vector(1 downto 0);"),
        ("RDATA : in std_logic_vector(31 downto 0);",
         "RID : in std_logic_vector(3 downto 0);\n    RDATA : in std_logic_vector(31 downto 0);"),
        ('AWPROT <= "000"', 'AWID <= "0101"'),
        ('ARPROT <= "000"', 'ARID <= "0011"'),
    )
    for old, new in replacements:
        assert source.count(old) == 1, old
        source = source.replace(old, new, 1)
    source = source.replace('assert BRESP = "00"', 'assert BID = "0101" and BRESP = "00"')
    source = source.replace('ARADDR <= x"00002080"', 'ARADDR <= x"00001040"')
    source = source.replace('assert RDATA = x"89ABCDEF" and RRESP = "00"',
                            'assert RID = "0011" and RDATA = x"12345644" and RRESP = "00"')
    source = source.replace('RDATA = x"89ABCDEF" and RRESP = "00"',
                            'RDATA = x"12345644" and RRESP = "00"')
    source = source.replace("assert BVALID = '1' and BRESP = \"00\"",
                            "assert BVALID = '1' and BID = \"0101\" and BRESP = \"00\"")
    source = source.replace("assert RVALID = '1' and RDATA = x\"12345644\"",
                            "assert RVALID = '1' and RID = \"0011\" and RDATA = x\"12345644\"")
    for name in sorted(CHANNELS, key=len, reverse=True):
        source = re.sub(rf"\b{name}\b", f"AXI_{name}", source)
    return source


def _bench() -> str:
    return (ROOT / 'core/fixtures/p2c_simple_axi4_single_tb.vhd').read_text()


def _render(root: Path, selected: object, *, core_text: str | None = None,
            connections: dict | None = None) -> tuple[Path, Path]:
    source, config, output = (root / name for name in ("source", "config", "output"))
    source.mkdir(parents=True)
    config.mkdir()
    core = source / "fixture_core.vhd"
    body = _core() if core_text is None else core_text
    core.write_text(body)
    interface = {"bus_type": "AXI", "memory_interface": "Single"}
    if selected is not None:
        interface["accepted_handshake_opt_in"] = selected
        if selected is True:
            interface["axi4_capability_profile"] = "simple32-id4-onebeat-okay-v1"
    (config / "fixture.json").write_text(json.dumps({
        "files": [core.name], "top_module": "fixture_core",
        "interface": interface,
        "connections": connections if connections is not None else
            {f"AXI_{name}": f"AXI_{name}" for name in CHANNELS},
    }))
    with mock.patch.object(main, "process_vhdl", return_value=(body, [], [], [str(core)])), \
         mock.patch.object(main, "simulate_to_check") as validation:
        main.build_wrapper(str(config), "fixture", 10, "unused", str(source),
                           str(output), False, False)
    validation.assert_called_once()
    return output / "fixture.vhd", core


def _pin_sources() -> None:
    for relative, expected in PINS.items():
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected, relative


def test_public_vhdl_selection_and_feedback(tmp_path: Path) -> None:
    _pin_sources()
    omitted, _ = _render(tmp_path / "omitted", None)
    explicit_false, _ = _render(tmp_path / "false", False)
    selected, _ = _render(tmp_path / "selected", True)
    assert omitted.read_bytes() == explicit_false.read_bytes()
    assert hashlib.sha256(selected.read_bytes()).hexdigest() == (
        "21f09a84a2e07b0390486bcfd4b13b4e258f9f9f9457bba59e1a0abeddddee83")
    text = selected.read_text()
    declaration, concurrent = text.split("\nbegin\n", 1)
    assert text.count("ACCEPTED_HANDSHAKE_OPT_IN => true") == 1
    assert "u_axi4_to_wishbone_simple :" not in declaration
    assert "u_axi4_to_wishbone_simple :" in concurrent
    for name in CHANNELS:
        assert re.search(rf"(?m)^\s*signal AXI_{name}\s*:", declaration)
        assert not re.search(rf"(?m)^\s*signal AXI_{name}\s*:", concurrent)
    instance = text.split("u_processor : fixture_core", 1)[1].split(");", 1)[0]
    for name in FEEDBACK:
        assert re.search(rf"\bAXI_{name}\s*=>\s*AXI_{name}\b", instance)

    for label, changed, reason in (
        ("direction", _core().replace("AXI_AWREADY : in", "AXI_AWREADY : out"),
         "selected-top admission failed"),
        ("width", _core().replace("AXI_BID : in std_logic_vector(3 downto 0)",
                                   "AXI_BID : in std_logic_vector(2 downto 0)"),
         "selected-top admission failed"),
        ("missing", _core().replace("AXI_WREADY : in std_logic;", ""),
         "selected-top admission failed"),
    ):
        with pytest.raises(ValueError, match=reason):
            _render(tmp_path / label, True, core_text=changed)
    alias = {f"AXI_{name}": f"AXI_{name}" for name in CHANNELS}
    alias["AXI_WREADY"] = "AXI_AWREADY"
    with pytest.raises(ValueError, match="ambiguous mapping"):
        _render(tmp_path / "alias", True, connections=alias)
    casefolded = _core().replace("AXI_AWREADY : in std_logic;",
                                "axi_awready : IN std_logic;")
    selected_casefolded, _ = _render(tmp_path / "casefold", True, core_text=casefolded)
    assert re.search(r"\baxi_awready\s*=>\s*AXI_AWREADY\b",
                     selected_casefolded.read_text())


@pytest.mark.parametrize("interface,reason", (
    ({"bus_type": "AXI-Lite", "memory_interface": "Single",
      "accepted_handshake_opt_in": True}, "requires SV or VHDL AXI Single or Dual"),
    ({"bus_type": "AXI", "accepted_handshake_opt_in": True}, "complete authored"),
    ({"bus_type": "AXI", "memory_interface": "Single",
      "accepted_handshake_opt_in": 1}, "JSON Boolean"),
))
def test_vhdl_invalid_selection_rejects_before_staging(
        tmp_path: Path, interface: dict, reason: str) -> None:
    source, config, output = (tmp_path / name for name in ("source", "config", "new/output"))
    source.mkdir()
    config.mkdir()
    (source / "fixture_core.vhd").write_text(_core())
    (config / "fixture.json").write_text(json.dumps({
        "files": ["fixture_core.vhd"], "top_module": "fixture_core",
        "interface": interface,
        "connections": {f"AXI_{name}": f"AXI_{name}" for name in CHANNELS},
    }))
    with mock.patch.object(main, "process_vhdl") as process, \
         mock.patch.object(main, "selected_input_hashes") as hashes:
        with pytest.raises(ValueError, match=reason):
            main.build_wrapper(str(config), "fixture", 10, "unused",
                               str(source), str(output), False, False)
    assert not output.parent.exists()
    process.assert_not_called()
    hashes.assert_not_called()


def test_vhdl_flag_location_and_route_reject_before_staging(tmp_path: Path) -> None:
    base = {"files": ["fixture_core.vhd"],
            "interface": {"bus_type": "AXI", "memory_interface": "Single",
                          "accepted_handshake_opt_in": True}}
    with pytest.raises(ValueError, match="selected interface"):
        main._preflight_accepted_handshake_opt_in(
            {**base, "accepted_handshake_opt_in": True}, False, True)
    with pytest.raises(ValueError, match="unselected interface"):
        main._preflight_accepted_handshake_opt_in({
            **base, "interface_sv": {"bus_type": "AXI", "memory_interface": "Single",
                                     "accepted_handshake_opt_in": True}}, False, True)
    with pytest.raises(ValueError, match="unsupported for overlay or typed"):
        main._preflight_accepted_handshake_opt_in(base, False, False)
    from core.make_wrapper import generate_wrapper
    generate_wrapper("fixture", ("", "", "", "", ""), "AXI", True,
                     str(tmp_path), is_vhdl=True,
                     accepted_handshake_opt_in=True)
    assert "ACCEPTED_HANDSHAKE_OPT_IN => true" in (tmp_path / "fixture.vhd").read_text()


def test_public_vhdl_accepted_handshake_once(tmp_path: Path) -> None:
    _pin_sources()
    available = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    ghdl = shutil.which("ghdl")
    assert ghdl
    wrapper, core = _render(tmp_path / "generated", True)
    bench = tmp_path / "tb.vhd"
    bench.write_text(_bench())
    commands = (
        [ghdl, "-a", "--std=08", str(ADAPTER), str(core), str(wrapper), str(bench)],
        [ghdl, "-e", "--std=08", "tb"],
        [ghdl, "-r", "--std=08", "tb", "--stop-time=300ns"],
    )
    record = {"source_pins": PINS, "core_sha256": hashlib.sha256(core.read_bytes()).hexdigest(),
              "wrapper_sha256": hashlib.sha256(wrapper.read_bytes()).hexdigest(),
              "bench_sha256": hashlib.sha256(bench.read_bytes()).hexdigest(),
              "stages": []}
    for command in commands:
        metric = tmp_path / f"time_{len(record['stages'])}.txt"
        result = subprocess.run(
            ["/usr/bin/time", "-f", "elapsed_s=%e peak_rss_kib=%M",
             "-o", str(metric), *command], cwd=tmp_path,
            capture_output=True, text=True, timeout=90,
        )
        record["stages"].append({
            "argv": command, "returncode": result.returncode,
            "time": metric.read_text().strip() if metric.exists() else "",
            "stdout": result.stdout, "stderr": result.stderr,
        })
        (tmp_path / "receipt.json").write_text(json.dumps(record, indent=2) + "\n")
        assert result.returncode == 0, record
    assert "PUBLIC_VHDL_SIMPLE_AXI_ACCEPTED_PASS requests=2 acks=2" in record["stages"][-1]["stdout"]
    record["scratch_bytes"] = sum(p.stat().st_size for p in tmp_path.rglob("*") if p.is_file())
    (tmp_path / "receipt.json").write_text(json.dumps(record, indent=2) + "\n")
    _pin_sources()
