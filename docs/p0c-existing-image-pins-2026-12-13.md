# Existing image pins for model-free validation

Foundation `f01215f`. The public `--validate` route now accepts optional `--validate-memory-sha256` and `--validate-data-memory-sha256`. Each takes exactly 64 lowercase hexadecimal characters and requires its matching existing `--memory-file` or `--data-memory-file`. The existing second-memory requirement for the data image still applies. Both digest flags are rejected on the generation route before build work. Omitting them retains the previous CLI result and validation argv.

When selected, each image is opened as a regular file without following its final symlink and hashed immediately before and after `validate_wrapper_simulation`. A mismatched digest, missing image, or nonregular replacement produces one structured validation error and a nonzero exit, even if the validator reported `pass`. The existing wrapper and ordered explicit RTL pins remain separately selectable.

Risk was high for public CLI and validation-input identity. The focused pure command `python -m pytest -q tests/test_p0c_validate_wrapper_sha256.py` passed 12 tests and 10 subtests. The three new scenarios cover both image pins on a successful call, omitted-mode compatibility, preflight mismatch, validator-side mutation, missing counterpart arguments and generation-route rejection. Syntax compilation and staged diff checks passed. No HDL compiler or simulator ran for this increment.

This binds only explicitly supplied memory-image bytes. It does not close transitive include or prepared-source identity, tool identity, or a same-UID write race between a digest check and the validator's read. P0-C remains Open, and the frozen checklist and thirteen gate IDs are unchanged.
