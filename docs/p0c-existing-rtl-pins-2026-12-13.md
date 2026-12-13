# Existing RTL source pins for model-free validation

Foundation `b3a0552`. The public `--validate` route now accepts a repeatable, opt-in `--validate-rtl-sha256` argument. A caller supplies exactly one lowercase 64-character SHA-256 value per `--rtl-file`, in the same order. A count mismatch or use on the generation route fails argument parsing before validator or generation work. Omission keeps the legacy CLI and validation behavior.

When selected, the route hashes each existing RTL source as a regular file without following its final symlink and compares the requested digest immediately before and after `validate_wrapper_simulation`. Any mismatch, removal or nonregular replacement produces one structured validation error with a nonzero exit, even if the validator returned `pass`. The already supported `--validate-wrapper-sha256` may be used alongside the source pins. Neither option writes the selected files.

The directly implicated pure command was `python -m pytest -q tests/test_p0c_validate_wrapper_sha256.py`: nine tests and six subtests passed. The new controls cover two ordered source pins, omitted-mode compatibility, preflight mismatch, validator-side mutation, count mismatch and generation-route rejection. Syntax compilation and staged diff checks passed. No HDL tool or simulator ran for this increment.

These pins cover only the explicitly supplied `--rtl-file` bytes. They do not establish transitive include closure, prepared/generated source identity, memory image or tool identity, or atomic identity against a same-user writer between a check and the validator's reads. P0-C and P2-C remain Open under the frozen criteria; the checklist and thirteen gate IDs are unchanged.
