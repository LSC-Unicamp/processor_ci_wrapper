"""One pinned public-selected C overlay ACT run with passive RVFI observation."""

from __future__ import annotations

import gzip
import json
import resource
import shutil
import subprocess
import sys
import tempfile
import time
import types
from pathlib import Path


sys.dont_write_bytecode = True
import p0_cv32e40s_passive_rvfi as passive


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs/p0a-cv32e40s-public-overlay-rvfi-checkpoint.json.gz"
POST = ROOT / "docs/p0a-cv32e40s-passive-rvfi-post-write-checkpoint.json.gz"
D_REPORT = ROOT / "docs/p0a-cv32e40s-fence-control-checkpoint.json.gz"
POST_SHA = "cc5425318020c0722a441db63816a61a96280c10fdea815e4209625bf4fd6cf5"
D_SHA = "cbdeb24b49ca8819452d48ce9e1e6782c983ce8823e3697da0ea55a79966f2a2"
C_SHA = "e2e78b35e7a46cfce55f3d2a5c7d106a60ef4efe4f32a7c6e6f181fb8714b3b2"


def run() -> int:
    if REPORT.exists():
        raise RuntimeError("public C evidence exists; refusing to overwrite")
    result = {
        "schema": "p0a-cv32e40s-public-overlay-rvfi/v1",
        "status": "unavailable", "p0_a": "open", "p1_c": "open",
        "script_sha256": passive.sha(Path(__file__).read_bytes()),
        "generator_script_sha256": passive.sha((ROOT / "scripts/p0_cv32e40s_public_overlay_generate.py").read_bytes()),
        "post_report_sha256": POST_SHA, "d_report_sha256": D_SHA,
    }
    try:
        if passive.sha(POST.read_bytes()) != POST_SHA or passive.sha(D_REPORT.read_bytes()) != D_SHA:
            raise RuntimeError("accepted reference evidence drifted")
        post = json.loads(gzip.decompress(POST.read_bytes()))
        d_report = json.loads(gzip.decompress(D_REPORT.read_bytes()))
        actual, wrappers, image, top, _, tohost, files, includes = passive.preflight()
        c = wrappers["C"]
        cpp = passive.monitor_cpp_after_tohost(passive.prior.preflight()[4], tohost)
        if (passive.sha(c) != C_SHA or
                passive.sha(cpp.encode()) != post["private_cpp_sha256"] or
                post["variants"]["C"]["retired"] != d_report["D"]["retired"]):
            raise RuntimeError("C/D control or post-write monitor drifted")
        result.update(pins=actual, expected_wrapper_sha256=C_SHA,
                      private_top_sha256=passive.sha(top.encode()),
                      private_cpp_sha256=passive.sha(cpp.encode()),
                      image_sha256=passive.sha(image), selected_files=files, includes=includes)
        gate = passive.gate_resources()
        with tempfile.TemporaryDirectory(prefix="p0-cv32e40s-public-overlay-") as temp:
            work = Path(temp) / "selected"
            shutil.copytree(passive.prior.INTERNAL, work / "internal")
            (work / "internal/memory.hex").write_bytes(image)
            (work / "internal/verification_top.sv").write_text(top)
            (work / "internal/soc_main.cpp").write_text(cpp)

            command = [sys.executable, str(ROOT / "scripts/p0_cv32e40s_public_overlay_generate.py"), str(work)]
            start = time.monotonic()
            generated = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                                       timeout=120, check=False)
            result["public_generation"] = {
                "argv": command, "cwd": str(ROOT), "timeout_seconds": 120,
                "returncode": generated.returncode,
                "elapsed_seconds": round(time.monotonic() - start, 3),
                "cumulative_child_peak_rss_kib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                "stdout": generated.stdout[-2000:], "stderr": generated.stderr[-2000:],
                "stdout_sha256": passive.sha(generated.stdout.encode()),
                "stderr_sha256": passive.sha(generated.stderr.encode()),
            }
            if generated.returncode:
                raise RuntimeError("public C generation failed")
            wrapper = work / "cv32e40s.sv"
            selected_bytes = wrapper.read_bytes()
            if selected_bytes != c or passive.sha(selected_bytes) != C_SHA:
                raise RuntimeError("publicly selected wrapper differs from pinned C")
            result["selected_wrapper_sha256"] = passive.sha(selected_bytes)

            module = types.ModuleType("core")
            module.__path__ = [str(passive.prior.BENCH / "tools/wrappers/core")]
            module.BUILD_DIR = str(work / "build")
            module.INTERNAL_DIR = str(work / "internal")
            sys.modules["core"] = module
            sys.path.insert(0, str(passive.prior.BENCH / "tools/wrappers"))
            from core import hdl_process

            base_capture = hdl_process._run_capture
            variant = {"resource_gate": gate, "commands": []}
            result["public_C"] = variant

            def recorded(cmd, cwd, env=None, timeout=None):
                if timeout != 120:
                    raise RuntimeError("ACT command timeout drifted")
                passive.gate_resources()
                entry = {"argv": [str(part) for part in cmd], "cwd": str(cwd),
                         "timeout_seconds": timeout}
                variant["commands"].append(entry)
                start = time.monotonic()
                proc = base_capture(cmd, cwd, env=env, timeout=timeout)
                entry.update(returncode=proc.returncode,
                             elapsed_seconds=round(time.monotonic() - start, 3),
                             cumulative_child_peak_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                             stdout_sha256=passive.sha(proc.stdout.encode()),
                             stderr_sha256=passive.sha(proc.stderr.encode()),
                             stdout_tail=proc.stdout[-1000:], stderr_tail=proc.stderr[-1000:])
                if len(variant["commands"]) == 2:
                    variant.update(passive.parse_retire(proc.stdout))
                    variant["prior_parser"] = passive.prior.parse_run(proc.stdout)
                return proc

            hdl_process._run_capture = recorded
            hdl_process.BUILD_DIR = module.BUILD_DIR
            hdl_process.INTERNAL_DIR = module.INTERNAL_DIR
            hdl_process.EXPECTED_SIGNATURE = (tohost, 1)
            outcome = hdl_process.validate_wrapper_simulation(
                "cv32e40s", files, includes, wrapper_path=wrapper,
                config_path=passive.prior.CONFIG, second_memory=True,
                build_dir=work / "build", simulation_cycles=2000000,
                trace_all_transactions=True, timeout=120,
                memory_file=work / "internal/memory.hex")
            variant.update(status=outcome["status"], stage=outcome["stage"],
                           reason=outcome["reason"][:1000],
                           scratch_bytes=sum(p.stat().st_size for p in work.rglob("*") if p.is_file()))
            if len(variant["commands"]) == 2 and all(x["returncode"] == 0 for x in variant["commands"]):
                reference = post["variants"]["C"]
                d = d_report["D"]
                result["comparison"] = {
                    "public_C_vs_saved_C": passive.compare_prefix(variant["retired"], reference["retired"]),
                    "public_C_vs_D": passive.compare_prefix(variant["retired"], d["retired"]),
                    "accepted_bus_equals_C": variant["prior_parser"]["accepted_bus_events"] == reference["prior_parser"]["accepted_bus_events"],
                    "register_effects_equal_C": variant["prior_parser"]["register_effects"] == reference["prior_parser"]["register_effects"],
                    "terminal_snapshot_equals_C": variant["terminal_bound_snapshot"] == reference["terminal_bound_snapshot"],
                    "completed_final_state_equals_C": variant["prior_parser"]["final_state"] == reference["prior_parser"]["final_state"],
                }
                result["status"] = "captured"
            else:
                result["reason"] = "ACT compile or runtime unavailable"
    except Exception as error:
        result["reason"] = f"{type(error).__name__}: {error}"
    REPORT.write_bytes(gzip.compress((json.dumps(result, indent=2) + "\n").encode(),
                                     compresslevel=9, mtime=0))
    return 0 if result["status"] == "captured" else 1


if __name__ == "__main__":
    if sys.argv[1:]:
        raise SystemExit("usage: p0_cv32e40s_public_overlay_rvfi.py")
    raise SystemExit(run())
