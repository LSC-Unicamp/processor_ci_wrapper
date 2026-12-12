"""Pure public-route check of the RV-Bench-owned T02x config migration."""

from __future__ import annotations

import copy
import gzip
import hashlib
import json
import re
from pathlib import Path
from unittest import mock

import pytest

import main


ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT / "tests/fixtures/t02x_original_known_bad.json"
SELECTED = ROOT / "tests/fixtures/t02x_selected_readonly.json"
SOURCE = Path("/home/gabcro/Code/Processor_CI/RV-Bench/cores/T02x")
PATCH = Path("/home/gabcro/Code/Processor_CI/RV-Bench/overlay/_repos/T02x/patches/T02x.patch")
KEY = "t02x_readonly_instruction_opt_in"
OLD_SHA = "b173d5524e956838690ca75a16f5186d634a98f98bfb09b896db4f1b97478c1d"
SELECTED_SHA = "e553717e240871382696d97e238b4c92c549c46e6f04761e55da8a93cd8de843"
WRAPPER_SHA = "83102974c8be33de526bf3c175f4da77b667f91f090abe800608a5477a81594c"
OLD_WRAPPER_SHA = "66c7486db2f724b11fdbab73d97f360122a9850c809b58876ebd832b20a3b906"
FALSE_WRAPPER_SHA = "cd789a51a39d45b4bf9d2f3a86a14e810f3d7ade6e643b204a616c3a6457e9e1"
PATCH_SHA = "f10e179c5fcb6610027e3abe352b3a58a85b8ef8e9061c2d1bdee5286242c4ad"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inputs() -> tuple[dict, dict]:
    assert sha(OLD) == OLD_SHA
    assert sha(SELECTED) == SELECTED_SHA
    assert sha(PATCH) == PATCH_SHA
    old = json.loads(OLD.read_text())
    selected = json.loads(SELECTED.read_text())
    assert old["interface"] == {"bus_type": "Custom", "memory_interface": "Dual"}
    assert selected["interface"] == {**old["interface"], KEY: True}
    old_with_key = copy.deepcopy(old)
    old_with_key["interface"][KEY] = True
    assert selected == old_with_key
    return old, selected


def render(config_data: dict, root: Path) -> bytes:
    config = root / "config"
    config.mkdir(parents=True)
    data = copy.deepcopy(config_data)
    data["patch"] = str(PATCH)
    (config / "T02x.json").write_text(json.dumps(data))
    assert not (root / "config/edition.json").exists()
    output = root / "output"
    with mock.patch.object(main, "simulate_to_check") as validation:
        main.build_wrapper(
            config=str(config), processor="T02x", context=10, model="unused",
            processor_path=str(SOURCE), output=str(output), convert=False,
            format=False, ghdl_omit_verilator_latches=True,
            ghdl_pipelined_wishbone_generic=True,
        )
    validation.assert_called_once()
    return (output / "T02x.vhd").read_bytes()


def test_selected_config_migrates_only_reviewed_public_bytes(tmp_path):
    old, selected = inputs()
    old_bytes = render(old, tmp_path / "old")
    false = copy.deepcopy(selected)
    false["interface"][KEY] = False
    false_bytes = render(false, tmp_path / "false")
    selected_bytes = render(selected, tmp_path / "selected")

    assert false_bytes == old_bytes
    assert hashlib.sha256(old_bytes).hexdigest() == FALSE_WRAPPER_SHA
    assert hashlib.sha256(gzip.decompress((ROOT / "tests/fixtures/t02x_selected_old_wiring.vhd.gz").read_bytes())).hexdigest() == OLD_WRAPPER_SHA
    assert selected_bytes != old_bytes
    assert hashlib.sha256(selected_bytes).hexdigest() == WRAPPER_SHA
    assert len(re.findall(rb"\bclock_en_i\s*=>\s*'1'", selected_bytes)) == 1
    assert len(re.findall(rb"\bfetch_enable_i\s*=>\s*'1'", selected_bytes)) == 1
    for line in (b"core_we <= '0';\n", b"core_sel <= (others => '1');\n",
                 b"core_data_out <= (others => '0');\n"):
        assert selected_bytes.count(line) == 1
    assert selected_bytes.count(b"t02x_grant <= '1' when") == 1
    assert selected_bytes.count(b"t02x_data_grant <= '1' when") == 1


def test_direct_rvbench_config_patch_path_resolves_authored_overlay():
    _, selected = inputs()
    config_dir = Path("/home/gabcro/Code/Processor_CI/RV-Bench/config/cores")
    assert PATCH.is_file()
    assert main._resolve_patch_path(config_dir, selected["patch"]) == PATCH.resolve()


def test_direct_rvbench_patch_lookup_rejects_missing_and_escape(tmp_path):
    cores = tmp_path / "bench/config/cores"
    cores.mkdir(parents=True)
    with pytest.raises(RuntimeError, match="Configured patch not found"):
        main._resolve_patch_path(cores, "overlay/_repos/T02x/patches/missing.patch")
    with pytest.raises(ValueError, match="escapes its roots"):
        main._resolve_patch_path(cores, "../overlay/_repos/T02x/patches/T02x.patch")
    outside = tmp_path / "outside.patch"
    outside.write_text("external")
    linked = tmp_path / "bench/overlay/_repos/T02x/patches/T02x.patch"
    linked.parent.mkdir(parents=True)
    linked.symlink_to(outside)
    with pytest.raises(ValueError, match="escapes RV-Bench overlay"):
        main._resolve_patch_path(cores, "overlay/_repos/T02x/patches/T02x.patch")


def test_patch_lookup_preserves_legacy_priority_and_absolute_path(tmp_path):
    cores = tmp_path / "bench/config/cores"
    cores.mkdir(parents=True)
    relative = Path("overlay/_repos/T02x/patches/T02x.patch")
    prior = tmp_path / "bench/config/comments" / relative
    fallback = tmp_path / "bench" / relative
    for path in (prior, fallback):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(path))
    assert main._resolve_patch_path(cores, str(relative)) == prior.resolve()
    assert main._resolve_patch_path(cores, str(fallback)) == fallback.resolve()


def test_direct_selected_config_public_route_uses_authored_patch(tmp_path):
    _, selected = inputs()
    bench = tmp_path / "bench"
    config_dir = bench / "config/cores"
    config_dir.mkdir(parents=True)
    (config_dir / "T02x.json").write_bytes(SELECTED.read_bytes())
    patch = bench / selected["patch"]
    patch.parent.mkdir(parents=True)
    patch.write_bytes(PATCH.read_bytes())
    assert sha(patch) == PATCH_SHA
    output = tmp_path / "output"
    with mock.patch.object(main, "simulate_to_check") as validation:
        main.build_wrapper(
            config=str(config_dir), processor="T02x", context=10, model="unused",
            processor_path=str(SOURCE), output=str(output), convert=False,
            format=False, ghdl_omit_verilator_latches=True,
            ghdl_pipelined_wishbone_generic=True,
            expected_wrapper_sha256=WRAPPER_SHA,
        )
    validation.assert_called_once()
    assert sha(output / "T02x.vhd") == WRAPPER_SHA


def test_selected_config_is_not_the_current_sealed_edition_input():
    edition = json.loads(Path("/home/gabcro/Code/Processor_CI/RV-Bench/config/edition.json").read_text())
    assert edition["inputs"]["files"]["config/cores/T02x.json"] == OLD_SHA
    assert SELECTED_SHA != edition["inputs"]["files"]["config/cores/T02x.json"]


@pytest.mark.parametrize("change,match", [
    (lambda c: c["connections"].__setitem__("core_we", "data_we_o"), "present-null"),
    (lambda c: c["connections"].__setitem__("core_ack", "data_rvalid_i"), "roles"),
    (lambda c: c["interface"].__setitem__("memory_interface", "Single"), "Custom Dual"),
    (lambda c: c.__setitem__("top_module", "other"), "Custom Dual"),
])
def test_selected_config_rejects_role_mutations(change, match):
    _, selected = inputs()
    change(selected)
    with pytest.raises(ValueError, match=match):
        main._preflight_t02x_readonly_instruction_opt_in(selected, "T02x", SOURCE,
                                                         False, True)


def test_selected_config_rejects_source_mutation(tmp_path):
    _, selected = inputs()
    for relative in selected["files"]:
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((SOURCE / relative).read_bytes())
    changed = tmp_path / selected["files"][3]
    changed.write_bytes(changed.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="pinned T02x source"):
        main._preflight_t02x_readonly_instruction_opt_in(selected, "T02x", tmp_path,
                                                         False, True)
