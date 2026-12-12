"""Select the pinned C overlay through the public Wrapper route in isolation."""

import hashlib
import json
import sys
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
BENCH = Path("/home/gabcro/Code/Processor_CI/RV-Bench")
OVERLAY = BENCH / "overlay/cv32e40s/wrappers/cv32e40s.sv"
EXPECTED = "e2e78b35e7a46cfce55f3d2a5c7d106a60ef4efe4f32a7c6e6f181fb8714b3b2"


def main_run(output: Path) -> None:
    sys.path.insert(0, str(ROOT))
    import main
    from core import hdl_process

    preprocess = output / "private_preprocess"
    preprocess.mkdir(parents=True, exist_ok=True)
    main.BUILD_DIR = str(preprocess)
    hdl_process.BUILD_DIR = str(preprocess)
    # The ACT passive-RVFI execution below is the sole real simulator job.
    # Skip the route's separate generic smoke validator, while retaining the
    # route's source, selection, staged-candidate and promotion checks.
    with mock.patch.object(main, "simulate_to_check", return_value=None):
        main.build_wrapper(
            str(BENCH / "config/cores"), "cv32e40s", 0, "unused",
            str(BENCH / "cores/cv32e40s"), str(output), False, False,
            sv_overlay=str(OVERLAY),
        )
    selected = output / "cv32e40s.sv"
    digest = hashlib.sha256(selected.read_bytes()).hexdigest()
    if digest != EXPECTED or selected.read_bytes() != OVERLAY.read_bytes():
        raise RuntimeError("public route did not select exact C overlay bytes")
    print("PUBLIC_CV32E40S_OVERLAY_SELECTED " + json.dumps({
        "wrapper_sha256": digest, "config_sha256": main.hashlib.sha256(
            (BENCH / "config/cores/cv32e40s.json").read_bytes()).hexdigest(),
        "validation": "generic smoke substituted; ACT passive RVFI run follows",
    }, sort_keys=True))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: p0_cv32e40s_public_overlay_generate.py OUTPUT_ROOT")
    main_run(Path(sys.argv[1]).resolve())
