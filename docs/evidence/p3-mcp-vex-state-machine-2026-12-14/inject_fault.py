"""Host-only exact VexRiscv endpoint CTI transition mutant."""

import hashlib
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, '/home/gabcro/orca/workspaces/processor_ci_wrapper/wrapper-foundation')
from core.workflow.initial import ROOT, _read_state, _save_state, _source, _state_dir
from core.workflow.validation import _candidate_context, compile_wrapper, validate_wrapper
from core.vexriscv_dual_staged_validation import _CANDIDATE_SHA256, _ENDPOINT_SHA256

root = Path(__file__).resolve().parent
state = _state_dir(root / 'state')
canonical_id = sys.argv[1]
canonical, detection, project, _, _ = _candidate_context(state, canonical_id)
if (detection['profile'] != 'vexriscv-wishbone-dual' or
        canonical['sha256'] != _CANDIDATE_SHA256 or
        project['top'] != 'VexRiscv' or project['frontend'] != 'verilator'):
    raise SystemExit('unexpected canonical Vex candidate')
source, source_sha = _source(ROOT, 'internal/vexriscv_wb_word30_endpoint.sv')
if source_sha != _ENDPOINT_SHA256:
    raise SystemExit('endpoint source pin drift')
original = source.read_text(encoding='utf-8')
old = "if (response_from_sink && saved_cti == 3'b010)"
new = "if (response_from_sink && saved_cti == 3'b111)"
if original.count(old) != 1:
    raise SystemExit('continuing CTI transition is not unique')
mutant = original.replace(old, new, 1).encode('utf-8')
digest = hashlib.sha256(mutant).hexdigest()
if digest != '62a9b4dbeca909c1798a7fc2cf305fb95d70c8677ed49ba8eac8634760694dbd':
    raise SystemExit('mutant digest drift')
relative = f'repair_assets/{digest}-vexriscv_wb_word30_endpoint.sv'
folder = state / 'repair_assets'
folder.mkdir(mode=0o700, exist_ok=True)
fd = os.open(state / relative, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
with os.fdopen(fd, 'wb') as output:
    output.write(mutant)
    output.flush()
    os.fsync(output.fileno())
failed_candidate = _save_state(state, 'candidate', {
    **{key: value for key, value in canonical.items() if key not in {'id', 'kind'}},
    'endpoint_override_artifact': relative,
    'endpoint_override_sha256': digest,
    'qualification': 'none; private curated endpoint fault',
})
compiled = compile_wrapper(state_dir=state, candidate_id=failed_candidate['id'])
if compiled['status'] != 'compiled':
    raise SystemExit('curated endpoint did not compile')
failed = validate_wrapper(state_dir=state, compile_id=compiled['id'])
if failed['status'] != 'behavior_failed':
    raise SystemExit('curated endpoint did not fail fixed behavior')
print(json.dumps({'canonical_candidate_id': canonical_id,
                  'failed_candidate_id': failed_candidate['id'],
                  'faulty_endpoint_sha256': digest,
                  'compile_id': compiled['id'],
                  'behavior_failure_id': failed['id'],
                  'failure_reason': failed.get('reason')}, sort_keys=True))
