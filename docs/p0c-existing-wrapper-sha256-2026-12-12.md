# Existing-wrapper digest for model-free validation

The default-off `--validate-wrapper-sha256` option applies only to the public
`--validate` route. It accepts exactly 64 lowercase hexadecimal characters.
For an existing `.sv`, `.vhd`, or `.vhdl` wrapper, the route opens the final
path without following a symlink, requires a regular file, and compares its
SHA-256 with the supplied digest immediately before and after the model-free
validator call. A mismatch emits the existing structured validation error and
cannot turn a validator pass into a public pass. The generation-only
`--expected-wrapper-sha256` option and omitted validation behavior are
unchanged.

The focused pure test covers matching SV and VHDL bytes, omitted mode, a
wrong preflight digest, validator-side mutation, a final symlink, invalid
digest syntax, and rejection on the generation route. It does not run HDL.
The existing `--validate` mocked route and generation digest checks also
passed. No canonical wrapper or known-good output is written by this route.

This is an identity check for the wrapper file only. RTL sources, includes,
images, tool versions, and the effective validation command still need their
own pins for reproducible results. A same-UID writer can change bytes between
either digest check and the validator's read, or after the final check. Thus
this opt-in check narrows one P0-C validation-input gap; it does not establish
atomic file identity or close P0-C across the supported case set.
