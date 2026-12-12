# P2-C literal include boundary

The earlier Verilator `-E --MMD` probe emitted unescaped spaces in dependency
paths, so its `.d` output cannot supply a general unambiguous consumed-header
manifest. The `line` probes found selected nested headers but did not prove
that every consumed include emits a record. This slice therefore makes no
preprocessed-manifest completeness claim.

For the explicit `--source-tree-integrity` profile, Wrapper now scans every
regular file in the verified private copy before preprocessing. It accepts
only a full-line literal relative `` `include "path"`` whose target exists
under the copied source tree, beside the including file, in a configured
in-tree include directory, or at the source root. It rejects absolute,
parent-traversing, macro, angle, embedded, and unresolved include forms.
All copied regular files, including unlisted nested headers and duplicate
names in different in-tree directories, remain byte-pinned by the existing
tree snapshot. The omitted flag does not run this scanner.

The focused public-route checks passed 12 tests and 32 subtests: valid nested
literal includes remain accepted, five unsupported include forms reject
before preprocessing and preserve the known-good wrapper, and an omitted-mode
control retains legacy behavior. No Verilator, simulator, or model run was
needed for this source-only gate.

This strict lexical subset may reject harmless include text in comments or
inactive branches. It does not certify preprocessing forms that construct a
directive without a literal `` `include`` token, generated outputs, or the
compiler's implicit search outside the private root. A future complete
consumed-dependency gate still needs a tool contract or isolated compile that
can prove every file read by the pinned preprocessing and validation jobs.
