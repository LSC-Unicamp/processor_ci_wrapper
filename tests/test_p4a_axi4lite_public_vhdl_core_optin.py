"""Public VHDL core-only opt-in selection and one generated-wrapper smoke."""

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from unittest import mock

import pytest

import main
from core.make_wrapper import generate_wrapper
from test_p4a_axi4lite_generated_vhdl_core_smoke import BENCH, CORE, PORTS


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    "main.py": "0cdae95ff3c5a39be520548c0d291517bd0ef7b600799d6fe4af1d6ede906653",
    "core/make_wrapper.py": "522c30bad86476fcd88c756b37ee05f692249a0131653ccd2c2955c62137e2ca",
    "core/bus_defines.py": "e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5",
    "internal/axi4lite_to_wishbone.vhd": "e78076a481522858fe9cb8524c9b986d5eb802754333dee0cf6c713512e99c69",
    "templates/wrapper_vhdl.j2": "178b0f999f5a27f5cd9e368e87213c6046af262292f263057f92342f59a5fdf3",
}
INTERFACE = {"bus_type": "AXI-Lite", "memory_interface": "Single"}


def _render(root: Path, interface: dict, core_text: str = CORE) -> tuple[Path, Path]:
    source = root / "source"
    config = root / "config"
    output = root / "output"
    source.mkdir(parents=True)
    config.mkdir()
    core = source / "fixture_core.vhd"
    core.write_text(core_text)
    (config / "fixture.json").write_text(json.dumps({
        "files": [core.name], "top_module": "fixture_core",
        "interface": interface, "connections": {name: name for name in PORTS},
    }))
    with mock.patch.object(main, "process_vhdl", return_value=(core_text, [], [], [str(core)])), \
         mock.patch.object(main, "simulate_to_check") as validation:
        main.build_wrapper(str(config), "fixture", 10, "unused", str(source),
                           str(output), False, False)
    validation.assert_called_once()
    return output / "fixture.vhd", core


def test_public_vhdl_true_only_adds_the_core_generic(tmp_path):
    omitted, _ = _render(tmp_path / "omitted", INTERFACE)
    explicit_false, _ = _render(tmp_path / "false", {
        **INTERFACE, "decoupled_write_opt_in": False,
    })
    selected, _ = _render(tmp_path / "true", {
        **INTERFACE, "decoupled_write_opt_in": True,
    })
    baseline = omitted.read_bytes()
    assert baseline == explicit_false.read_bytes()
    assert hashlib.sha256(baseline).hexdigest() == "16af3eac944feeda7480783ed47c5205cb50dff0a4c6bb1cdcbbc9ea5cfba70c"
    assert b"DECOUPLED_WRITE_OPT_IN" not in baseline
    text = selected.read_text()
    assert hashlib.sha256(selected.read_bytes()).hexdigest() == "aea40a6c41323e6cce83ccb85c100759933684a36a91849ed708de6de3cfdd12"
    assert text.count("DECOUPLED_WRITE_OPT_IN => true") == 1
    declaration, concurrent = text.split("\nbegin\n", 1)
    assert "DECOUPLED_WRITE_OPT_IN" not in declaration
    assert "DATA_WIDTH => 32,\n    DECOUPLED_WRITE_OPT_IN => true" in concurrent
    assert text.count("u_AXI4Lite_to_Wishbone : entity work.AXI4Lite_to_Wishbone") == 1


def test_public_vhdl_feedback_accepts_case_insensitive_port_spelling(tmp_path):
    assert CORE.count("AWREADY : in std_logic;") == 1
    casefolded = CORE.replace("AWREADY : in std_logic;", "awready : IN std_logic;")
    selected, _ = _render(tmp_path, {
        **INTERFACE, "decoupled_write_opt_in": True,
    }, core_text=casefolded)
    assert selected.read_text().count("awready => AWREADY") == 1


@pytest.mark.parametrize("interface,match", [
    ({"bus_type": "AXI", "memory_interface": "Single",
      "decoupled_write_opt_in": False}, "AXI-Lite Single or Dual"),
    ({"bus_type": "AXI-Lite", "decoupled_write_opt_in": True}, "complete authored"),
    ({"bus_type": "AXI-Lite", "memory_interface": "Single",
      "decoupled_write_opt_in": 1}, "JSON Boolean"),
])
def test_public_vhdl_invalid_opt_in_fails_before_staging(tmp_path, interface, match):
    source = tmp_path / "source"
    config = tmp_path / "config"
    source.mkdir()
    config.mkdir()
    (source / "fixture_core.vhd").write_text(CORE)
    (config / "fixture.json").write_text(json.dumps({
        "files": ["fixture_core.vhd"], "top_module": "fixture_core",
        "interface": interface,
        "connections": {name: name for name in PORTS},
    }))
    output = tmp_path / "new-parent" / "output"
    with mock.patch.object(main, "selected_input_hashes") as hashes, \
         mock.patch.object(main, "process_vhdl") as process:
        with pytest.raises(ValueError, match=match):
            main.build_wrapper(str(config), "fixture", 10, "unused", str(source),
                               str(output), False, False)
    assert not output.parent.exists()
    hashes.assert_not_called()
    process.assert_not_called()


def test_direct_vhdl_dual_opt_in_selects_two_adapters(tmp_path):
    output = tmp_path / "output"
    output.mkdir()
    generate_wrapper("fixture", ("", "", "", "", ""), "AXI-Lite", True,
                     str(output), is_vhdl=True, decoupled_write_opt_in=True)
    text = (output / "fixture.vhd").read_text()
    assert text.count("DECOUPLED_WRITE_OPT_IN => true") == 2
    assert "DATA_ACLK <= clk_core;" in text
    assert "DATA_ARESETN <= not rst_core;" in text


def test_public_vhdl_true_generated_wrapper_compiles_and_runs_once():
    memory = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert memory and int(memory.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    ghdl = shutil.which("ghdl")
    assert ghdl
    for relative, expected in PINS.items():
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected, relative

    with tempfile.TemporaryDirectory(prefix="p4a-public-vhdl-optin-", dir="/tmp") as scratch:
        work = Path(scratch)
        wrapper, core = _render(work, {**INTERFACE, "decoupled_write_opt_in": True})
        assert wrapper.read_text().count("DECOUPLED_WRITE_OPT_IN => true") == 1
        bench = work / "tb.vhd"
        bench.write_text(BENCH)
        rss = work / "rss-kib.txt"
        adapter = ROOT / "internal/axi4lite_to_wishbone.vhd"
        argv = ["/usr/bin/time", "-f", "%M", "-o", str(rss), ghdl,
                "-a", "--std=08", str(adapter), str(core), str(wrapper), str(bench)]
        analysis = subprocess.run(argv, cwd=work, capture_output=True, text=True, timeout=90)
        assert analysis.returncode == 0, analysis.stdout + analysis.stderr
        elaboration = subprocess.run([ghdl, "-e", "--std=08", "tb"], cwd=work,
                                     capture_output=True, text=True, timeout=90)
        assert elaboration.returncode == 0, elaboration.stdout + elaboration.stderr
        run = subprocess.run([ghdl, "-r", "--std=08", "tb", "--stop-time=20ns"],
                             cwd=work, capture_output=True, text=True, timeout=5)
        assert run.returncode == 0, run.stdout + run.stderr
        assert "GENERATED_VHDL_CORE_SMOKE_PASS" in run.stdout
        scratch_bytes = sum(path.stat().st_size for path in work.rglob("*") if path.is_file())
        print(f"public VHDL opt-in compile/run passed peak_rss_kib={rss.read_text().strip()} "
              f"scratch_bytes={scratch_bytes}")
