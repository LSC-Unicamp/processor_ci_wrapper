"""One exact public Vex Dual run with the first-line phase oracle enabled."""

import hashlib
import re
import shutil
from pathlib import Path
from unittest import mock

from core import vexriscv_dual_staged_validation as staged
from test_p2c_vex_public_promotion import _invoke, _pins


def test_public_vex_first_line_phase_oracle(tmp_path: Path):
    available = re.search(r"^MemAvailable:\s+(\d+)",
                          Path("/proc/meminfo").read_text(), re.M)
    assert available and int(available.group(1)) >= 12 * 1024 * 1024
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    before = _pins()
    output = tmp_path / "output"
    output.mkdir()
    wrapper = output / "VexRiscv.sv"
    wrapper.write_bytes(b"prior-known-good-wrapper\n")
    reports = []
    original = staged.validate_staged_vexriscv_dual

    def capture(candidate: Path, build_root: Path):
        report = original(candidate, build_root)
        reports.append(report)
        (tmp_path / "run.stdout").write_bytes((build_root / "run.stdout").read_bytes())
        return report

    with mock.patch.object(staged, "validate_staged_vexriscv_dual",
                           side_effect=capture):
        _invoke(output, validate=True)
    assert len(reports) == 1
    assert reports[0]["status"] == "pass"
    assert reports[0]["instruction_phase"] == (
        "VEX_PUBLIC_I_LINE_PHASE_PASS beats=8 last_word=20000007 "
        "last_byte=8000001c cti=111 bte=00")
    assert reports[0]["split_image"] == (
        "VEX_PUBLIC_SPLIT_IMAGE_PASS addr=80000000 "
        "instruction=800000b7 data=12345678")
    assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == staged._CANDIDATE_SHA256
    assert (tmp_path / "run.stdout").read_text().count(
        "VEX_PUBLIC_I_LINE_PHASE_PASS") == 1
    assert _pins() == before
    assert tuple(path.name for path in output.iterdir()) == (wrapper.name,)
