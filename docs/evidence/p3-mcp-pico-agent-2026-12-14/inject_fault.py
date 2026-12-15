"""Host-owned curated fault: syntactic stop, then disconnected Pico ACK."""

import hashlib
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, "/home/gabcro/orca/workspaces/processor_ci_wrapper/wrapper-foundation")
from core.workflow.initial import _read_state, _save_state, _state_dir
from core.workflow.validation import _candidate_context, compile_wrapper, read_result
from core.workflow.repair import propose_patch, validate_patch
from core.workflow.pico_validation import _CANDIDATE_SHA

root = Path(__file__).resolve().parent
state = _state_dir(root / "state")
candidate_id = sys.argv[1]
base, _, _, _, artifact = _candidate_context(state, candidate_id)
if base["sha256"] != _CANDIDATE_SHA or base["schema_version"] != "wrapper-workflow-candidate/v1":
    raise SystemExit("unexpected base candidate")
original = artifact.read_text(encoding="utf-8")
good = ".wbm_ack_i (core_ack)"
bad = ".wbm_ack_i (1'b0)"
if original.count(good) != 1:
    raise SystemExit("ACK binding is not unique")
broken_bytes = ("THIS_IS_BROKEN\n" + original.replace(good, bad, 1)).encode("utf-8")
broken_sha = hashlib.sha256(broken_bytes).hexdigest()
relative = f"artifacts/{broken_sha}.sv"
destination = state / relative
fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
with os.fdopen(fd, "wb") as stream:
    stream.write(broken_bytes)
    stream.flush()
    os.fsync(stream.fileno())
broken = _save_state(state, "candidate", {
    **{key: value for key, value in base.items() if key not in {"id", "kind"}},
    "artifact": relative, "sha256": broken_sha, "size": len(broken_bytes),
})
first = compile_wrapper(state_dir=state, candidate_id=broken["id"])
if first["status"] != "compile_failed":
    raise SystemExit("curated syntax fault did not fail")
syntax_fix = propose_patch(state_dir=state, failure_kind="compile",
                           failure_id=first["id"], edits=[
                               {"old": "THIS_IS_BROKEN", "new": "// curated ACK fault"},
                           ])
faulty = validate_patch(state_dir=state, proposal_id=syntax_fix["id"])
if faulty["status"] != "rejected":
    raise SystemExit("curated ACK fault did not reject")
behavior = read_result(state_dir=state, result_kind="validation",
                       result_id=faulty["validation_id"])
if behavior["status"] != "behavior_failed":
    raise SystemExit("curated ACK fault did not fail behavior")
print(json.dumps({"base_candidate_id": base["id"],
                  "broken_candidate_id": broken["id"],
                  "syntax_failure_id": first["id"],
                  "faulty_candidate_id": syntax_fix["candidate_id"],
                  "behavior_failure_id": behavior["id"],
                  "faulty_sha256": syntax_fix["candidate_sha256"]}, sort_keys=True))
